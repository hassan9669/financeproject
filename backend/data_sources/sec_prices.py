"""Closing prices from the SEC's fails-to-deliver files: official, free to republish, two to six weeks behind.

Each half-month file lists, for every settlement day, the securities with unsettled shares and "the closing price of
the security on the previous day". Most listed stocks have some fails on most days, so the files hold a close for most
sessions. The first half of a month is posted at the end of that month, the second half around the 15th of the next.
Prices are as traded: splits have to be undone here (adjust_splits).
"""

import io
import re
import zipfile

import numpy as np
import pandas as pd

from backend import sec
from backend.providers.calendar import sessions

INDEX = "https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data"
FILE = re.compile(r'href="([^"]+/cnsfails(\d{6}[ab])[^"/]*\.zip)"')
COLUMNS = ["settle", "cusip", "symbol", "fails", "name", "price"]
SPLIT_RATIOS = (1.5, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 25, 30, 40, 50)
SPLIT_TOLERANCE = 0.12  # log distance from a clean ratio: the split day's own move is on top of it


def files() -> dict[str, str]:
    """Half-month ("202611b") -> file URL, read off the SEC's page because the folder has moved over the years."""
    r = sec.fetch(INDEX)
    if r is None:
        return {}
    return {half: "https://www.sec.gov" + url for url, half in sorted(FILE.findall(r.text), key=lambda m: m[1])}


def parse(content: bytes) -> pd.DataFrame:
    """One zip as rows of (settle, cusip, symbol, fails, price); rows without a price are dropped."""
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    rows = [line.split("|") for line in text.splitlines()[1:]]
    rows = [[*r[:4], r[-1]] for r in rows if len(r) >= 6 and r[0].isdigit()]  # a company name can hold a "|"
    df = pd.DataFrame(rows, columns=["settle", "cusip", "symbol", "fails", "price"])
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df["fails"] = pd.to_numeric(df["fails"], errors="coerce")
    df["settle"] = pd.to_datetime(df["settle"], format="%Y%m%d", errors="coerce")
    df["symbol"] = df["symbol"].str.strip()
    df = df[(df["price"] > 0) & df["settle"].notna() & (df["symbol"] != "")]
    return df.reset_index(drop=True)


def price_dates(settle: pd.Series) -> pd.Series:
    """The session each price belongs to: the last one before the settlement day."""
    days = settle.drop_duplicates().sort_values()
    if days.empty:
        return settle
    open_days = sessions(days.iloc[0] - pd.Timedelta(days=10), days.iloc[-1])
    before = open_days[open_days.searchsorted(days.to_numpy()) - 1]
    return settle.map(dict(zip(days, before, strict=True)))


def split_factor(log_jump: float) -> float:
    """The price ratio of a split that explains a one-step log price change, or 1.0. A 4-for-1 split reads 0.25."""
    if not np.isfinite(log_jump) or abs(log_jump) < np.log(1.5) - 0.05:
        return 1.0
    logs = np.log(SPLIT_RATIOS)
    i = int(np.argmin(np.abs(logs - abs(log_jump))))
    if abs(logs[i] - abs(log_jump)) > SPLIT_TOLERANCE:
        return 1.0
    return float(np.exp(np.sign(log_jump) * logs[i]))


def adjust_splits(closes: pd.Series, split_dates: set | None = None) -> pd.Series:
    """Raw closes with splits undone, in today's share terms. With `split_dates` (from the company's own filings) only
    jumps within 10 days of one are treated as a split; without it every clean-ratio jump is."""
    lr = np.log(closes).diff().to_numpy()
    factors = np.array([split_factor(x) for x in lr])
    if split_dates is not None:
        near = np.array([any(abs((d - s).days) <= 10 for s in split_dates) for d in closes.index])
        factors = np.where(near, factors, 1.0)
    later = np.cumprod(factors[::-1])[::-1]  # product of every factor from this row on
    after = np.r_[later[1:], 1.0]
    return closes * after
