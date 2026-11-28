import json

from fastapi.testclient import TestClient

from mws_monitor import web


def test_prime_compares_monthly_lists_by_transfermarkt_id(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "MONTHLY_LISTS_DIR", tmp_path)
    for month, rows in {
        "2026-10": [
            "Old spelling,Old Club,100,https://www.transfermarkt.com/old/profil/spieler/1",
            "Departing,Old Club,80,https://www.transfermarkt.com/out/profil/spieler/2",
        ],
        "2026-11": [
            "New spelling,New Club,120,https://www.transfermarkt.com/new/profil/spieler/1",
            "Arriving,New Club,80,https://www.transfermarkt.com/in/profil/spieler/3",
        ],
    }.items():
        folder = tmp_path / month
        folder.mkdir()
        (folder / "top_200_u23_players.csv").write_text(
            "name,team,market_value_eur,source_url\n" + "\n".join(rows), encoding="utf-8"
        )
    response = TestClient(web.app).get("/prime", params={"view": "lists", "group": "u23"})
    assert response.status_code == 200
    for text in ("2026-10", "2026-11", "Departing", "Arriving", "New spelling", "Old Club", "New Club", "+20"):
        assert text in response.text


def test_prime_intel_reads_latest_reports(tmp_path, monkeypatch):
    path = tmp_path / "latest.json"
    monkeypatch.setattr(web, "ROMANIAN_OUTPUT_PATH", path)
    monkeypatch.setattr(web, "U23_OUTPUT_PATH", path)
    client = TestClient(web.app)
    assert client.get("/prime").status_code == 200
    for slug in ("first-shirt", "second-shirt"):
        path.write_text(json.dumps({"matches": [{"slug": slug}]}), encoding="utf-8")
        response = client.get("/prime/data")
        assert response.status_code == 200
        reports = response.json()["reports"]
        assert reports[0]["matches"][0]["slug"] == slug
        assert reports[3]["matches"][0]["slug"] == slug


def test_lists_and_scans_show_separate_data_and_scan_statuses(tmp_path, monkeypatch):
    players = tmp_path / "players.csv"
    players.write_text("Nume,transfermarkt_extracted_on\nTest Player,2026-11-28\n", encoding="utf-8")
    history = tmp_path / "outputs" / ".scan-runs"
    history.mkdir(parents=True)
    monkeypatch.setattr(web, "ROMANIAN_PLAYERS_PATH", players)
    monkeypatch.setattr(web, "ROMANIAN_OUTPUT_DIR", history.parent)
    for n, status in enumerate(("complete", "empty_list", "api_error"), 1):
        (history / f"20261129T00000{n}.json").write_text(json.dumps({
            "status": status,
            "finished_at": f"2026-11-29T00:00:0{n}+00:00",
            "products_checked": 123 if status == "complete" else None,
            "match_count": 0 if status == "complete" else None,
            "error": "<API unavailable>" if status == "api_error" else None,
        }), encoding="utf-8")
    (history / "20261129T000004.json").write_text("{", encoding="utf-8")
    client = TestClient(web.app)
    lists = client.get("/?view=lists")
    assert lists.status_code == 200
    assert "2026-11-28" in lists.text
    scans = client.get("/?view=scans")
    assert scans.status_code == 200
    for value in ("123", "No matches", "Empty player list", "MWS API error", "&lt;API unavailable&gt;"):
        assert value in scans.text

    prime_lists = client.get("/prime?view=lists")
    prime_scans = client.get("/prime?view=scans")
    assert prime_lists.status_code == prime_scans.status_code == 200
    assert "Liste Transfermarkt" in prime_lists.text
    assert "2026-11-28" in prime_lists.text
    assert "Istoric scanări MWS" in prime_scans.text
    assert "123" in prime_scans.text
    assert "&lt;API unavailable&gt;" in prime_scans.text
