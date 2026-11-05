from datetime import date

import numpy as np
import pandas as pd

from backend.providers.base import PRICE_COLUMNS, DataProvider


def make_prices(days: int = 400, end: str | pd.Timestamp | date = "2024-12-31", seed: int = 0) -> pd.DataFrame:
    """Invented but internally consistent daily OHLCV (High >= max(Open, Close), Low <= min)."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=pd.Timestamp(end), periods=days)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, days)))
    open_ = np.r_[100.0, close[:-1]] * (1 + rng.normal(0, 0.002, days))
    return pd.DataFrame(
        {
            "Open": open_,
            "High": np.maximum(open_, close) * 1.003,
            "Low": np.minimum(open_, close) * 0.997,
            "Close": close,
            "Volume": 1_000_000.0,
        },
        index=idx,
    )


class FakeProvider(DataProvider):
    """A data source that needs no internet. Records each daily() call; `scale` mimics a split re-adjusting history."""

    def __init__(self, days: int = 2000, end: str | pd.Timestamp | date = "2024-12-31", known: bool = True):
        self.prices = make_prices(days, end) if known else make_prices(1).iloc[:0]
        self.scale = 1.0
        self.calls: list[tuple[date, date]] = []

    def daily(self, ticker, start, end):
        self.calls.append((start, end))
        df = self.prices.loc[pd.Timestamp(start) : pd.Timestamp(end)].copy()
        df[["Open", "High", "Low", "Close"]] *= self.scale
        return df

    def intraday(self, ticker, start, end, minutes):
        idx = pd.date_range(start, end, freq=f"{minutes}min", inclusive="left")
        c = np.linspace(100, 101, len(idx))
        return pd.DataFrame({"Open": c, "High": c, "Low": c, "Close": c, "Volume": 1.0}, index=idx)[PRICE_COLUMNS]

    def snapshot(self, ticker):
        return {"price": 101.5, "time": pd.Timestamp.now(tz="UTC")}


class MemoryDB:
    """Stands in for backend.db so caching logic can be tested without Postgres."""

    def __init__(self):
        self.data: dict[str, pd.DataFrame] = {}

    def load_history(self, symbol):
        return self.data.get(symbol, make_prices(1).iloc[:0]).copy()

    def save_history(self, symbol, df):
        old = self.data.get(symbol)
        merged = df if old is None else pd.concat([old[~old.index.isin(df.index)], df]).sort_index()
        self.data[symbol] = merged[PRICE_COLUMNS]

    def replace_history(self, symbol, df):
        self.data[symbol] = df[PRICE_COLUMNS].copy()
