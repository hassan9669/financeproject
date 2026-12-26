"""Prices for the public edition: the SEC's own closes, two to six weeks behind and not there for every session.

The usual move is the stock's average squared daily move over its last 250 public sessions, times multipliers fitted on
1,500 random stocks. research/public/sec_vol.py tested it: forecasting from closes this old, no model beat it, and in
2022 to mid-2025 the 68% and 95% ranges held 67.0% and 95.6% of the time (1 session), 66.9% and 95.5% (5 sessions),
66.5% and 95.6% (21 sessions).
"""

from functools import lru_cache

import numpy as np
import pandas as pd

from backend.market import UnknownTicker
from backend.providers.cached import TTLCache
from backend.providers.calendar import sessions
from backend.public import store

FLOOR, CAP = 1e-7, 0.25  # daily squared return: 0.03% to 50%
MAX_GAP = 10  # a return across more sessions than this is not used
WINDOW, NEED = 250, 0.24
# horizon in sessions -> multipliers of the root mean square move for the 68% and 95% ranges
MULTIPLIERS = {1: (0.838, 2.267), 5: (0.873, 2.285), 21: (0.910, 2.225)}
RECORD_DAYS = 365
MIN_RECORD = 60  # scored sessions before a hit rate is worth showing

_cache = TTLCache(256)


def public_through(days: pd.DatetimeIndex) -> np.ndarray:
    """For each session, the index of the newest session whose close was already public (-1 if none)."""
    settle = pd.DatetimeIndex(np.r_[days[1:].to_numpy(), [(days[-1] + pd.Timedelta(days=3)).to_datetime64()]])
    month = settle.to_period("M").to_timestamp()
    following = month + pd.DateOffset(months=1)
    posted = following + pd.to_timedelta(np.where(settle.day <= 15, 1, 16), unit="D")
    return np.searchsorted(posted.to_numpy(), days.to_numpy(), side="right") - 1


def trailing(x: np.ndarray, n: int, need: float = 0.4) -> np.ndarray:
    """Mean of the last n columns, ignoring gaps, where at least `need` of them exist."""
    ok = np.isfinite(x)
    cs = np.cumsum(np.where(ok, x, 0.0), axis=1, dtype=np.float64)
    cn = np.cumsum(ok, axis=1)
    lag = lambda c: np.c_[np.zeros((len(c), n), c.dtype), c[:, :-n]]  # noqa: E731
    s, k = cs - lag(cs), cn - lag(cn)
    return np.where(k >= need * n, s / np.maximum(k, 1), np.nan).astype(np.float32)


@lru_cache(maxsize=4)
def _calendar(first: pd.Timestamp, last: pd.Timestamp) -> pd.DatetimeIndex:
    return sessions(first, last)


def on_sessions(closes: pd.Series, last: pd.Timestamp | None = None) -> pd.Series:
    """The closes on every session from the first to `last`, NaN where the SEC has none."""
    first = pd.Timestamp(closes.index[0].year, 1, 1)
    days = _calendar(first, pd.Timestamp(last if last is not None else closes.index[-1]))
    return closes.reindex(days[days >= closes.index[0]])


def squared_moves(log_close: np.ndarray) -> np.ndarray:
    """Squared return per session; a move across several missing sessions is spread evenly over them."""
    out = np.full(len(log_close), np.nan)
    at = np.flatnonzero(np.isfinite(log_close))
    for a, b in zip(at[:-1], at[1:], strict=True):
        if b - a <= MAX_GAP:
            r = log_close[b] - log_close[a]
            out[a + 1 : b + 1] = np.clip(r * r / (b - a), FLOOR, CAP)
    return out


def usual_moves(closes: pd.Series) -> dict[int, tuple[float, float]] | None:
    """Horizon -> 68% and 95% half-widths, or None with too little history."""
    if len(closes) < 2:
        return None
    r2 = squared_moves(np.log(on_sessions(closes).to_numpy(float)))[-WINDOW:]
    known = r2[np.isfinite(r2)]
    if len(known) < NEED * WINDOW:
        return None
    var = float(known.mean())
    return {h: (a * np.sqrt(var * h), b * np.sqrt(var * h)) for h, (a, b) in MULTIPLIERS.items()}


def record(closes: pd.Series) -> dict | None:
    """The 1-session range scored over the last year, each forecast made from the closes public that day."""
    s = on_sessions(closes)
    if len(s) < WINDOW:
        return None
    lc = np.log(s.to_numpy(float))
    var = trailing(squared_moves(lc)[None, :], WINDOW, NEED)[0]
    through = public_through(s.index)
    k68, k95 = MULTIPLIERS[1]
    since = s.index[-1] - pd.Timedelta(days=RECORD_DAYS)
    days = []
    for t in range(1, len(s)):
        known = through[t - 1]
        if s.index[t] < since or known < 0 or not np.isfinite(lc[t] - lc[t - 1]) or not np.isfinite(var[known]):
            continue
        sd = float(np.sqrt(var[known]))
        days.append({"d": s.index[t].date().isoformat(), "r": round(float(lc[t] - lc[t - 1]), 5),
                     "h68": round(k68 * sd, 5), "h95": round(k95 * sd, 5)})  # fmt: skip
    if len(days) < MIN_RECORD:
        return None
    return {
        "sessions": len(days),
        "inside68": sum(abs(d["r"]) <= d["h68"] for d in days),
        "inside95": sum(abs(d["r"]) <= d["h95"] for d in days),
        "days": days,
    }


def load(symbol: str) -> pd.Series:
    """A stock's closes by date, oldest first; empty when the SEC files have none."""
    k = store.key(symbol)

    def read():
        row = store.one("SELECT dates, closes FROM pub_closes WHERE symbol = %s", (k,))
        if not row:
            return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
        return pd.Series(np.asarray(row["closes"], dtype=float), index=pd.DatetimeIndex(row["dates"]))

    return _cache.get(k, read, lambda _: 900)


def price(ticker: str) -> dict:
    """Everything the price panel needs: closes, the usual move and how its range has held."""
    s = load(ticker)
    if s.empty:
        raise UnknownTicker(f"No SEC closing prices for {ticker.upper()}")
    moves = usual_moves(s)
    year = s[s.index > s.index[-1] - pd.Timedelta(days=365)]
    return {
        "ticker": ticker.upper(),
        "as_of": s.index[-1].date().isoformat(),
        "close": round(float(s.iloc[-1]), 4),
        "high52": round(float(year.max()), 4),
        "low52": round(float(year.min()), 4),
        "moves": {str(h): [round(a, 5), round(b, 5)] for h, (a, b) in moves.items()} if moves else None,
        "record": record(s),
        "points": [[d.date().isoformat(), round(float(c), 4)] for d, c in s.items()],
    }


class SecPrices:
    """Stands in for the market-data provider where company pages need closes (statistics, risk, earnings reactions).

    With `gaps`, sessions the SEC has no close for are NaN rows, so "the session before" is never a week earlier."""

    def __init__(self, gaps: bool = False):
        self.gaps = gaps

    def daily(self, ticker: str) -> pd.DataFrame:
        s = load(ticker)
        if self.gaps and len(s):
            s = on_sessions(s)
        return pd.DataFrame({c: s for c in ("Open", "High", "Low", "Close")}).assign(Volume=0.0)


def price_risk(closes: pd.Series) -> dict:
    """Volatility from back-to-back closes only, and drawdowns over the closes there are."""
    if len(closes) < 60:
        return {}
    last = closes.index[-1]
    year = closes[closes.index > last - pd.Timedelta(days=365)]
    s = on_sessions(year)
    r = np.log(s).diff().dropna()
    falls = year / year.cummax() - 1

    def drawdown(c: pd.Series) -> dict:
        dd = c / c.cummax() - 1
        low = dd.idxmin()
        return {"max": round(float(dd.min()), 4), "trough": low.date().isoformat(),
                "peak": c.loc[:low].idxmax().date().isoformat()}  # fmt: skip

    enough = len(r) >= 60
    return {
        "volatility_1y": round(float(r.std() * np.sqrt(252)), 4) if enough else None,
        "downside_volatility_1y": round(float(r[r < 0].std() * np.sqrt(252)), 4) if (r < 0).sum() >= 30 else None,
        "var95_1d": round(float(-np.percentile(np.expm1(r), 5)), 4) if enough else None,
        "drawdown_1y": drawdown(year),
        "drawdown_5y": drawdown(closes[closes.index > last - pd.Timedelta(days=5 * 365)]),
        "from_52w_high": round(float(falls.iloc[-1]), 4),
    }
