"""What the API serves: chart history, live quote and expected-move bands, built on the cached provider."""

import pandas as pd

from backend import db
from backend.config import self_correcting_bands
from backend.providers.alpaca import SIP_DELAY
from backend.providers.cached import CachedProvider, TTLCache
from backend.providers.calendar import next_sessions, opened_sessions
from backend.vol import record as vol_record
from backend.vol.precompute import bands_from_row, forecast_symbol
from backend.vol.service import MIN_HISTORY, get_bands


class UnknownTicker(LookupError):
    pass


DAILY_RANGES = {"1M": 21, "6M": 126, "1Y": 252, "5Y": 1260}
INTRADAY_RANGES = {"1D": (1, 1), "5D": (5, 5)}  # sessions, bar minutes
RANGES = (*INTRADAY_RANGES, *DAILY_RANGES)
LIVE_TTL, SETTLED_TTL = 15, 600  # seconds to keep intraday bars while trading / after

_bands_cache = TTLCache(256)
_record_cache = TTLCache(512)


def _daily(md: CachedProvider, ticker: str) -> pd.DataFrame:
    df = md.daily(ticker)
    if df.empty:
        raise UnknownTicker(f"no price data for {ticker.upper()}")
    return df


def history(md: CachedProvider, ticker: str, rng: str) -> dict:
    daily = _daily(md, ticker)
    out = {"ticker": ticker.upper(), "range": rng}
    if rng in DAILY_RANGES:
        tail = daily["Close"].iloc[-DAILY_RANGES[rng] :]
        return {**out, "intraday": False, "sessions": [], "points": _points(tail, lambda ts: ts.date().isoformat())}

    n, minutes = INTRADAY_RANGES[rng]
    now = pd.Timestamp.now(tz="UTC")
    sessions = opened_sessions(n, now)
    first_open, last_close = sessions["market_open"].iloc[0], sessions["market_close"].iloc[-1]
    live = now < last_close + SIP_DELAY
    bars = md.intraday(ticker, first_open, min(now, last_close), minutes, LIVE_TTL if live else SETTLED_TTL)
    # regular hours only
    keep = pd.Series(False, index=bars.index)
    for _, s in sessions.iterrows():
        keep |= (bars.index >= s["market_open"]) & (bars.index < s["market_close"])
    return {
        **out,
        "intraday": True,
        "sessions": [
            {"date": d.date(), "open": s["market_open"], "close": s["market_close"]} for d, s in sessions.iterrows()
        ],
        "points": _points(bars.loc[keep, "Close"], lambda ts: ts.strftime("%Y-%m-%dT%H:%M:%SZ")),
    }


def _points(closes: pd.Series, fmt) -> list[dict]:
    return [{"t": fmt(ts), "close": round(float(c), 4)} for ts, c in closes.items()]


def quote(md: CachedProvider, ticker: str) -> dict:
    daily = _daily(md, ticker)
    now = pd.Timestamp.now(tz="UTC")
    cur = opened_sessions(1, now).iloc[-1]
    day = cur.name.date()
    open_, close = cur["market_open"], cur["market_close"]
    closes = daily["Close"]
    prev_close = float(closes[closes.index.date < day].iloc[-1])
    snap = md.snapshot(ticker)
    trading = now < close
    extended = None

    if trading:
        price = snap["price"] if snap and snap["time"] >= open_ else prev_close
    else:
        stored = closes[closes.index.date == day]
        if not stored.empty:
            price = float(stored.iloc[-1])  # official consolidated close
        else:  # the first minutes after the bell, before the daily bar is final: use the last regular-hours bar
            bars = md.intraday(ticker, open_, close, 1, LIVE_TTL)
            reg = bars[bars.index < close]
            price = float(reg["Close"].iloc[-1]) if not reg.empty else prev_close
        if snap and snap["time"] > close:
            label = "After hours" if snap["time"].tz_convert("America/New_York").date() == day else "Pre-market"
            extended = {"label": label, "price": snap["price"], **_change(snap["price"], price)}

    return {
        "ticker": ticker.upper(),
        "price": round(price, 4),
        "prev_close": round(prev_close, 4),
        **_change(price, prev_close),
        "status": "open" if trading else "closed",
        "session": day,
        "opens": open_,
        "closes": close,
        "as_of": daily.index[-1].date(),  # last finished session in the database; the bands key off this
        "trade_time": snap["time"] if snap else None,
        "extended": extended,
    }


def _change(price: float, ref: float) -> dict:
    return {"change": round(price - ref, 4), "change_pct": round((price / ref - 1) * 100, 4)}


def _stored_bands(ticker: str, daily: pd.DataFrame, as_of) -> dict | None:
    """The nightly self-correcting forecast when it is current; for a stock too young for the per-stock model,
    one computed on the spot if the nightly job has not reached it yet."""
    sym = ticker.upper()
    young = len(daily) < MIN_HISTORY
    if not young and not self_correcting_bands():
        return None
    row = db.expected_moves([sym]).get(sym)
    if row and row["as_of"] == as_of:
        return bands_from_row(row)
    if young and (fresh := forecast_symbol(sym, daily, None)):
        return bands_from_row(fresh)
    return None


def bands(md: CachedProvider, ticker: str) -> dict:
    daily = _daily(md, ticker)
    as_of = daily.index[-1].date()

    def build():
        return _stored_bands(ticker, daily, as_of) or get_bands(ticker, daily)

    result = _bands_cache.get((ticker.upper(), as_of), build, lambda _: 12 * 3600)
    return {**result, "sessions": next_sessions(as_of, 5)}


def record(md: CachedProvider, ticker: str) -> dict:
    """The last year's expected moves scored against what the price then did (backend/vol/record.py)."""
    daily = _daily(md, ticker)
    key = (ticker.upper(), daily.index[-1].date())
    return _record_cache.get(key, lambda: vol_record.summary(ticker, daily), lambda _: 12 * 3600)
