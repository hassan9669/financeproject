"""Expected-move model: HAR regression on log Garman-Klass variance, with empirically calibrated bands.

The band multipliers were measured out of sample on 20 large-cap stocks (fit 2019-2022, tested 2023-2026):
a plain normal 1.00 / 1.96 sd band is slightly too wide at 68% and slightly too narrow at 95%.
"""

import numpy as np
import pandas as pd
import statsmodels.api as sm

HORIZONS = (1, 5)
LEVELS = (68, 95)
BAND_MULT = {(1, 68): 0.90, (1, 95): 2.01, (5, 68): 0.87, (5, 95): 1.91}
GK_K = 2 * np.log(2) - 1
VAR_FLOOR = 1e-7


def garman_klass(ohlc: pd.DataFrame) -> pd.Series:
    """Daily variance from OHLC, plus the squared overnight gap. The first row (no previous close) is dropped."""
    ron = np.log(ohlc["Open"] / ohlc["Close"].shift(1))
    hl = np.log(ohlc["High"] / ohlc["Low"])
    co = np.log(ohlc["Close"] / ohlc["Open"])
    # a flat session (high = low = open = previous close, common in thinly traded stocks) has zero variance, whose log
    # breaks the fit: floor it at a 0.03% daily move, as in research/volatility/universe_model.py
    return (ron**2 + 0.5 * hl**2 - GK_K * co**2).iloc[1:].clip(lower=VAR_FLOOR)


def _har_inputs(gk: pd.Series) -> pd.DataFrame:
    """Daily, weekly and monthly averages of log variance, each known at the close of its own row's day."""
    lg = np.log(gk)
    return pd.DataFrame({"d": lg, "w": lg.rolling(5).mean(), "m": lg.rolling(22).mean()})


def har_features(gk: pd.Series) -> pd.DataFrame:
    """Regressors for row t use data through day t-1 only."""
    return _har_inputs(gk).shift(1)


def fit_har(gk: pd.Series, horizon: int) -> dict:
    """OLS of log average variance over days t..t+horizon-1 on the HAR features."""
    y = np.log(gk.rolling(horizon).mean().shift(-(horizon - 1)))
    data = har_features(gk).assign(y=y).dropna()
    model = sm.OLS(data["y"], sm.add_constant(data[["d", "w", "m"]])).fit()
    return {"params": model.params, "mse": model.mse_resid}


def forecast_variance(gk: pd.Series, model: dict, horizon: int) -> float:
    """Total variance over the next `horizon` days, from data through the last row. Log-normal bias corrected."""
    x = _har_inputs(gk).iloc[-1]
    pred = model["params"]["const"] + (model["params"][["d", "w", "m"]] * x).sum()
    return float(horizon * np.exp(pred + 0.5 * model["mse"]))


def expected_move(price: float, variance: float, horizon: int) -> dict[str, tuple[float, float]]:
    """Price range for each confidence level, symmetric in log space."""
    out = {}
    for level in LEVELS:
        half_width = BAND_MULT[(horizon, level)] * np.sqrt(variance)
        out[str(level)] = (price * np.exp(-half_width), price * np.exp(half_width))
    return out
