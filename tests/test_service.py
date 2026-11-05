import numpy as np
import pandas as pd
import pytest
from providers.base import DataProvider
from vol.service import get_bands


class FakeProvider(DataProvider):
    """400 days of invented prices: no internet needed."""

    def __init__(self, days=400):
        self.days = days

    def history(self, ticker, start="2015-01-01"):
        rng = np.random.default_rng(0)
        idx = pd.bdate_range(end="2024-12-31", periods=self.days)
        close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, self.days)))
        open_ = np.r_[100.0, close[:-1]] * (1 + rng.normal(0, 0.002, self.days))
        high = np.maximum(open_, close) * 1.003
        low = np.minimum(open_, close) * 0.997
        return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": 1_000_000}, index=idx)


def test_bands_have_the_right_shape():
    out = get_bands("fake", FakeProvider())
    assert out["ticker"] == "FAKE"
    for horizon in ("1d", "5d"):
        lo68, hi68 = out[horizon]["68"]
        lo95, hi95 = out[horizon]["95"]
        assert lo95 < lo68 < out["price"] < hi68 < hi95


def test_five_day_band_is_wider_than_one_day_band():
    out = get_bands("fake", FakeProvider())
    assert out["5d"]["68"][1] - out["5d"]["68"][0] > out["1d"]["68"][1] - out["1d"]["68"][0]


def test_too_little_history_is_rejected():
    with pytest.raises(ValueError):
        get_bands("fake", FakeProvider(days=100))