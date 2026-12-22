"""Daily panel of the top-150 stocks built from stock_5min/, and the shared scoring rule for T3 onward."""

from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from research.common import NYSE, tstat
from research.program import data


@cache
def sessions() -> pd.DatetimeIndex:
    return NYSE.valid_days("2017-01-01", data.check_end()).tz_localize(None).as_unit("ns")


@cache
def load():
    """(open, close, dollar volume), each days x stocks. Open is the 9:30 bar's open, close the last regular bar's close
    (15:55 to 16:00, or the last bar of an early close). Split-adjusted, not dividend-adjusted."""
    files = [p for p in sorted(Path("stock_5min").glob("*/*.parquet")) if int(p.parent.name) <= data.check_end().year]
    days = sessions()
    inst = {n: k for k, n in enumerate(sorted({p.stem for p in files}))}
    O, C, V = np.full((3, len(days), len(inst)), np.nan)
    early = NYSE.early_closes(NYSE.schedule("2017-01-01", data.check_end())).index.as_unit("ns")
    last = np.where(days.isin(early), 12 * 60 + 55, 15 * 60 + 55)

    def one(p):
        df = data.read_parquet([p], "t", columns=["t", "o", "c", "v"]).drop_duplicates("t")
        if df.empty:
            return
        t = pd.DatetimeIndex(df["t"])
        data.assert_clean(t)
        d, m, k = days.get_indexer(t.normalize().as_unit("ns")), np.asarray(t.hour * 60 + t.minute), inst[p.stem]
        first, end = (d >= 0) & (m == 570), (d >= 0) & (m == last[d])
        O[d[first], k], C[d[end], k] = df["o"].to_numpy()[first], df["c"].to_numpy()[end]
        dv = pd.Series((df["c"] * df["v"]).to_numpy()[d >= 0]).groupby(d[d >= 0]).sum()
        V[dv.index, k] = dv

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, files))
    return days, O, C, V


def trailing_mean(x, n, need):
    """Mean of rows d-n+1 to d."""
    return pd.DataFrame(x).rolling(n, min_periods=need).mean().to_numpy()


def quintiles(signal, y, min_stocks=100, vol=None):
    """Per row: top fifth minus bottom fifth of `signal` in bps of `y`. With `vol`, also the same trade on the
    nearest-volatility stocks from the middle three fifths."""
    out, match = np.full((2, len(y)), np.nan)
    for d in range(len(y)):
        ok = np.where(np.isfinite(signal[d]) & (True if vol is None else np.isfinite(vol[d])))[0]
        if len(ok) < min_stocks or not np.isfinite(y[d, ok]).any():
            continue
        order, q = ok[np.argsort(signal[d, ok], kind="stable")], len(ok) // 5
        lo, mid, hi = order[:q], order[q:-q], order[-q:]
        out[d] = (np.nanmean(y[d, hi]) - np.nanmean(y[d, lo])) * 1e4
        if vol is not None:
            near = [mid[np.abs(vol[d, mid][None] - vol[d, side][:, None]).argmin(1)] for side in (hi, lo)]
            match[d] = (np.nanmean(y[d, near[0]]) - np.nanmean(y[d, near[1]])) * 1e4
    return out, match


def evaluate(gross: pd.Series, excess: pd.Series, cost: float):
    """(p for BH, own criteria met, summary). The bar is the one used since T1: net t > 2 in each period, pooled net
    t > 3, pooled gross excess over the control t > 2. One observation per date."""
    gross, excess = gross.dropna(), excess.dropna()
    data.assert_clean(gross.index)
    net, ts, ps, text = gross - cost, [], [], []
    for k, (a, b) in data.PERIODS.items():
        x = net[(net.index >= a) & (net.index <= b)]
        ts.append(tstat(x))
        ps.append(float(stats.t.sf(ts[-1], len(x) - 1)))
        text.append(f"{k} n={len(x)} gross {x.mean() + cost:.2f} bps, net {x.mean():.2f} t={ts[-1]:.2f}")
    text.append(f"pooled gross {gross.mean():.2f} t={tstat(gross):.2f}, net {net.mean():.2f} t={tstat(net):.2f}")
    text.append(f"excess over control {excess.mean():.2f} t={tstat(excess):.2f}")
    return max(ps), min(ts) > 2 and tstat(net) > 3 and tstat(excess) > 2, "; ".join(text)
