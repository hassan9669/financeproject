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
SHARES = "https://data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/CY{}Q{}I.json"
SHARES_DAYS = 200  # a share count this far from the price jump still counts as before or after it
# splits whose size the price alone gets wrong and no share count covers yet: (symbol, first session after) -> ratio
KNOWN_SPLITS = {("SNDK", "2026-11-20"): 8, ("MSTR", "2024-08-08"): 10}
# A fall this large (23%) with an 8-K item 2.01 that week is a spin-off: right 5 times of 5 on index stocks since 2021.
# Between 12% and 23% it was wrong as often as right, so smaller spin-offs stay unadjusted.
SPIN_OFF_FALL = -0.26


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


# ---- splits checked against reported share counts ----------------------------------------------------------


class ShareCounts:
    """Shares outstanding from the cover pages of 10-Ks and 10-Qs, every company at once, one request per quarter."""

    def __init__(self):
        self._quarters: dict[tuple[int, int], dict[int, tuple[pd.Timestamp, float]]] = {}

    def _quarter(self, year: int, q: int) -> dict[int, tuple[pd.Timestamp, float]]:
        if (year, q) not in self._quarters:
            r = sec.fetch(SHARES.format(year, q))
            data = r.json()["data"] if r is not None else []
            self._quarters[year, q] = {
                d["cik"]: (pd.Timestamp(d["end"]), float(d["val"])) for d in data if d["val"] > 0
            }
        return self._quarters[year, q]

    def ratio(self, cik: int, before: pd.Timestamp, after: pd.Timestamp) -> float | None:
        """Shares after the jump over shares before it, or None when either count is missing."""
        mid, seen = pd.Period(after, "Q"), []
        for k in range(-3, 4):
            p = mid + k
            if p.start_time <= pd.Timestamp.now():
                seen.append(self._quarter(p.year, p.quarter).get(cik))
        limit = pd.Timedelta(days=SHARES_DAYS)
        old = [s for s in seen if s and before - limit <= s[0] <= before]
        new = [s for s in seen if s and after <= s[0] <= after + limit]
        return min(new)[1] / max(old)[1] if old and new else None


def checked_factor(log_jump: float, new_cusip: bool, share_ratio) -> float:
    """split_factor, settled by share counts where they exist: a stock that fell by a third has as many shares as
    before, and one that split 10-for-1 on a bad day still has ten times as many. `share_ratio` runs only for a fall."""
    if not math.isfinite(log_jump) or log_jump >= 0:
        return split_factor(log_jump, new_cusip)
    if log_jump > -0.25:
        return 1.0
    shares = share_ratio()
    if shares is None:
        by_price = split_factor(log_jump, new_cusip)
        return by_price if new_cusip or by_price != 1 / 1.5 else 1.0  # 3-for-2 splits are rarer than falls of a third
    if shares < 1.35:
        return 1.0
    ratio = min(FORWARD_RATIOS, key=lambda r: abs(math.log(r / shares)))
    near = abs(math.log(ratio / shares)) <= 0.15 and abs(math.log(ratio) + log_jump) <= (0.15 if ratio == 1.5 else 0.25)
    return 1 / ratio if near else 1.0


def adjust_checked(
    closes: pd.Series,
    cusips: pd.Series,
    dates: pd.Series,
    symbol: str,
    share_ratio,
    spun_off=lambda before, after: False,
) -> pd.Series:
    """adjust_splits with every candidate split checked by `share_ratio(day before, day after)`. After a spin-off the
    earlier closes are restated to the level after it, which counts that day as no move."""
    if closes.empty:
        return closes
    jump = np.diff(np.log(closes.to_numpy(dtype=float)), prepend=np.nan)
    c, d, factors = cusips.to_numpy(), pd.DatetimeIndex(dates), np.ones(len(closes))
    for i in range(1, len(closes)):
        known = KNOWN_SPLITS.get((symbol, d[i].date().isoformat()))
        if known:
            factors[i] = 1 / known
        elif abs(jump[i]) >= 0.25:
            factors[i] = checked_factor(jump[i], c[i] != c[i - 1], lambda i=i: share_ratio(d[i - 1], d[i]))
            if factors[i] == 1 and jump[i] <= SPIN_OFF_FALL and spun_off(d[i - 1], d[i]):
                factors[i] = math.exp(jump[i])
    after = np.r_[np.cumprod(factors[::-1])[::-1][1:], 1.0]
    return closes * after
