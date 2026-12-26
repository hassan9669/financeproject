"""NYSE session times from the real exchange calendar (holidays and early closes handled)."""

from datetime import date
from functools import lru_cache

import pandas as pd
import pandas_market_calendars as mcal

_NYSE = mcal.get_calendar("NYSE")


@lru_cache(maxsize=8)
def _schedule(first_year: int, last_year: int) -> pd.DataFrame:
    return _NYSE.schedule(start_date=f"{first_year}-01-01", end_date=f"{last_year}-12-31")


def _around(now: pd.Timestamp) -> pd.DataFrame:
    return _schedule(now.year - 1, now.year + 1)


def _now(now: pd.Timestamp | None) -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC") if now is None else now.tz_convert("UTC")


def last_finished_session(now: pd.Timestamp | None = None, settle: pd.Timedelta | None = None) -> date:
    """The most recent session whose closing bell rang at least `settle` ago."""
    now = _now(now)
    sched = _around(now)
    return sched[sched["market_close"] + (settle or pd.Timedelta(0)) <= now].index[-1].date()


def opened_sessions(n: int, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """The last n sessions that have opened (the newest may still be trading). Columns market_open/market_close, UTC."""
    now = _now(now)
    sched = _around(now)
    return sched[sched["market_open"] <= now].iloc[-n:]


def next_sessions(after: date, n: int) -> list[date]:
    """The n sessions after a date."""
    sched = _schedule(after.year, after.year + 1)
    return [ts.date() for ts in sched.index[sched.index.date > after][:n]]


def sessions(start: date, end: date) -> pd.DatetimeIndex:
    """Every session from start to end, inclusive."""
    return _NYSE.valid_days(start, end).tz_localize(None)
