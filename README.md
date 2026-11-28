# MatchWornShirt Tracked Auctions Check

Portable checker for Romanian football players and the Transfermarkt Top 200 U23, U21, and U19 lists on active MatchWornShirt auctions.

The build compares tracked player lists with all current, not-ended MatchWornShirt bidding products. It keeps football shirts only, normalizes names so diacritics do not break matches, and writes the latest bid information to CSV, JSON, and Markdown.

## Run Locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m mws_monitor romanian-auctions
python -m mws_monitor u23-auctions
python -m mws_monitor u21-auctions
python -m mws_monitor u19-auctions
```

Open the local web interface:

```bash
python -m mws_monitor serve --host 127.0.0.1 --port 8765
```

Then visit:

- `http://127.0.0.1:8765/?view=romanian_auctions` and use **Recheck Romanian Auctions**
- `http://127.0.0.1:8765/?view=u23_auctions` and use **Recheck Top 200 U23**
- `http://127.0.0.1:8765/?view=u21_auctions` and use **Recheck Top 200 U21**
- `http://127.0.0.1:8765/?view=u19_auctions` and use **Recheck Top 200 U19**

Use another player list if needed:

```bash
python -m mws_monitor romanian-auctions \
  --players path/to/players.csv \
  --output-dir outputs
```

CSV input should include at least `Nume`. The bundled file also includes team, position, market value, competition, and Transfermarkt source URL.

Refresh the Transfermarkt player lists manually:

The Romanian refresh reads its source pages from `config/romanian_player_sources.csv`.
It can rebuild `data/romanian_players.csv` even if that file is missing or empty.

```bash
python -m mws_monitor update-romanian-players
python -m mws_monitor update-u23-players
python -m mws_monitor update-u21-players
python -m mws_monitor update-u19-players
```

## Outputs

- `outputs/latest.csv`: Romanian player auction results
- `outputs/latest.json`: Romanian structured results
- `outputs/latest.md`: Romanian quick summary
- `outputs/u23/latest.csv`: Top 200 U23 auction results
- `outputs/u23/latest.json`: Top 200 U23 structured results
- `outputs/u23/latest.md`: Top 200 U23 quick summary
- `outputs/u21/latest.csv`: Top 200 U21 auction results
- `outputs/u21/latest.json`: Top 200 U21 structured results
- `outputs/u21/latest.md`: Top 200 U21 quick summary
- `outputs/u19/latest.csv`: Top 200 U19 auction results
- `outputs/u19/latest.json`: Top 200 U19 structured results
- `outputs/u19/latest.md`: Top 200 U19 quick summary
- `backups/main/`: latest snapshot of Transfermarkt lists + MWS outputs
- `backups/weekly/YYYY-Www/`: one ISO-week snapshot (older weeks are kept)

Each row includes the player, Transfermarkt team, market value, MWS item labels, current EUR/USD bid, closing time, and product URL.

## GitHub Actions

`.github/workflows/mws-romanian-auctions.yml` runs automatically once every 3 days:

```yaml
schedule:
  - cron: "17 7 */3 * *"
  - cron: "27 7 */3 * *"
  - cron: "37 7 */3 * *"
  - cron: "47 7 */3 * *"
```

You can also run it manually from **Actions -> MatchWornShirt tracked auctions -> Run workflow**.

The scheduled workflow runs the four checks 10 minutes apart:

- `07:17 UTC`: Romanian players
- `07:27 UTC`: Top 200 U23
- `07:37 UTC`: Top 200 U21
- `07:47 UTC`: Top 200 U19

Manual runs execute all four checks in one run.

The workflow:

1. Installs Python dependencies.
2. Runs the selected tracked auction checks.
3. Uploads latest outputs as an artifact.
4. Commits changed outputs back to the repository.

`.github/workflows/update-player-lists.yml` runs monthly on the 1st day of the month. It refreshes `data/romanian_players.csv`, `data/top_200_u23_players.csv`, `data/top_200_u21_players.csv`, and `data/top_200_u19_players.csv` from Transfermarkt, reruns all MWS checks, uploads the files, and commits any changes.

Each successful Transfermarkt refresh saves the four source lists in
`backups/transfermarkt/monthly/YYYY-MM/` (Europe/Bucharest). A successful rerun
replaces that month's copy while keeping prior months. The workflow commits
the lists and archive even if a later MatchWornShirt check fails.

If the hosted runner cannot extract Transfermarkt, refresh and publish the
four CSVs locally first. Then dispatch the workflow manually with
`refresh_transfermarkt=false`. This mode validates that all four lists were
extracted in the current month before archiving them and scanning MWS.
The local FastAPI server also checks for a missing monthly snapshot daily at
07:15 Europe/Bucharest. A successful refresh updates the four local lists,
archives them and triggers the four local scans.

### Weekly backups

Every Monday at 10:00 UTC (`0 10 * * 1`), and on manual dispatch:

- Copies Transfermarkt lists (`data/*.csv`) and MWS outputs (`outputs/**/latest.*`) into:
  - `backups/main/` (always overwritten with the latest copy)
  - `backups/weekly/YYYY-Www/` (one folder per ISO week; prior weeks are kept)
- Local equivalent: `python -m mws_monitor backup-snapshots`

## Port To Another Machine

### Docker Compose

From the repository root, with Docker running:

```sh
docker compose up -d --build --wait
```

Open [Prime Intel](http://127.0.0.1:8001/prime). Stop any native server using
port 8001 before starting the container, or set `PRIME_PORT` to a free port.
Compose mounts `data/`, `outputs/`, `backups/`, and `exports/` from the
checkout, preserving SQLite, player lists, scan reports, and archives when
the container is replaced. Run only one server per set of mounted directories.

Run `docker compose logs -f prime` to inspect the service or
`docker compose down` to stop it.

```bash
git clone https://github.com/robm-dev/matchworn-romanians-check.git
cd matchworn-romanians-check
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m mws_monitor romanian-auctions
python -m mws_monitor u23-auctions
python -m mws_monitor u21-auctions
python -m mws_monitor u19-auctions
```

No API key is required. The checker uses MatchWornShirt public catalog endpoints with the public MWS platform key stored in `config/config.yaml`.
