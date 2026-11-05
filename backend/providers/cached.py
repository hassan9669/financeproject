"""Caching in front of a DataProvider.

Daily bars live in Postgres. A new ticker is seeded once with SEED_YEARS; after that only sessions newer than
the last stored one are fetched. Intraday bars and the live trade are held in memory for a few seconds, so
many viewers polling the same ticker cost one upstream call.
"""

import time
from collections import OrderedDict
from collections.abc import Callable
from threading import Lock

import pandas as pd

from backend import db
from backend.providers.base import PRICE_COLUMNS, DataProvider
from backend.providers.calendar import last_finished_session

SEED_YEARS = 5  # covers the 5Y chart and gives the volatility model ~1,250 sessions to fit on
SETTLE = pd.Timedelta(minutes=20)  # a session's official daily bar is final (and SIP-free) this long after the bell
# stored vs fresh close on the overlap day; a bigger gap means a split or dividend re-adjusted history
ADJUST_TOLERANCE = 5e-4
SNAPSHOT_TTL = 2  # seconds


class TTLCache:
    def __init__(self, maxsize: int = 512):
        self.maxsize, self._d, self._lock = maxsize, OrderedDict(), Lock()

    def get(self, key, fn: Callable, ttl: Callable[[object], float]):
        """Return a cached value, or compute it with fn() and keep it for ttl(value) seconds."""
        now = time.monotonic()
        with self._lock:
            hit = self._d.get(key)
            if hit and hit[0] > now:
                return hit[1]
        value = fn()
        with self._lock:
            self._d[key] = (now + ttl(value), value)
            self._d.move_to_end(key)
            while len(self._d) > self.maxsize:
                self._d.popitem(last=False)
        return value


class CachedProvider:
    def __init__(self, inner: DataProvider):
        self.inner = inner
        self._daily = TTLCache(256)
        self._intraday = TTLCache(256)
        self._snap = TTLCache(1024)

    # ---- daily -------------------------------------------------------------------------------------------
    def daily(self, ticker: str) -> pd.DataFrame:
        """All stored daily bars, fresh through the last settled session. Empty for an unknown ticker."""
        sym = ticker.upper()
        target = last_finished_session(settle=SETTLE)
        df = self._daily.get(
            (sym, target),
            lambda: self._refresh(sym, target),
            # up to date: keep until the next session settles. Behind (data not published yet, halted): retry soon.
            ttl=lambda d: 6 * 3600 if not d.empty and d.index[-1].date() >= target else 60,
        )
        return df

    def _refresh(self, sym: str, target) -> pd.DataFrame:
        stored = db.load_history(sym)
        if stored.empty:
            return self._seed(sym, target)
        have = stored.index[-1].date()
        if have >= target:
            return stored
        fresh = self.inner.daily(sym, have, target)  # includes the last stored day, to detect re-adjustment
        if fresh.empty:
            return stored
        overlap = pd.Timestamp(have)
        if overlap not in fresh.index or _moved(stored.at[overlap, "Close"], fresh.at[overlap, "Close"]):
            return self._seed(sym, target)
        new = fresh[fresh.index > overlap]
        if new.empty:
            return stored
        db.save_history(sym, new)
        return pd.concat([stored, new[PRICE_COLUMNS]])

    def _seed(self, sym: str, target) -> pd.DataFrame:
        start = (pd.Timestamp(target) - pd.DateOffset(years=SEED_YEARS)).date()
        df = self.inner.daily(sym, start, target)
        if not df.empty:
            db.replace_history(sym, df)
        return df

    # ---- intraday and live ------------------------------------------------------------------------------
    def intraday(self, ticker: str, start: pd.Timestamp, end: pd.Timestamp, minutes: int, ttl: float) -> pd.DataFrame:
        return self._intraday.get(
            (ticker.upper(), start, minutes), lambda: self.inner.intraday(ticker, start, end, minutes), lambda _: ttl
        )

    def snapshot(self, ticker: str) -> dict | None:
        return self._snap.get(ticker.upper(), lambda: self.inner.snapshot(ticker), lambda _: SNAPSHOT_TTL)


def _moved(old: float, new: float) -> bool:
    return abs(new / old - 1) > ADJUST_TOLERANCE
