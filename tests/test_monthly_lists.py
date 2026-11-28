from datetime import date

import pytest

from mws_monitor import monthly_lists


def test_monthly_refresh_keeps_lists_until_all_downloads_succeed(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    for filename in monthly_lists.LIST_FILES.values():
        (data / filename).write_text("previous", encoding="utf-8")
    monkeypatch.setattr(monthly_lists, "transfermarkt_date", lambda: date(2026, 12, 1))

    def write_list(_source, destination):
        destination.write_text("refreshed", encoding="utf-8")

    monkeypatch.setattr(monthly_lists, "update_romanian_player_csv", write_list)

    def incomplete(_source, destination):
        if "u21" in destination.name:
            raise ValueError("Incomplete list")
        write_list(_source, destination)

    monkeypatch.setattr(monthly_lists, "update_top_players_csv", incomplete)
    with pytest.raises(ValueError, match="Incomplete"):
        monthly_lists.refresh_monthly_lists(tmp_path)
    assert all(path.read_text(encoding="utf-8") == "previous" for path in data.iterdir())

    monkeypatch.setattr(monthly_lists, "update_top_players_csv", write_list)
    archive = monthly_lists.refresh_monthly_lists(tmp_path)
    assert archive.name == "2026-12"
    for filename in monthly_lists.LIST_FILES.values():
        assert (archive / filename).read_bytes() == (data / filename).read_bytes() == b"refreshed"
    assert monthly_lists.refresh_monthly_lists(tmp_path) is None
