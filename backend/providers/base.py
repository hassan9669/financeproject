from abc import ABC, abstractmethod
from datetime import date

import pandas as pd

PRICE_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


class DataProvider(ABC):
    """The contract every data source must keep. An unknown ticker returns an empty frame / None, never raises."""

    @abstractmethod
    def daily(self, ticker: str, start: date, end: date) -> pd.DataFrame:
        """Finished daily sessions from start to end inclusive.

        Index: dates (no timezone), oldest first. Columns, in order: PRICE_COLUMNS.
        Adjusted for splits and dividends. No missing values.
        """

    @abstractmethod
    def intraday(self, ticker: str, start: pd.Timestamp, end: pd.Timestamp, minutes: int) -> pd.DataFrame:
        """Bars of `minutes` length starting in [start, end). Index: UTC bar-start times. Columns: PRICE_COLUMNS.

        Unadjusted (intraday windows are too short for corporate actions to matter).
        """

    @abstractmethod
    def snapshot(self, ticker: str) -> dict | None:
        """Latest trade as {"price": float, "time": UTC Timestamp}, or None if unknown."""
