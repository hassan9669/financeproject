import numpy as np
import pandas as pd
from providers.base import DataProvider
from prices import get_history


class FakeProvider(DataProvider):
    def history(self, ticker, start="2015-01-01"):
        rng = np.random.default_rng(0)
        idx = pd.bdate_range(end="2024-12-31", periods=400)
        close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 400)))
        return pd.DataFrame({"Open": close, "High": close * 1.01, "Low": close * 0.99, "Close": close,
                             "Volume": 1_000_000}, index=idx)


def test_history_returns_the_last_days_in_order():
    out = get_history("fake", FakeProvider(), days=50)
    assert out["ticker"] == "FAKE"
    assert len(out["points"]) == 50
    dates = [p["date"] for p in out["points"]]
    assert dates == sorted(dates)
    assert set(out["points"][0]) == {"date", "close"}