import warnings
warnings.filterwarnings("ignore", message=".*inplace.*")
import pandas as pd
import yfinance as yf
from providers.base import DataProvider


class YahooProvider(DataProvider):
    def history(self, ticker: str, start: str = "2015-01-01") -> pd.DataFrame:
        df = yf.download(ticker, start=start, auto_adjust=True, progress=False)
        if isinstance(df.columns, pd.MultiIndex):          # newer yfinance nests the column names
            df.columns = df.columns.get_level_values(0)
        if df.empty:
            return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"])
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()         # blank 1: remove rows with missing values
        df.index = pd.to_datetime(df.index).tz_localize(None)                     # blank 2: strip the timezone
        now = pd.Timestamp.now(tz="America/New_York")
        if len(df) and df.index[-1].date() == now.date() and now.hour < 16:   # blank 3: the hour of the day
            df = df.iloc[:-1]                              # today's bar is unfinished: drop it
        return df