import json

import pytest
from fastapi.testclient import TestClient

from mws_monitor.auction_outcomes import reconcile_ended_auctions, record_confirmed_sale


@pytest.mark.parametrize("unconfirmed", ["finished", "is_won", "has_bid", "sales_method"])
def test_missing_sale_evidence_keeps_price_unconfirmed(tmp_path, unconfirmed):
    product = sold_product()
    product.pop(unconfirmed)
    assert record_confirmed_sale(product, tmp_path) is None
    assert list(tmp_path.iterdir()) == []


def test_confirmed_sale_is_saved_once_per_product(tmp_path):
    product = sold_product()
    record = record_confirmed_sale(product, tmp_path)
    assert record_confirmed_sale(product, tmp_path) == record
    path, = tmp_path.glob("*.json")
    result = json.loads(path.read_bytes())
    assert result["kind"] == "confirmed_sale"
    assert result["prices"] == {"EUR": 113, "USD": 132}
    assert result["confirmed_at"]


def sold_product():
    return {
        "slug": "test-shirt", "name": "Test Player", "finished": True,
        "is_won": True, "has_bid": True, "sales_method": "bidding",
        "prices": [{"currency": "EUR", "price": 113}, {"currency": "USD", "price": 132}],
    }


def test_reconcile_checks_only_ended_distinct_auctions(tmp_path):
    history = tmp_path / ".scan-runs"
    history.mkdir()
    (history / "run.json").write_text(json.dumps({"bid_observations": [
        {"slug": "test-shirt", "end_date_utc": "2020-01-01T00:00:00Z"},
        {"slug": "test-shirt", "end_date_utc": "2020-01-01T00:00:00Z"},
        {"slug": "future-shirt", "end_date_utc": "2999-01-01T00:00:00Z"},
    ]}), encoding="utf-8")
    calls = []

    def detail(slug):
        calls.append(slug)
        return sold_product()

    assert reconcile_ended_auctions(tmp_path, detail) == (1, 1, [])
    assert reconcile_ended_auctions(tmp_path, detail) == (0, 0, [])
    assert calls == ["test-shirt"]


def test_prime_comparables_use_confirmed_sales_of_same_player(tmp_path, monkeypatch):
    from mws_monitor import web

    monkeypatch.setattr(web, "ROMANIAN_OUTPUT_DIR", tmp_path)
    archive = tmp_path / ".confirmed-sales"
    for slug, name, price in [
        ("current", "Ioan Vermeșan", 999),
        ("past-a", "Ioan Vermesan", 100),
        ("past-b", "Ioan Vermeșan", 140),
        ("other", "Different Player", 500),
    ]:
        product = sold_product()
        product.update(
            slug=slug, name=name, prices=[{"currency": "EUR", "price": price}],
            details={"Team": "Hellas Verona" if slug == "past-a" else "Other Club"},
            labels=[{"text": "Issued" if slug == "past-a" else "Worn"}],
            end_date="2026-09-07T16:07:00Z" if slug == "past-a" else "2026-10-07T16:07:00Z",
        )
        record_confirmed_sale(product, archive)

    response = TestClient(web.app).get("/prime/comparables", params={"player": "Ioan Vermeșan", "exclude": "current"})
    assert response.status_code == 200
    data = response.json()
    assert data["sample_size"] == 2
    assert data["median_eur"] == 120
    assert {sale["slug"] for sale in data["sales"]} == {"past-a", "past-b"}
    assert data["from_utc"] == "2026-09-07T16:07:00Z"
    assert data["to_utc"] == "2026-10-07T16:07:00Z"
    filtered = TestClient(web.app).get("/prime/comparables", params={
        "player": "Ioan Vermeșan", "exclude": "current", "club": "Hellas Verona", "label": "Issued",
    }).json()
    assert filtered["sample_size"] == 1
    assert filtered["median_eur"] == 100
    assert filtered["clubs"] == ["Hellas Verona", "Other Club"]
