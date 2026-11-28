from __future__ import annotations

import csv
import re
from pathlib import Path
from urllib.parse import urlsplit


def archive_months(root: Path, filename: str) -> list[str]:
    return sorted(
        (folder.name for folder in root.glob("*")
         if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", folder.name) and (folder / filename).is_file()),
        reverse=True,
    )


def _players(path: Path) -> dict[str, dict]:
    players = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            name = (row.get("name") or row.get("Nume") or "").strip()
            profile = row.get("source_url") or row.get("Profil Transfermarkt") or ""
            player_id = re.search(r"/profil/spieler/(\d+)/?$", urlsplit(profile).path)
            if not name or not player_id:
                continue
            try:
                value = int(row.get("market_value_eur") or row.get("M.V. (EUR)") or "")
            except ValueError:
                value = None
            team = (row.get("team") or row.get("Echipă") or "").strip()
            players[player_id[1]] = {"name": name, "team": team, "value": value}
    return players


def compare_archives(before_path: Path, after_path: Path) -> dict | None:
    try:
        before, after = _players(before_path), _players(after_path)
    except (OSError, UnicodeError, csv.Error, ValueError):
        return None
    if not before or not after:
        return None
    sort_key = lambda row: row["name"].casefold()
    changes = []
    for player_id in before.keys() & after.keys():
        old, new = before[player_id], after[player_id]
        if old["team"] == new["team"] and old["value"] == new["value"]:
            continue
        delta = new["value"] - old["value"] if new["value"] is not None and old["value"] is not None else None
        changes.append({**new, "previous": old, "delta": delta})
    return {
        "added": sorted((after[key] for key in after.keys() - before.keys()), key=sort_key),
        "removed": sorted((before[key] for key in before.keys() - after.keys()), key=sort_key),
        "changed": sorted(changes, key=sort_key),
    }
