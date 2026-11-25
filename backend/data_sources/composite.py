"""Real index levels (points, not dollars) from Yahoo's public chart API: S&P 500 (^GSPC), Dow Jones (^DJI), Nasdaq
Composite (^IXIC) and NYSE Composite (^NYA). Cached like other price history: 60s for intraday, 6h for daily."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import requests

from backend.data_sources.indices import HEADERS
from backend.providers.alpaca import UpstreamError
from backend.sec import cached

YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/"
YAHOO_RANGE = {"1D": ("1d", "5m"), "1M": ("1mo", "1d"), "1Y": ("1y", "1d"), "5Y": ("5y", "1d")}
ET = ZoneInfo("America/New_York")
# family key -> (Yahoo symbol, label)
INDICES = {
    "S&P 500": ("^GSPC", "S&P 500"),
    "Dow 30": ("^DJI", "Dow Jones"),
    "Nasdaq": ("^IXIC", "Nasdaq Composite"),
    "NYSE": ("^NYA", "NYSE Composite"),
}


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


def _chart(symbol: str, rng: str) -> dict:
    period, interval = YAHOO_RANGE[rng]
    try:
        r = requests.get(YAHOO + symbol, params={"range": period, "interval": interval}, headers=HEADERS, timeout=30)
        r.raise_for_status()
        return r.json()["chart"]["result"][0]
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as e:
        raise UpstreamError(f"{symbol} index data unavailable: {e}") from e


def _ttl(rng: str) -> int:
    return 60 if rng == "1D" else 6 * 3600


def with_live_close(points: list[dict], live: dict | None) -> list[dict]:
    """Daily points with today's bar set to the live level, so a 6h-cached chart agrees with the 60s index tiles."""
    if not live or not live.get("date") or not points:
        return points
    last = points[-1]["t"]
    if live["date"] < last:
        return points
    today = {"t": live["date"], "close": live["level"]}
    return [*points[:-1], today] if live["date"] == last else [*points, today]


def history(rng: str, index: str = "Nasdaq") -> dict:
    """Same shape as /history for a stock: {"points": [{t, close}], "intraday": bool}."""
    symbol, label = INDICES[index]

    def build():
        return {"symbol": symbol, "label": label, "intraday": rng == "1D",
                "points": yahoo_points(_chart(symbol, rng), rng == "1D")}  # fmt: skip

    out = cached(f"index:{symbol}:{rng}:{date.today().isoformat()}", _ttl(rng), build)
    if rng == "1D":
        return out
    try:
        live = next((r for r in levels()["rows"] if r["symbol"] == symbol), None)
    except UpstreamError:
        live = None  # the daily chart still stands on its own
    return out | {"points": with_live_close(out["points"], live)}


def level(result: dict) -> dict:
    """Latest level and the day's change against the previous session's close, from a 1D chart payload."""
    meta = result.get("meta") or {}
    pts = yahoo_points(result, True)
    last = meta.get("regularMarketPrice") or (pts[-1]["close"] if pts else None)
    prev = meta.get("chartPreviousClose") or meta.get("previousClose")
    if last is None or not prev:
        raise UpstreamError("index level unavailable")
    stamp = meta.get("regularMarketTime")
    return {"level": round(float(last), 2), "prev_close": round(float(prev), 2),
            "date": datetime.fromtimestamp(stamp, ET).date().isoformat() if stamp else None,
            "change": round(float(last) - float(prev), 2), "change_pct": (float(last) / float(prev) - 1) * 100,
            "spark": [p["close"] for p in pts]}  # fmt: skip


def levels() -> dict:
    """All four indices with today's level, change and intraday sparkline, for the index tiles."""

    def build():
        return [{"key": key, "symbol": sym, "label": label, **level(_chart(sym, "1D"))}
                for key, (sym, label) in INDICES.items()]  # fmt: skip

    return {"rows": cached(f"index-levels:v2:{date.today().isoformat()}", 60, build)}
