import math

import numpy as np
import pandas as pd
import pytest

from backend.vol.model import expected_move, fit_har, forecast_variance, garman_klass, har_features


def test_garman_klass_known_value():
    df = pd.DataFrame(
        {"Open": [99, 101], "High": [101, 103], "Low": [98, 100], "Close": [100, 102]},
        index=pd.to_datetime(["2024-01-02", "2024-01-03"]),
    )
    gk = garman_klass(df)
    expected = (
        math.log(101 / 100) ** 2 + 0.5 * math.log(103 / 100) ** 2 - (2 * math.log(2) - 1) * math.log(102 / 101) ** 2
    )
    assert len(gk) == 1
    assert gk.iloc[0] == pytest.approx(expected)


def test_har_features_have_no_lookahead():
    rng = np.random.default_rng(0)
    gk = pd.Series(np.exp(rng.normal(-9, 0.3, 100)))
    before = har_features(gk)
    changed = gk.copy()
    changed.iloc[-10:] = 1.0  # wildly change the last 10 days
    after = har_features(changed)
    pd.testing.assert_frame_equal(before.iloc[:-9], after.iloc[:-9])  # earlier rows must not move
    assert list(before.columns) == ["d", "w", "m"]


def test_forecast_uses_the_same_inputs_as_training():
    """The forecast for tomorrow must equal the model applied to tomorrow's feature row."""
    rng = np.random.default_rng(2)
    gk = pd.Series(1e-4 * np.exp(rng.normal(0, 0.3, 500)))
    model = fit_har(gk, 1)
    tomorrow = har_features(pd.concat([gk, pd.Series([1.0])], ignore_index=True)).iloc[-1]
    manual = np.exp(model["params"]["const"] + (model["params"][["d", "w", "m"]] * tomorrow).sum() + 0.5 * model["mse"])
    assert forecast_variance(gk, model, 1) == pytest.approx(manual)


def test_forecast_recovers_typical_variance():
    rng = np.random.default_rng(1)
    gk = pd.Series(1e-4 * np.exp(rng.normal(0, 0.3, 1500)))
    for h in (1, 5):
        model = fit_har(gk, h)
        assert list(model["params"].index) == ["const", "d", "w", "m"]
        assert forecast_variance(gk, model, h) == pytest.approx(h * gk.mean(), rel=0.2)


def test_expected_move_bands():
    out = expected_move(100.0, 1e-4, 1)
    assert out["68"][1] == pytest.approx(100 * math.exp(0.90 * 0.01))
    assert out["95"][0] == pytest.approx(100 * math.exp(-2.01 * 0.01))
