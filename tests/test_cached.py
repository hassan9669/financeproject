import numpy as np
import pandas as pd
import pytest
import db
from providers.base import DataProvider
from providers.cached import CachedProvider, last_finished_session

SYM = "ZZTEST"


class CountingProvider(DataProvider):
    def __init__(self):
        self.calls = 0

    def history(self, ticker, start="2015-01-01"):
        self.calls += 1
        rng = np.random.default_rng(0)
        idx = pd.bdate_range(end=last_finished_session(), periods=300)
        close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 300)))
        return pd.DataFrame({"Open": close, "High": close * 1.01, "Low": close * 0.99, "Close": close,
                             "Volume": 1_000_000}, index=idx)


@pytest.fixture(autouse=True)
def clean():
    db.init_schema()
    with db.connect() as conn:
        conn.execute("DELETE FROM daily_prices WHERE symbol = %s", (SYM,))
    yield
    with db.connect() as conn:
        conn.execute("DELETE FROM daily_prices WHERE symbol = %s", (SYM,))


def test_second_request_comes_from_the_database():
    inner = CountingProvider()
    p = CachedProvider(inner)
    first = p.history(SYM)
    second = p.history(SYM)
    assert inner.calls == 1
    assert len(first) == 300 and len(second) == 300
    assert list(second.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert second.index.is_monotonic_increasing
    assert np.allclose(first["Close"], second["Close"])


def test_stale_data_is_refreshed():
    inner = CountingProvider()
    p = CachedProvider(inner)
    old = inner.history(SYM).iloc[:-5]          # pretend we stored data that ends 5 days early
    inner.calls = 0
    db.save_history(SYM, old)
    out = p.history(SYM)
    assert inner.calls == 1
    assert out.index[-1].date() == last_finished_session()