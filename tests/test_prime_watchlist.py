import json
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from mws_monitor import web
from mws_monitor.db import Base


def test_watchlist_keeps_limit_across_sessions_and_missing_reports(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'watch.db'}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(web, "SessionLocal", sessionmaker(bind=engine))
    report = tmp_path / "latest.json"
    report.write_text(json.dumps({"matches": [
        {"slug": "shirt", "player_name": "Test Player", "end_date_utc": "2026-12-01T12:00:00Z"},
    ]}), encoding="utf-8")
    monkeypatch.setattr(web, "ROMANIAN_OUTPUT_PATH", report)
    client = TestClient(web.app)
    assert client.put("/prime/watchlist/shirt", json={"limit_eur": 240}).status_code == 200
    assert client.put("/prime/watchlist/shirt", json={"limit_eur": -1}).status_code == 422
    assert client.put("/prime/watchlist/unknown", json={"limit_eur": 50}).status_code == 404
    report.unlink()
    row, = TestClient(web.app).get("/prime/data").json()["watchlist"]
    assert row["slug"] == "shirt" and row["player_name"] == "Test Player" and row["limit_eur"] == 240
    assert client.put("/prime/watchlist/shirt", json={"limit_eur": None}).status_code == 200
    assert client.delete("/prime/watchlist/shirt").status_code == 204
    assert client.get("/prime/data").json()["watchlist"] == []


def test_closing_alert_requires_recent_observed_price_within_personal_limit(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'alerts.db'}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(web, "SessionLocal", sessionmaker(bind=engine))
    report = tmp_path / "latest.json"
    monkeypatch.setattr(web, "ROMANIAN_OUTPUT_PATH", report)
    now = datetime.now(timezone.utc)
    scenarios = [
        ("in-budget", 100, 4, 1, 100),
        ("over-budget", 101, 4, 1, 100),
        ("late", 100, 25, 1, 100),
        ("expired", 100, -1, 1, 100),
        ("stale", 100, 4, 25, 100),
        ("no-limit", 100, 4, 1, None),
        ("no-price", None, 4, 1, 100),
    ]
    report.write_text(json.dumps({"matches": [
        {"slug": slug, "player_name": slug, "current_bid_eur": price,
         "end_date_utc": (now + timedelta(hours=until)).isoformat(),
         "checked_at": (now - timedelta(hours=age)).isoformat()}
        for slug, price, until, age, _ in scenarios
    ]}), encoding="utf-8")
    client = TestClient(web.app)
    for slug, _, _, _, limit in scenarios:
        assert client.put(f"/prime/watchlist/{slug}", json={"limit_eur": limit}).status_code == 200
    alerts = client.get("/prime/data").json()["closing_alerts"]
    assert [row["slug"] for row in alerts] == ["in-budget"]
    assert alerts[0]["price_eur"] == alerts[0]["limit_eur"] == 100
    assert alerts[0]["observed_at"]
    assert alerts[0]["total_cents"] is None
    assert client.put("/prime/cost-settings", json={"fee_bps": 1000, "shipping_cents": 1500, "extras_cents": 0}).status_code == 204
    assert client.get("/prime/data").json()["closing_alerts"] == []
    assert client.put("/prime/watchlist/in-budget", json={"limit_eur": 150}).status_code == 200
    row, = client.get("/prime/data").json()["opportunities"]
    assert row["total_cents"] == 12500 and row["headroom_cents"] == 2500

    created = client.post("/prime/collection", json={"player": "Player", "shirt": "Final", "paid_cents": 12999})
    assert created.status_code == 201
    item, = TestClient(web.app).get("/prime/data").json()["collection"]
    assert item["paid_cents"] == 12999 and item["shirt"] == "Final"
    assert client.delete(f"/prime/collection/{item['id']}").status_code == 204
    assert client.get("/prime/data").json()["collection"] == []
