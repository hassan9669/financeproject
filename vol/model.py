"""Expected-move model: HAR on Garman-Klass variance, with calibrated bands."""
import numpy as np
import pandas as pd
import statsmodels.api as sm

# Measured out of sample on 20 stocks (fit 2019-2022, tested 2023-2026)
BAND_MULT = {(1, 68): 0.90, (1, 95): 2.01, (5, 68): 0.87, (5, 95): 1.91}
EARNINGS_MULT_95 = 2.71


def garman_klass(ohlc: pd.DataFrame) -> pd.Series:
    prev_close = ohlc["Close"].shift(1)
    ron = np.log(ohlc["Open"] / prev_close)                     # overnight gap
    hl = np.log(ohlc["High"] / ohlc["Low"])
    co = np.log(ohlc["Close"] / ohlc["Open"])
    gk = ron ** 2 + 0.5 * hl ** 2 - (2 * np.log(2) - 1) * co ** 2
    return gk.iloc[1:]  # drop the first row, which has no previous close


def har_features(gk: pd.Series) -> pd.DataFrame:
    lg = np.log(gk)
    d = lg.shift(1)
    w = lg.rolling(5).mean().shift(1)
    m = lg.rolling(22).mean().shift(1)
    return pd.DataFrame({"d": d, "w": w, "m": m})

def fit_har(gk: pd.Series, horizon: int) -> dict:
    X = har_features(gk)
    y = np.log(gk.rolling(horizon).mean().shift(-(horizon - 1)))   # log of the average over days t..t+horizon-1
    data = X.copy()
    data["y"] = y
    data = data.dropna()                                           # keep rows where inputs and target both exist
    model = sm.OLS(data["y"], sm.add_constant(data[["d", "w", "m"]])).fit()
    return {"params": model.params, "mse": model.mse_resid}


def forecast_variance(gk: pd.Series, model: dict, horizon: int) -> float:
    lg = np.log(gk)
    x = pd.Series({"const": 1.0,
                   "d": lg.iloc[-1],              # today's value (it's "yesterday" from tomorrow's point of view)
                   "w": lg.iloc[-5:].mean(),      # average of the last 5 days, through today
                   "m": lg.iloc[-22:].mean()})    # average of the last 22 days, through today
    pred = (model["params"] * x).sum()
    return horizon * np.exp(pred + 0.5 * model["mse"])


def earnings_sd(returns: pd.Series, earnings_dates, as_of) -> float | None:
    past = returns[returns.index.isin(earnings_dates) & (returns.index < as_of)]   # earnings days strictly before as_of
    past = past.iloc[-8:]                                                          # the last 8
    if len(past) < 4:
        return None
    return float(np.sqrt((past ** 2).mean()))


def expected_move(price: float, variance: float, horizon: int, earn_sd: float | None = None) -> dict:
    if horizon == 1 and earn_sd is not None:
        hw = EARNINGS_MULT_95 * earn_sd
        return {"68": None, "95": (price * np.exp(-hw), price * np.exp(hw))}
    out = {}
    for level in (68, 95):
        hw = BAND_MULT[(horizon, level)] * np.sqrt(variance)           # half-width of the band
        out[str(level)] = (price * np.exp(-hw), price * np.exp(hw))
    return out