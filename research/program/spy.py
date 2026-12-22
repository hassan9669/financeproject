"""SPY daily closes from the minute bars, trailing volatility, and volatility-matched control windows (T4, T5)."""

import numpy as np
import pandas as pd

from research.common import nearest_by_vol
from research.program import data, panel

N_CONTROLS = 10


def closes() -> pd.Series:
    """Close on every NYSE session; NaN on early closes and incomplete days, which the minute files leave out."""
    m = data.load_minutes("SPY")
    return pd.Series(m.c[:, 389], index=m.dates.as_unit("ns")).reindex(panel.sessions())


def hold(c: pd.Series, n: int) -> pd.Series:
    """Return in bps of buying the close n sessions earlier and selling this close."""
    return (c / c.shift(n) - 1) * 1e4


def trailing_vol(c: pd.Series, n: int) -> pd.Series:
    """20-session volatility known at the entry close."""
    return np.log(c).diff().rolling(20, min_periods=15).std().shift(n)


def matched_excess(r: pd.Series, vol: pd.Series, exits: pd.DatetimeIndex, banned: np.ndarray) -> pd.Series:
    """Event return minus the mean of the nearest-volatility non-event windows ending in the same year."""
    ok = (r.notna() & vol.notna()).to_numpy() & ~banned
    year, v, out = np.asarray(r.index.year), vol.to_numpy(), {}
    for d in np.where(r.index.isin(exits) & (r.notna() & vol.notna()).to_numpy())[0]:
        pool = np.where(ok & (year == year[d]))[0]
        out[r.index[d]] = r.iloc[d] - r.iloc[nearest_by_vol(pool, v, d, N_CONTROLS)].mean()
    return pd.Series(out)
