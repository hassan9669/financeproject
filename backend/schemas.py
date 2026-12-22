from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PriceRange = tuple[float, float]


class Band(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    p68: PriceRange = Field(alias="68")
    p95: PriceRange = Field(alias="95")


class Bands(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    ticker: str
    price: float
    as_of: date
    one_day: Band = Field(alias="1d")
    five_day: Band = Field(alias="5d")
    sessions: list[date]  # the next 5 sessions after as_of; 1d lands on the first, 5d on the last


class Point(BaseModel):
    t: str  # a date for daily ranges, a UTC timestamp for intraday
    close: float


class Session(BaseModel):
    date: date
    open: datetime
    close: datetime


class History(BaseModel):
    ticker: str
    range: str
    intraday: bool
    sessions: list[Session]
    points: list[Point]


class Extended(BaseModel):
    label: str
    price: float
    change: float
    change_pct: float


class Quote(BaseModel):
    ticker: str
    price: float
    prev_close: float
    change: float
    change_pct: float
    status: Literal["open", "closed"]
    session: date
    as_of: date
    trade_time: datetime | None
    opens: datetime
    closes: datetime
    extended: Extended | None
