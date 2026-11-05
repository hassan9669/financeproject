from abc import ABC, abstractmethod
import pandas as pd


class DataProvider(ABC):
    """The contract every data source must keep."""

    @abstractmethod
    def history(self, ticker: str, start: str = "2015-01-01") -> pd.DataFrame:
        """Daily prices for one ticker.

        Index: dates (no timezone), oldest first.
        Columns, in this order: Open, High, Low, Close, Volume.
        Adjusted for splits and dividends. No missing values.
        Only FINISHED trading days: today's bar is dropped until the market has closed.
        """