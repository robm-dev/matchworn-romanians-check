from __future__ import annotations

import csv
import json
import logging
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from itertools import islice
from threading import Lock, Thread
from uuid import uuid4
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from .auction_outcomes import confirmed_sales, reconcile_ended_auctions, valid_product_slug
from .config import ROOT, load_settings
from .db import SessionLocal, init_db
from .importer import import_watchlist
from .models import Alert, CollectionItem, MwsProduct, Player, PlayerAlias, PrimeCostSettings, ReviewQueue, TrackedAuction
from .prime_decisions import estimate_cost, market_summary, opportunities
from .mws_client import MwsClient
from .monthly_lists import refresh_monthly_lists
from .romanian_auctions import run_romanian_auctions
from .service import MonitorService, export_results
from .utils import normalize_name
from .transfermarkt_history import archive_months, compare_archives


def _reconcile_local_sales() -> None:
    client = MwsClient(load_settings())
    try:
        _, _, errors = reconcile_ended_auctions(
            ROMANIAN_OUTPUT_DIR, lambda slug: client.product_detail(slug, cache=False)
        )
        for error in errors:
            logging.getLogger(__name__).warning("Auction reconciliation: %s", error)
    finally:
        client.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    scheduler = BackgroundScheduler()
    scheduler.add_job(_reconcile_local_sales, "interval", hours=1, max_instances=1, coalesce=True)
    scheduler.add_job(
        _refresh_local_monthly_lists, "cron", hour=7, minute=15,
        timezone=ZoneInfo("Europe/Bucharest"), max_instances=1, coalesce=True,
    )
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


def _refresh_local_monthly_lists() -> None:
    if refresh_monthly_lists(ROOT) is None:
        return
    settings = load_settings()
    for config in _tracked_auction_lists().values():
        try:
            run_romanian_auctions(config["players_path"], config["output_dir"], settings)
        except Exception:
            logging.getLogger(__name__).exception("MWS scan failed after monthly refresh: %s", config["nav_label"])


init_db()
app = FastAPI(title="MWS Value Monitor", lifespan=lifespan)
templates = Jinja2Templates(directory=str(ROOT / "mws_monitor" / "templates"))
app.mount("/static", StaticFiles(directory=str(ROOT / "mws_monitor" / "static")), name="static")
ROMANIAN_PLAYERS_PATH = ROOT / "data" / "romanian_players.csv"
ROMANIAN_OUTPUT_DIR = ROOT / "outputs"
ROMANIAN_OUTPUT_PATH = ROMANIAN_OUTPUT_DIR / "latest.json"
U23_PLAYERS_PATH = ROOT / "data" / "top_200_u23_players.csv"
U23_OUTPUT_DIR = ROOT / "outputs" / "u23"
U23_OUTPUT_PATH = U23_OUTPUT_DIR / "latest.json"
U21_PLAYERS_PATH = ROOT / "data" / "top_200_u21_players.csv"
U21_OUTPUT_DIR = ROOT / "outputs" / "u21"
U21_OUTPUT_PATH = U21_OUTPUT_DIR / "latest.json"
U19_PLAYERS_PATH = ROOT / "data" / "top_200_u19_players.csv"
U19_OUTPUT_DIR = ROOT / "outputs" / "u19"
U19_OUTPUT_PATH = U19_OUTPUT_DIR / "latest.json"
MONTHLY_LISTS_DIR = ROOT / "backups" / "transfermarkt" / "monthly"
_romanian_recheck_jobs: dict[str, dict] = {}
_romanian_recheck_lock = Lock()
_u23_recheck_jobs: dict[str, dict] = {}
_u23_recheck_lock = Lock()
_u21_recheck_jobs: dict[str, dict] = {}
_u21_recheck_lock = Lock()
_u19_recheck_jobs: dict[str, dict] = {}
_u19_recheck_lock = Lock()


def get_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def aware_dt(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _load_auction_report(path: Path) -> dict:
    if not path.exists():
        return {"checked_at": None, "match_count": 0, "matches": []}
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (json.JSONDecodeError, OSError):
        return {"checked_at": None, "match_count": 0, "matches": []}
    return {
        "checked_at": data.get("checked_at"),
        "match_count": data.get("match_count") or len(data.get("matches") or []),
        "matches": data.get("matches") or [],
    }


def load_romanian_auction_report() -> dict:
    return _load_auction_report(ROMANIAN_OUTPUT_PATH)


def load_u23_auction_report() -> dict:
    return _load_auction_report(U23_OUTPUT_PATH)


def load_u21_auction_report() -> dict:
    return _load_auction_report(U21_OUTPUT_PATH)


def load_u19_auction_report() -> dict:
    return _load_auction_report(U19_OUTPUT_PATH)


def _tracked_auction_lists() -> dict[str, dict]:
    return {
        "romanian": {
            "view": "romanian_auctions",
            "title": "Romanian Live Auctions",
            "nav_label": "Romanian Auctions",
            "button_label": "Recheck Romanian Auctions",
            "empty_message": "No Romanian live auctions found. Recheck to refresh MatchWornShirt.",
            "players_path": ROMANIAN_PLAYERS_PATH,
            "output_dir": ROMANIAN_OUTPUT_DIR,
            "output_path": ROMANIAN_OUTPUT_PATH,
            "jobs": _romanian_recheck_jobs,
            "lock": _romanian_recheck_lock,
            "loading_message": "Loading Romanian player list",
        },
        "u23": {
            "view": "u23_auctions",
            "title": "Top 200 U23 Auctions",
            "nav_label": "Top 200 U23",
            "button_label": "Recheck Top 200 U23",
            "empty_message": "No Top 200 U23 live auctions found. Recheck to refresh MatchWornShirt.",
            "players_path": U23_PLAYERS_PATH,
            "output_dir": U23_OUTPUT_DIR,
            "output_path": U23_OUTPUT_PATH,
            "jobs": _u23_recheck_jobs,
            "lock": _u23_recheck_lock,
            "loading_message": "Loading Top 200 U23 player list",
        },
        "u21": {
            "view": "u21_auctions",
            "title": "Top 200 U21 Auctions",
            "nav_label": "Top 200 U21",
            "button_label": "Recheck Top 200 U21",
            "empty_message": "No Top 200 U21 live auctions found. Recheck to refresh MatchWornShirt.",
            "players_path": U21_PLAYERS_PATH,
            "output_dir": U21_OUTPUT_DIR,
            "output_path": U21_OUTPUT_PATH,
            "jobs": _u21_recheck_jobs,
            "lock": _u21_recheck_lock,
            "loading_message": "Loading Top 200 U21 player list",
        },
        "u19": {
            "view": "u19_auctions",
            "title": "Top 200 U19 Auctions",
            "nav_label": "Top 200 U19",
            "button_label": "Recheck Top 200 U19",
            "empty_message": "No Top 200 U19 live auctions found. Recheck to refresh MatchWornShirt.",
            "players_path": U19_PLAYERS_PATH,
            "output_dir": U19_OUTPUT_DIR,
            "output_path": U19_OUTPUT_PATH,
            "jobs": _u19_recheck_jobs,
            "lock": _u19_recheck_lock,
            "loading_message": "Loading Top 200 U19 player list",
        },
    }


def _set_recheck_job(config: dict, job_id: str, *, percent: int, status: str, message: str, error: str | None = None) -> None:
    with config["lock"]:
        job = config["jobs"].setdefault(job_id, {})
        job.update({"percent": percent, "status": status, "message": message, "error": error})


def _player_list_summary(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = [row for row in csv.DictReader(handle) if (row.get("Nume") or row.get("name") or "").strip()]
    except (OSError, UnicodeError, csv.Error):
        return {"count": None, "extracted_on": None}
    dates = {row.get("transfermarkt_extracted_on") for row in rows}
    return {"count": len(rows), "extracted_on": dates.pop() if len(dates) == 1 else None}


def _scan_records(config: dict):
    history = config["output_dir"] / ".scan-runs"
    for path in sorted(history.glob("*.json"), reverse=True):
        try:
            run = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if isinstance(run, dict) and isinstance(run.get("finished_at"), str):
            yield {**run, "label": config["nav_label"], "view": config["view"]}


def _run_recheck_job(list_key: str, job_id: str) -> None:
    config = _tracked_auction_lists()[list_key]
    try:
        _set_recheck_job(config, job_id, percent=15, status="running", message=config["loading_message"])
        settings = load_settings()
        _set_recheck_job(config, job_id, percent=35, status="running", message="Fetching live MatchWornShirt auctions")
        run_romanian_auctions(config["players_path"], config["output_dir"], settings)
        _set_recheck_job(config, job_id, percent=90, status="running", message="Writing latest results")
        _set_recheck_job(config, job_id, percent=100, status="complete", message="Recheck complete")
    except Exception as exc:
        _set_recheck_job(config, job_id, percent=100, status="failed", message="Recheck failed", error=str(exc))


def _start_recheck(list_key: str) -> JSONResponse:
    config = _tracked_auction_lists()[list_key]
    job_id = uuid4().hex
    _set_recheck_job(config, job_id, percent=0, status="queued", message="Queued")
    Thread(target=lambda: _run_recheck_job(list_key, job_id), daemon=True).start()
    return JSONResponse({"job_id": job_id, "status_url": f"/{list_key}-auctions/recheck/status/{job_id}"})


def _get_recheck_status(list_key: str, job_id: str) -> JSONResponse | dict:
    config = _tracked_auction_lists()[list_key]
    with config["lock"]:
        job = config["jobs"].get(job_id)
    if not job:
        return JSONResponse({"status": "missing", "percent": 100, "message": "Job not found"}, status_code=404)
    return job


@app.get("/prime", response_class=HTMLResponse)
def prime_dashboard(request: Request):
    view = request.query_params.get("view")
    context = {"view": view, "prime": True}
    if view in {"lists", "scans"}:
        tracked = [
            {**config, "key": key, "report": _load_auction_report(config["output_path"])}
            for key, config in _tracked_auction_lists().items()
        ]
        context.update(_tracked_data_context(view, tracked))
        if view == "lists":
            groups = {item["key"]: item for item in tracked}
            group = request.query_params.get("group", "romanian")
            if group not in groups:
                group = "romanian"
            filename = groups[group]["players_path"].name
            months = archive_months(MONTHLY_LISTS_DIR, filename)
            newer = request.query_params.get("to") or next(iter(months), None)
            older = request.query_params.get("from") or next((m for m in months if newer and m < newer), None)
            comparison = None
            if newer in months and older in months and older < newer:
                comparison = compare_archives(
                    MONTHLY_LISTS_DIR / older / filename, MONTHLY_LISTS_DIR / newer / filename
                )
            context.update(group=group, months=months, older=older, newer=newer, comparison=comparison)
    elif view == "archive":
        query = request.query_params.get("q", "").strip()
        club = request.query_params.get("club", "")
        label = request.query_params.get("label", "")
        sales = confirmed_sales(ROMANIAN_OUTPUT_DIR / ".confirmed-sales")
        clubs = sorted({sale["shirt_team"] for sale in sales if sale.get("shirt_team")}, key=str.casefold)
        labels = sorted({tag for sale in sales for tag in sale.get("labels", [])}, key=str.casefold)
        filtered_sales = [
            sale for sale in sales
            if query.casefold() in f"{sale.get('player_name') or ''} {sale.get('event_name') or ''}".casefold()
            and (not club or club == sale.get("shirt_team"))
            and (not label or label in sale.get("labels", []))
        ]
        context.update(market_months=market_summary(filtered_sales), query=query, club=club, label=label,
                       clubs=clubs, labels=labels, sales=filtered_sales[:100])
    return templates.TemplateResponse(request, "prime.html", context)


@app.get("/prime/data")
def prime_data(session: Session = Depends(get_session)):
    configs = _tracked_auction_lists()
    items = [configs[key] for key in ("romanian", "u19", "u21", "u23")]
    reports = [_load_auction_report(item["output_path"]) for item in items]
    watchlist = [
        {"slug": row.slug, "player_name": row.player_name, "end_date_utc": row.end_date_utc,
         "limit_eur": row.limit_eur}
        for row in session.scalars(select(TrackedAuction).order_by(TrackedAuction.player_name))
    ]
    settings = session.get(PrimeCostSettings, 1)
    costs = {key: getattr(settings, key, None) for key in ("fee_bps", "shipping_cents", "extras_cents")}
    for report in reports:
        for match in report["matches"]:
            price = match.get("current_bid_eur")
            if type(price) is int and price >= 0:
                match["cost_estimate"] = estimate_cost(price, costs)
    alerts = []
    for alert in _closing_alerts(reports, watchlist, datetime.now(timezone.utc)):
        total = estimate_cost(alert["price_eur"], costs)["total_cents"]
        headroom = alert["limit_eur"] * 100 - total if total is not None else None
        if headroom is None or headroom >= 0:
            alerts.append({**alert, "total_cents": total, "headroom_cents": headroom})
    return JSONResponse(
        {
            "reports": reports,
            "lists": [_player_list_summary(item["players_path"]) for item in items],
            "watchlist": watchlist,
            "closing_alerts": alerts,
            "opportunities": opportunities(alerts),
            "cost_settings": costs,
            "collection": [
                {"id": row.id, "player": row.player, "shirt": row.shirt, "paid_cents": row.paid_cents, "notes": row.notes}
                for row in session.scalars(select(CollectionItem).order_by(CollectionItem.id.desc()))
            ],
        },
        headers={"Cache-Control": "no-store"},
    )


class CostInputs(BaseModel):
    fee_bps: int | None = Field(default=None, ge=0, le=10000, strict=True)
    shipping_cents: int | None = Field(default=None, ge=0, le=100_000_000, strict=True)
    extras_cents: int | None = Field(default=None, ge=0, le=100_000_000, strict=True)


class CollectionInputs(BaseModel):
    player: str = Field(min_length=1, max_length=200, pattern=r"\S")
    shirt: str = Field(min_length=1, max_length=240, pattern=r"\S")
    paid_cents: int | None = Field(default=None, ge=0, le=100_000_000, strict=True)
    notes: str = Field(default="", max_length=4000)


@app.put("/prime/cost-settings", status_code=204)
def save_prime_costs(body: CostInputs, session: Session = Depends(get_session)):
    row = session.get(PrimeCostSettings, 1)
    if row is None:
        row = PrimeCostSettings(id=1)
        session.add(row)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    session.commit()
    return Response(status_code=204)


@app.post("/prime/collection", status_code=201)
def add_collection_item(body: CollectionInputs, session: Session = Depends(get_session)):
    row = CollectionItem(**body.model_dump())
    session.add(row)
    session.commit()
    return {"id": row.id}


@app.delete("/prime/collection/{item_id}", status_code=204)
def remove_collection_item(item_id: int, session: Session = Depends(get_session)):
    row = session.get(CollectionItem, item_id)
    if row is not None:
        session.delete(row)
        session.commit()
    return Response(status_code=204)


def _report_time(value: str | None) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc) if parsed and parsed.tzinfo is not None else None


def _closing_alerts(reports: list[dict], watchlist: list[dict], now: datetime) -> list[dict]:
    window = timedelta(hours=24)
    watched = {row["slug"]: row for row in watchlist if row["limit_eur"] is not None}
    latest = {}
    for report in reports:
        for match in report["matches"]:
            slug = match.get("slug")
            if slug not in watched:
                continue
            observed = _report_time(match.get("checked_at") or report["checked_at"])
            if observed and (slug not in latest or observed > latest[slug][0]):
                latest[slug] = (observed, match)

    alerts = []
    for slug, (observed, match) in latest.items():
        end = _report_time(match.get("end_date_utc"))
        price = match.get("current_bid_eur")
        limit = watched[slug]["limit_eur"]
        if not end or not now < end <= now + window or not now - window <= observed <= now:
            continue
        if type(price) is not int or not 0 <= price <= limit:
            continue
        alerts.append({
            "slug": slug,
            "player_name": watched[slug]["player_name"],
            "price_eur": price,
            "limit_eur": limit,
            "observed_at": observed.isoformat(),
            "end_date_utc": end.isoformat(),
        })
    return sorted(alerts, key=lambda alert: alert["end_date_utc"])


class AuctionLimit(BaseModel):
    limit_eur: int | None = Field(default=None, ge=0, le=1_000_000, strict=True)


@app.put("/prime/watchlist/{slug}")
def save_watchlist_auction(slug: str, body: AuctionLimit, session: Session = Depends(get_session)):
    if not valid_product_slug(slug):
        raise HTTPException(status_code=404, detail="Auction not found")
    row = session.get(TrackedAuction, slug)
    if row is None:
        match = next(
            (match for config in _tracked_auction_lists().values()
             for match in _load_auction_report(config["output_path"])["matches"] if match.get("slug") == slug),
            None,
        )
        if match is None:
            raise HTTPException(status_code=404, detail="Auction not found")
        row = TrackedAuction(slug=slug, player_name=match.get("player_name") or slug, end_date_utc=match.get("end_date_utc"))
        session.add(row)
    row.limit_eur = body.limit_eur
    session.commit()
    return {"slug": slug, "limit_eur": body.limit_eur}


@app.delete("/prime/watchlist/{slug}", status_code=204)
def remove_watchlist_auction(slug: str, session: Session = Depends(get_session)):
    row = session.get(TrackedAuction, slug)
    if row is not None:
        session.delete(row)
        session.commit()
    return Response(status_code=204)


@app.get("/prime/image/{slug}")
def prime_image(slug: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,240}", slug):
        return JSONResponse({"image": None}, status_code=404)
    client = MwsClient(load_settings())
    try:
        product = client.product_detail(slug)
        return {"image": product.get("image_url")}
    except RuntimeError:
        return {"image": None}
    finally:
        client.close()


@app.get("/prime/comparables")
def prime_comparables(player: str, exclude: str = "", club: str = "", label: str = ""):
    name = normalize_name(player)
    sales = [
        sale for sale in confirmed_sales(ROMANIAN_OUTPUT_DIR / ".confirmed-sales")
        if name and name == normalize_name(sale.get("player_name")) and sale.get("slug") != exclude
    ]
    clubs = sorted({sale["shirt_team"] for sale in sales if sale.get("shirt_team")}, key=str.casefold)
    labels = sorted({tag for sale in sales for tag in sale.get("labels", [])}, key=str.casefold)
    filtered = [
        sale for sale in sales
        if (not club or club == sale.get("shirt_team")) and (not label or label in sale.get("labels", []))
    ]
    euro_sales = [sale for sale in filtered if "EUR" in sale.get("prices", {})]
    dates = sorted(sale["end_date_utc"] for sale in euro_sales if sale.get("end_date_utc"))
    return {
        "sample_size": len(euro_sales),
        "median_eur": median(sale["prices"]["EUR"] for sale in euro_sales) if euro_sales else None,
        "from_utc": dates[0] if dates else None,
        "to_utc": dates[-1] if dates else None,
        "dated_sample_size": len(dates),
        "clubs": clubs,
        "labels": labels,
        "sales": filtered[:5],
    }


def _tracked_data_context(view: str, tracked: list[dict]) -> dict:
    if view == "lists":
        return {"list_summaries": [
            {**item, **_player_list_summary(item["players_path"]), "last_run": next(_scan_records(item), None)}
            for item in tracked
        ]}
    if view == "scans":
        return {"scan_history": sorted(
            (run for item in tracked for run in islice(_scan_records(item), 50)),
            key=lambda run: run["finished_at"],
            reverse=True,
        )[:50]}
    return {}


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, session: Session = Depends(get_session)):
    min_score = int(request.query_params.get("min_score", 40))
    view = request.query_params.get("view", "live_bargains")
    now = datetime.now(timezone.utc)
    rows = session.execute(
        select(Player, MwsProduct)
        .join(MwsProduct, MwsProduct.player_id == Player.id)
        .order_by(MwsProduct.bargain_score.desc(), MwsProduct.latest_price_eur.asc())
    ).all()
    if view == "live":
        products = [(player, product) for player, product in rows if product.status == "live" and product.bargain_score >= min_score]
    elif view == "closing":
        products = [
            (player, product)
            for player, product in rows
            if product.status == "live" and aware_dt(product.end_date) and now <= aware_dt(product.end_date) <= now + timedelta(hours=24)
        ]
    elif view == "new":
        products = sorted(rows, key=lambda row: row[1].fetched_at, reverse=True)[:100]
    elif view == "finished":
        products = [
            (player, product)
            for player, product in rows
            if product.status == "finished" and product.bargain_score >= min_score
        ]
    else:
        products = [(player, product) for player, product in rows if product.bargain_score >= min_score]
    products = products[:100]
    review = session.scalars(select(ReviewQueue).where(ReviewQueue.status == "open").order_by(ReviewQueue.created_at.desc())).all()
    alerts = session.scalars(select(Alert).order_by(Alert.created_at.desc()).limit(20)).all()
    players = session.scalars(select(Player).order_by(Player.market_value_eur.desc()).limit(200)).all()
    aliases = session.scalars(select(PlayerAlias).order_by(PlayerAlias.input_name.asc())).all()
    romanian_report = load_romanian_auction_report()
    u23_report = load_u23_auction_report()
    u21_report = load_u21_auction_report()
    u19_report = load_u19_auction_report()
    tracked_auction_lists = []
    reports = {
        "romanian": romanian_report,
        "u23": u23_report,
        "u21": u21_report,
        "u19": u19_report,
    }
    for key, config in _tracked_auction_lists().items():
        tracked_auction_lists.append({**config, "key": key, "report": reports[key]})
    alias_player = request.query_params.get("alias_player", "")
    alias_athlete = request.query_params.get("alias_athlete", "")
    alias_category = request.query_params.get("alias_category", "")
    counts = {
        "players": session.scalar(select(func.count()).select_from(Player)) or 0,
        "products": session.scalar(select(func.count()).select_from(MwsProduct)) or 0,
        "live": session.scalar(select(func.count()).select_from(MwsProduct).where(MwsProduct.status == "live")) or 0,
        "review": len(review),
    }
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "products": products,
            "review": review,
            "alerts": alerts,
            "counts": counts,
            "min_score": min_score,
            "view": view,
            "players": players,
            "aliases": aliases,
            "romanian_report": romanian_report,
            "u23_report": u23_report,
            "u21_report": u21_report,
            "u19_report": u19_report,
            "tracked_auction_lists": tracked_auction_lists,
            **_tracked_data_context(view, tracked_auction_lists),
            "alias_player": alias_player,
            "alias_athlete": alias_athlete,
            "alias_category": alias_category,
        },
    )


@app.get("/import-path")
def import_from_path(path: str, name: str = "watchlist", session: Session = Depends(get_session)):
    import_watchlist(session, Path(path), name)
    session.commit()
    return RedirectResponse("/", status_code=303)


@app.post("/crawl")
def crawl(session: Session = Depends(get_session)):
    settings = load_settings()
    service = MonitorService(session, settings)
    try:
        service.crawl_all()
        session.commit()
    finally:
        service.close()
    return RedirectResponse("/", status_code=303)


@app.get("/crawl")
def crawl_get_hint():
    return RedirectResponse("/", status_code=303)


@app.post("/romanian-auctions/recheck")
def recheck_romanian_auctions():
    return _start_recheck("romanian")


@app.get("/romanian-auctions/recheck/status/{job_id}")
def romanian_auction_recheck_status(job_id: str):
    return _get_recheck_status("romanian", job_id)


@app.post("/u23-auctions/recheck")
def recheck_u23_auctions():
    return _start_recheck("u23")


@app.get("/u23-auctions/recheck/status/{job_id}")
def u23_auction_recheck_status(job_id: str):
    return _get_recheck_status("u23", job_id)


@app.post("/u21-auctions/recheck")
def recheck_u21_auctions():
    return _start_recheck("u21")


@app.get("/u21-auctions/recheck/status/{job_id}")
def u21_auction_recheck_status(job_id: str):
    return _get_recheck_status("u21", job_id)


@app.post("/u19-auctions/recheck")
def recheck_u19_auctions():
    return _start_recheck("u19")


@app.get("/u19-auctions/recheck/status/{job_id}")
def u19_auction_recheck_status(job_id: str):
    return _get_recheck_status("u19", job_id)


@app.get("/export")
def export_current_results(session: Session = Depends(get_session)):
    path = ROOT / "exports" / "dashboard_results.csv"
    export_results(session, path)
    return FileResponse(path, media_type="text/csv", filename="mws_value_monitor_results.csv")


@app.get("/product/{product_id}", response_class=HTMLResponse)
def product_detail(product_id: int, request: Request, session: Session = Depends(get_session)):
    row = session.execute(
        select(Player, MwsProduct).join(MwsProduct, MwsProduct.player_id == Player.id).where(MwsProduct.id == product_id)
    ).first()
    if not row:
        return templates.TemplateResponse("not_found.html", {"request": request, "message": "Product not found"}, status_code=404)
    player, product = row
    related_products = session.scalars(
        select(MwsProduct).where(MwsProduct.player_id == player.id).order_by(MwsProduct.end_date.desc().nullslast()).limit(25)
    ).all()
    return templates.TemplateResponse(
        "product.html",
        {"request": request, "player": player, "product": product, "related_products": related_products},
    )


@app.get("/product/{product_id}/ignore")
def ignore_product(product_id: int, session: Session = Depends(get_session)):
    product = session.get(MwsProduct, product_id)
    if product:
        product.bargain_score = 0
        product.bargain_reason = "ignored by user"
        session.commit()
    return RedirectResponse("/", status_code=303)


@app.get("/product/{product_id}/alias")
def alias_from_product(product_id: int, session: Session = Depends(get_session)):
    row = session.execute(
        select(Player, MwsProduct).join(MwsProduct, MwsProduct.player_id == Player.id).where(MwsProduct.id == product_id)
    ).first()
    if not row:
        return RedirectResponse("/?view=aliases", status_code=303)
    player, product = row
    query = (
        f"/?view=aliases&alias_player={player.input_name}"
        f"&alias_athlete={product.mws_athlete_name or ''}"
    )
    return RedirectResponse(query, status_code=303)


@app.get("/alias-save")
def save_alias(
    input_name: str,
    preferred_mws_athlete_name: str = "",
    preferred_mws_category_id: str = "",
    notes: str = "",
    session: Session = Depends(get_session),
):
    alias = session.scalar(select(PlayerAlias).where(PlayerAlias.input_name == input_name))
    if not alias:
        alias = PlayerAlias(input_name=input_name)
        session.add(alias)
    alias.preferred_mws_athlete_name = preferred_mws_athlete_name or None
    alias.preferred_mws_category_id = preferred_mws_category_id or None
    alias.notes = notes or None
    session.commit()
    return RedirectResponse("/?view=aliases", status_code=303)


@app.post("/review/{review_id}/close")
def close_review(review_id: int, session: Session = Depends(get_session)):
    item = session.get(ReviewQueue, review_id)
    if item:
        item.status = "closed"
        session.commit()
    return RedirectResponse("/?view=review", status_code=303)
