"""Prices at chosen 5-minute bars for every stock in stock_5min/ (T8, T13, T16)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from research.program import data, panel


def load(points: dict) -> tuple[list, dict]:
    """`points` maps a name to (bar index, 'o' or 'c'); bar 0 starts 9:30. Returns stock names and days x stocks arrays."""
    files = [p for p in sorted(Path("stock_5min").glob("*/*.parquet")) if int(p.parent.name) <= data.check_end().year]
    days, names = panel.sessions(), sorted({p.stem for p in files})
    col = {n: k for k, n in enumerate(names)}
    out = {n: np.full((len(days), len(names)), np.nan) for n in points}

    def one(p):
        df = data.read_parquet([p], "t", columns=["t", "o", "c"]).drop_duplicates("t")
        if df.empty:
            return
        t = pd.DatetimeIndex(df["t"])
        data.assert_clean(t)
        d, bar = days.get_indexer(t.normalize().as_unit("ns")), np.asarray((t.hour * 60 + t.minute - 570) // 5)
        for n, (b, side) in points.items():
            hit = (d >= 0) & (bar == b)
            out[n][d[hit], col[p.stem]] = df[side].to_numpy()[hit]

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, files))
    return names, out


def lag(x, n=1):
    return np.vstack([np.full((n, x.shape[1]), np.nan), x[:-n]])


def daily_vol(C):
    """21-day volatility of close-to-close returns, known at the previous close."""
    return lag(pd.DataFrame(C / lag(C) - 1).rolling(21, min_periods=15).std().to_numpy())
