from __future__ import annotations

from statistics import median

from .utils import normalize_name


def estimate_cost(price_eur: int, settings: dict) -> dict:
    subtotal = price_eur * 100
    rate = settings.get("fee_bps")
    fee = (subtotal * rate + 5_000) // 10_000 if rate is not None else None
    costs = {"fee_cents": fee, "shipping_cents": settings.get("shipping_cents"),
             "extras_cents": settings.get("extras_cents")}
    unknown = [key for key, value in costs.items() if value is None]
    return {
        **costs,
        "unknown": unknown,
        "total_cents": None if unknown else subtotal + sum(costs.values()),
    }


def market_summary(sales: list[dict]) -> list[dict]:
    monthly: dict[str, list[int]] = {}
    for sale in sales:
        end = sale.get("end_date_utc")
        price = sale.get("prices", {}).get("EUR")
        if isinstance(end, str) and len(end) >= 10 and type(price) is int:
            monthly.setdefault(end[:7], []).append(price)
    return [
        {"month": month, "sales": len(monthly[month]), "median_eur": median(monthly[month])}
        for month in sorted(monthly, reverse=True)
    ]


def opportunities(alerts: list[dict]) -> list[dict]:
    confirmed = [alert for alert in alerts if alert.get("total_cents") is not None]
    return sorted(confirmed, key=lambda row: (-row["headroom_cents"], row["end_date_utc"]))
