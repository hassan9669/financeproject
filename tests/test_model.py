import math
import numpy as np
import pandas as pd
import pytest
from vol.model import (garman_klass, har_features, fit_har, forecast_variance,
                       earnings_sd, expected_move)


def test_garman_klass_known_value():
    df = pd.DataFrame({"Open": [99, 101], "High": [101, 103], "Low": [98, 100], "Close": [100, 102]},
                      index=pd.to_datetime(["2024-01-02", "2024-01-03"]))
    gk = garman_klass(df)
    expected = (math.log(101 / 100) ** 2 + 0.5 * math.log(103 / 100) ** 2
                - (2 * math.log(2) - 1) * math.log(102 / 101) ** 2)
    assert len(gk) == 1
    assert gk.iloc[0] == pytest.approx(expected)


def test_har_features_have_no_lookahead():
    rng = np.random.default_rng(0)
    gk = pd.Series(np.exp(rng.normal(-9, 0.3, 100)))
    before = har_features(gk)
    changed = gk.copy()
    changed.iloc[-10:] = 1.0                       # wildly change the last 10 days
    after = har_features(changed)
    pd.testing.assert_frame_equal(before.iloc[:-9], after.iloc[:-9])   # earlier rows must not move
    assert list(before.columns) == ["d", "w", "m"]


def test_forecast_recovers_typical_variance():
    rng = np.random.default_rng(1)
    gk = pd.Series(1e-4 * np.exp(rng.normal(0, 0.3, 1500)))
    for h in (1, 5):
        model = fit_har(gk, h)
        assert list(model["params"].index) == ["const", "d", "w", "m"]
        f = forecast_variance(gk, model, h)
        assert f == pytest.approx(h * gk.mean(), rel=0.2)


def test_earnings_sd_uses_only_the_past():
    dates = pd.date_range("2024-01-01", periods=12, freq="MS")
    returns = pd.Series([0.01, -0.02, 0.03, -0.04, 0.05, 0.9, 0, 0, 0, 0, 0, 0], index=dates)
    as_of = dates[5]                                 # the 0.9 move is "today": must be ignored
    expected = math.sqrt(np.mean(np.array([0.01, -0.02, 0.03, -0.04, 0.05]) ** 2))
    assert earnings_sd(returns, dates, as_of) == pytest.approx(expected)
    assert earnings_sd(returns, dates, dates[3]) is None    # only 3 past events


def test_expected_move_bands():
    out = expected_move(100.0, 1e-4, 1)
    assert out["68"][1] == pytest.approx(100 * math.exp(0.90 * 0.01))
    assert out["95"][0] == pytest.approx(100 * math.exp(-2.01 * 0.01))
    earn = expected_move(100.0, 1e-4, 1, earn_sd=0.05)
    assert earn["68"] is None
    assert earn["95"][1] == pytest.approx(100 * math.exp(2.71 * 0.05))