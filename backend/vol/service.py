import pandas as pd

from backend.vol.model import HORIZONS, expected_move, fit_har, forecast_variance, garman_klass

MIN_HISTORY = 300  # enough rows for a stable HAR fit; also rejects tickers that don't exist


def get_bands(ticker: str, prices: pd.DataFrame) -> dict:
    if len(prices) < MIN_HISTORY:
        raise ValueError(f"not enough price history for {ticker}")
    gk = garman_klass(prices)
    price = float(prices["Close"].iloc[-1])
    result = {"ticker": ticker.upper(), "price": round(price, 2), "as_of": prices.index[-1].date()}
    for horizon in HORIZONS:
        variance = forecast_variance(gk, fit_har(gk, horizon), horizon)
        bands = expected_move(price, variance, horizon)
        result[f"{horizon}d"] = {level: (round(lo, 2), round(hi, 2)) for level, (lo, hi) in bands.items()}
    return result
