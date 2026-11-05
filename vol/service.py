import pandas as pd
from vol.model import garman_klass, fit_har, forecast_variance, expected_move
from providers.base import DataProvider


def get_bands(ticker: str, provider: DataProvider) -> dict:
    df = provider.history(ticker)
    if len(df) < 300:                                   # also catches tickers that don't exist
        raise ValueError(f"not enough price history for {ticker}")
    gk = garman_klass(df)
    price = float(df["Close"].iloc[-1])
    result = {"ticker": ticker.upper(), "price": round(price, 2), "as_of": str(df.index[-1].date())}
    for horizon in (1, 5):
        model = fit_har(gk, horizon)
        variance = forecast_variance(gk, model, horizon)
        bands = expected_move(price, variance, horizon)
        result[f"{horizon}d"] = {level: [round(float(x), 2) for x in rng] for level, rng in bands.items()}
    return result