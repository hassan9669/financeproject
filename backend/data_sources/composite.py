"""Composite index levels: Nasdaq Composite from Nasdaq's public quote API, NYSE Composite (^NYA) from Yahoo's
public chart API. Nasdaq's API does not carry the NYSE Composite."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from backend.data_sources.indices import HEADERS
from backend.providers.alpaca import UpstreamError
from backend.sec import cached

BASE = "https://api.nasdaq.com/api/quote/COMP"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/%5ENYA"
YAHOO_RANGE = {"1D": ("1d", "5m"), "1M": ("1mo", "1d"), "1Y": ("1y", "1d"), "5Y": ("5y", "1d")}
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


def yahoo_points(result: dict, intraday: bool) -> list[dict]:
    """Yahoo chart payload: parallel timestamp and close arrays; closes can be null for empty bars."""
    closes = ((result.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    out = []
    for ts, c in zip(result.get("timestamp") or [], closes, strict=False):
        if c is None:
            continue
        t = datetime.fromtimestamp(ts, ET)
        out.append({"t": t.isoformat() if intraday else t.date().isoformat(), "close": round(float(c), 2)})
    return out


def nyse_history(rng: str) -> dict:
    def build():
        period, interval = YAHOO_RANGE[rng]
        try:
            r = requests.get(YAHOO, params={"range": period, "interval": interval}, headers=HEADERS, timeout=30)
            r.raise_for_status()
            result = r.json()["chart"]["result"][0]
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as e:
            raise UpstreamError(f"NYSE Composite data unavailable: {e}") from e
        return {"symbol": "NYA", "label": "NYSE Composite", "intraday": rng == "1D",
                "points": yahoo_points(result, rng == "1D")}  # fmt: skip

    return cached(f"composite:NYA:{rng}:{date.today().isoformat()}", 60 if rng == "1D" else 6 * 3600, build)


def history(rng: str, index: str = "Nasdaq") -> dict:
    """Same shape as /history for a stock: {"points": [{t, close}], "intraday": bool}."""
    if index == "NYSE":
        return nyse_history(rng)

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
