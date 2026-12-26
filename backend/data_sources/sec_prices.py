"""Closing prices from the SEC's fails-to-deliver files: official, free to republish, two to six weeks behind.

Each half-month file lists, for every settlement day, the securities with unsettled shares and "the closing price of
the security on the previous day". Most listed stocks have some fails on most days, so the files hold a close for most
sessions. The first half of a month is posted at the end of that month, the second half around the 15th of the next.
Prices are as traded: splits have to be undone here (adjust_splits).
"""

import io
import math
import re
import zipfile

import numpy as np
import pandas as pd

from backend import sec
from backend.providers.calendar import sessions

INDEX = "https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data"
FILE = re.compile(r'href="([^"]+/cnsfails(\d{6}[ab])[^"/]*\.zip)"')
FORWARD_RATIOS = (1.5, 2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 30, 50)
FORWARD_TOLERANCE = 0.06  # log distance from a clean ratio: the split day's own move sits on top of it
REVERSE_MIN = math.log(1.7)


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


def split_factor(log_jump: float, new_cusip: bool) -> float:
    """How many old shares one new share replaces, from a log price change (0.25 for a 4-for-1 split), or 1.0.

    A forward split lands close to a clean ratio. A reverse split always comes with a new CUSIP, which tells it apart
    from a stock that doubled."""
    if not math.isfinite(log_jump):
        return 1.0
    if log_jump < 0:
        ratio = min(FORWARD_RATIOS, key=lambda r: abs(math.log(r) + log_jump))
        return 1 / ratio if abs(math.log(ratio) + log_jump) <= FORWARD_TOLERANCE else 1.0
    if new_cusip and log_jump >= REVERSE_MIN:
        return float(max(round(math.exp(log_jump)), 2))
    return 1.0


def adjust_splits(closes: pd.Series, cusips: pd.Series) -> pd.Series:
    """As-traded closes of one stock, oldest first, restated in today's shares."""
    if closes.empty:
        return closes
    jump = np.diff(np.log(closes.to_numpy(dtype=float)), prepend=np.nan)
    new = np.r_[False, cusips.to_numpy()[1:] != cusips.to_numpy()[:-1]]
    factors = np.array([split_factor(d, n) for d, n in zip(jump, new, strict=True)])
    after = np.r_[np.cumprod(factors[::-1])[::-1][1:], 1.0]  # every split later than this row
    return closes * after
