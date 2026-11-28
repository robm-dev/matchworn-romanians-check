import json
from types import SimpleNamespace

import pytest

from mws_monitor.romanian_auctions import run_romanian_auctions
from mws_monitor.transfermarkt_romanian_players import update_romanian_player_csv
from mws_monitor.transfermarkt_top_players import update_top_players_csv


@pytest.mark.parametrize("category", ["romanian", "u23"])
def test_empty_transfermarkt_refresh_preserves_csv(tmp_path, category):
    path = tmp_path / "players.csv"
    previous = b"name\nExisting player\n"
    path.write_bytes(previous)
    with pytest.raises(ValueError, match="previous list was preserved"):
        if category == "romanian":
            update_romanian_player_csv(path, path, fetch_html=lambda _: "")
        else:
            update_top_players_csv("https://example.test", path, fetch_html=lambda _: "")
    assert path.read_bytes() == previous


def test_scan_rejects_empty_list_before_writing_report(tmp_path):
    players = tmp_path / "players.csv"
    players.write_text("Nume\n", encoding="utf-8")
    output = tmp_path / "output"
    with pytest.raises(ValueError, match="Player list is empty"):
        run_romanian_auctions(players, output, None)
    assert not (output / "latest.json").exists()
    record, = (output / ".scan-runs").glob("*.json")
    run = json.loads(record.read_text(encoding="utf-8"))
    assert run["status"] == "empty_list"
    assert run["players_count"] == 0
    assert run["products_checked"] is None


@pytest.mark.parametrize("api_failure", [False, True])
def test_scan_records_outcome_and_keeps_previous_report_on_api_failure(tmp_path, monkeypatch, api_failure):
    class Catalog:
        def __init__(self, settings):
            pass

        def get_json(self, path, params, cache):
            if api_failure:
                raise RuntimeError("MWS unavailable")
            return {"results": [{"name": "Different Player"}], "total_count": 1}

        def close(self):
            pass

    monkeypatch.setattr("mws_monitor.romanian_auctions.MwsClient", Catalog)
    players = tmp_path / "players.csv"
    players.write_text("Nume\nTest Player\n", encoding="utf-8")
    output = tmp_path / "output"
    output.mkdir()
    latest = output / "latest.json"
    latest.write_bytes(b'{"match_count": 5}')
    settings = SimpleNamespace(mws_web_base_url="https://mws.com/us/product")
    if api_failure:
        with pytest.raises(RuntimeError, match="MWS unavailable"):
            run_romanian_auctions(players, output, settings)
        assert latest.read_bytes() == b'{"match_count": 5}'
    else:
        assert run_romanian_auctions(players, output, settings) == []
        assert json.loads(latest.read_bytes())["match_count"] == 0

    record, = (output / ".scan-runs").glob("*.json")
    run = json.loads(record.read_bytes())
    assert run["status"] == ("api_error" if api_failure else "complete")
    assert run["products_checked"] == (None if api_failure else 1)
    assert run["match_count"] == (None if api_failure else 0)
    assert len(run["list_sha256"]) == 64


def test_scan_records_each_observed_bid_without_inventing_final_price(tmp_path, monkeypatch):
    class Catalog:
        def __init__(self, settings):
            pass

        def get_json(self, path, params, cache):
            price = next(prices)
            return {"total_count": 1, "results": [{
                "slug": "test-shirt", "name": "Test Player", "type": "football_shirt",
                "sales_method": "bidding", "has_bid": True, "prices": [{"currency": "EUR", "price": price}],
            }]}

        def close(self):
            pass

    prices = iter([100, 125])
    monkeypatch.setattr("mws_monitor.romanian_auctions.MwsClient", Catalog)
    players = tmp_path / "players.csv"
    players.write_text("Nume\nTest Player\n", encoding="utf-8")
    output = tmp_path / "output"
    settings = SimpleNamespace(mws_web_base_url="https://mws.com/us/product")
    for _ in range(2):
        run_romanian_auctions(players, output, settings)
    records = [json.loads(path.read_bytes()) for path in sorted((output / ".scan-runs").glob("*.json"))]
    observations = [record["bid_observations"][0] for record in records]
    assert [item["amount"] for item in observations] == [100, 125]
    assert all(item["currency"] == "EUR" and item["slug"] == "test-shirt" for item in observations)
    assert all(item["kind"] == "observed_bid" and item["source"] == "MatchWornShirt" for item in observations)
    assert [item["observed_at"] for item in observations] == [record["started_at"] for record in records]
