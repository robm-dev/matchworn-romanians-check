from __future__ import annotations

import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from .transfermarkt_romanian_players import transfermarkt_date, update_romanian_player_csv
from .transfermarkt_top_players import default_top_players_url, update_top_players_csv


LIST_FILES = {
    "romanian": "romanian_players.csv",
    **{age: f"top_200_{age}_players.csv" for age in ("u19", "u21", "u23")},
}


def refresh_monthly_lists(root: Path) -> Path | None:
    month = transfermarkt_date().strftime("%Y-%m")
    archive = root / "backups" / "transfermarkt" / "monthly" / month
    if all((archive / filename).is_file() for filename in LIST_FILES.values()):
        return None

    archive.parent.mkdir(parents=True, exist_ok=True)
    data = root / "data"
    with TemporaryDirectory(prefix=".transfermarkt-", dir=archive.parent) as directory:
        staging = Path(directory) / "snapshot"
        staging.mkdir()
        update_romanian_player_csv(root / "config" / "romanian_player_sources.csv", staging / LIST_FILES["romanian"])
        for age in ("u19", "u21", "u23"):
            update_top_players_csv(default_top_players_url(age), staging / LIST_FILES[age])
        if transfermarkt_date().strftime("%Y-%m") != month:
            raise RuntimeError("Transfermarkt refresh crossed a month boundary; retry in the new month")

        with TemporaryDirectory(prefix=".transfermarkt-", dir=data) as data_staging:
            for filename in LIST_FILES.values():
                temporary = Path(data_staging) / filename
                shutil.copyfile(staging / filename, temporary)
                temporary.replace(data / filename)
        if archive.exists():
            for filename in LIST_FILES.values():
                (staging / filename).replace(archive / filename)
        else:
            staging.replace(archive)
    return archive
