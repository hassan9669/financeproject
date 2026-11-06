"""Nasdaq Composite index levels from Nasdaq's public quote API (the NYSE Composite has no free source we can use)."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from backend.data_sources.indices import HEADERS
from backend.providers.alpaca import UpstreamError
from backend.sec import cached

BASE = "https://api.nasdaq.com/api/quote/COMP"
ET = ZoneInfo("America/New_York")
DAYS = {"1M": 31, "1Y": 366, "5Y": 5 * 366}


def _get(path: str, **params) -> dict:
    try:
        r = requests.get(f"{BASE}/{path}", params={"assetclass": "index", **params},
                         headers={**HEADERS, "Accept": "application/json"}, timeout=30)  # fmt: skip
        r.raise_for_status()
        data = r.json().get("data")
    except (requests.RequestException, ValueError) as e:
        raise UpstreamError(f"Nasdaq index data unavailable: {e}") from e
    if not data:
        raise UpstreamError("Nasdaq index data unavailable")
    return data


def _num(s: str) -> float:
    return float(s.replace(",", "").replace("$", ""))


def intraday_points(data: dict, day: date) -> list[dict]:
    """Minute points; the times are ET wall-clock labels like "9:30 AM ET", turned into real timestamps."""
    out = []
    for p in data.get("chart") or []:
        t = datetime.strptime(f"{day.isoformat()} {p['z']['dateTime'].replace(' ET', '')}", "%Y-%m-%d %I:%M %p")
        out.append({"t": t.replace(tzinfo=ET).isoformat(), "close": float(p["y"])})
    return out


def daily_points(data: dict) -> list[dict]:
    rows = (data.get("tradesTable") or {}).get("rows") or []
    pts = [{"t": datetime.strptime(r["date"], "%m/%d/%Y").date().isoformat(), "close": _num(r["close"])} for r in rows]
    return sorted(pts, key=lambda p: p["t"])


def history(rng: str) -> dict:
    """Same shape as /history for a stock: {"points": [{t, close}], "intraday": bool}."""

    def build():
        if rng == "1D":
            data = _get("chart")
            stamp = datetime.strptime(data["timeAsOf"].replace(" ET", ""), "%b %d, %Y %I:%M %p")
            return {"symbol": "COMP", "label": "Nasdaq Composite", "intraday": True,
                    "points": intraday_points(data, stamp.date())}  # fmt: skip
        today = date.today()
        data = _get("historical", fromdate=(today - timedelta(days=DAYS[rng])).isoformat(),
                    todate=today.isoformat(), limit=9999)  # fmt: skip
        return {"symbol": "COMP", "label": "Nasdaq Composite", "intraday": False, "points": daily_points(data)}

    return cached(f"composite:COMP:{rng}:{date.today().isoformat()}", 60 if rng == "1D" else 6 * 3600, build)
