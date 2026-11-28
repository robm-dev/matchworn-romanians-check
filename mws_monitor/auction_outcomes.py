from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from uuid import uuid4


def valid_product_slug(slug: str) -> bool:
    return re.fullmatch(r"[A-Za-z0-9_-]{1,240}", slug) is not None


def record_confirmed_sale(product: dict, directory: str | Path) -> dict | None:
    slug = product.get("slug")
    if (
        not isinstance(slug, str) or not valid_product_slug(slug)
        or product.get("sales_method") != "bidding"
        or any(product.get(flag) is not True for flag in ("finished", "is_won", "has_bid"))
    ):
        return None
    prices = {
        row["currency"]: row["price"]
        for row in product.get("prices") or []
        if isinstance(row, dict) and row.get("currency") in ("EUR", "USD")
        and type(row.get("price")) is int and row["price"] > 0
    }
    if not prices:
        return None
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{slug}.json"
    details = product.get("details")
    team = details.get("Team") if isinstance(details, dict) else None
    metadata = {
        "shirt_team": team.strip() if isinstance(team, str) and team.strip() else None,
        "labels": sorted({
            row["text"].strip() for row in product.get("labels") or []
            if isinstance(row, dict) and isinstance(row.get("text"), str) and row["text"].strip()
        }),
    }
    if path.exists():
        result = json.loads(path.read_text(encoding="utf-8"))
        missing = {key: value for key, value in metadata.items() if value and not result.get(key)}
        if not missing:
            return result
        result.update(missing)
    else:
        result = {
            "kind": "confirmed_sale",
            "source": "MatchWornShirt product detail",
            "confirmed_at": datetime.now(timezone.utc).isoformat(),
            "slug": slug,
            "player_name": product.get("name") or product.get("canonical_name"),
            "event_name": product.get("product_event_name") or product.get("event_name"),
            "end_date_utc": product.get("end_date"),
            "prices": prices,
            **metadata,
        }
    pending = root / f"{uuid4().hex}.tmp"
    pending.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    pending.replace(path)
    return result


def _records(directory: Path):
    for path in directory.glob("*.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if isinstance(record, dict):
            yield record


def confirmed_sales(directory: Path) -> list[dict]:
    return sorted(
        (row for row in _records(directory) if row.get("kind") == "confirmed_sale"),
        key=lambda row: str(row.get("end_date_utc") or row.get("confirmed_at") or ""),
        reverse=True,
    )


def reconcile_ended_auctions(
    output_dir: Path, get_detail: Callable[[str], dict], limit: int = 25
) -> tuple[int, int, list[str]]:
    archive = output_dir / ".confirmed-sales"
    histories = [output_dir, *(output_dir / group for group in ("u19", "u21", "u23"))]
    now = datetime.now(timezone.utc)
    candidates: dict[str, datetime] = {}
    for directory in histories:
        for run in _records(directory / ".scan-runs"):
            for bid in run.get("bid_observations") or []:
                slug, end = bid.get("slug"), bid.get("end_date_utc")
                if not isinstance(slug, str) or not valid_product_slug(slug) or not isinstance(end, str):
                    continue
                try:
                    end_at = datetime.fromisoformat(end)
                except ValueError:
                    continue
                if end_at.tzinfo is not None and not (archive / f"{slug}.json").exists():
                    candidates[slug] = max(candidates.get(slug, end_at), end_at)
    slugs = sorted((slug for slug, end in candidates.items() if end <= now), key=candidates.__getitem__, reverse=True)
    batch = slugs[:limit]
    confirmed = 0
    errors = []
    for slug in batch:
        try:
            product = get_detail(slug)
            if product.get("slug") != slug:
                raise RuntimeError("MWS returned a different product")
            if record_confirmed_sale(product, archive):
                confirmed += 1
        except RuntimeError as exc:
            errors.append(f"{slug}: {exc}")
    return len(batch), confirmed, errors
