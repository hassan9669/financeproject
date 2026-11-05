import pandas as pd
import pandas_market_calendars as mcal
import db
from providers.base import DataProvider


def last_finished_session():
    """The most recent trading day whose closing bell has already rung (holidays and early closes handled)."""
    now = pd.Timestamp.now(tz="UTC")
    sched = mcal.get_calendar("NYSE").schedule(start_date=(now - pd.Timedelta(days=10)).date(), end_date=now.date())
    return sched[sched["market_close"] <= now].index[-1].date()


class CachedProvider(DataProvider):
    """Wraps another provider and remembers its answers in Postgres."""

    def __init__(self, inner: DataProvider):
        self.inner = inner

    def history(self, ticker: str, start: str = "2015-01-01") -> pd.DataFrame:
        symbol = ticker.upper()
        have = db.latest_date(symbol)
        if have is None or have < last_finished_session():
            fresh = self.inner.history(symbol, start)
            if not fresh.empty:
                db.save_history(symbol, fresh)
        return db.load_history(symbol, start)