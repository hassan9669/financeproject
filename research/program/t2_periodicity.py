"""T2: does a stock's return in a half-hour slot predict its return in the same slot over the next days? Rules are
registered in LEDGER.md (T2a, T2b, T2c).

python -m research.program.t2_periodicity
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from research.common import NYSE, tstat
from research.program import data, ledger

SLOTS, SLOT_BARS, LAGS, MIN_LAGS = 13, 6, 5, 4
SIDES, MIN_STOCKS = 5, 100  # quintiles
COST = 6.0  # bps per slot: 1.5 per side, two sides, two legs
TESTS = {"T2a": slice(None), "T2b": slice(0, 1), "T2c": slice(12, 13)}
NAMES = {"T2a": "all 13 slots", "T2b": "9:30-10:00", "T2c": "15:30-16:00"}


def load() -> tuple[pd.DatetimeIndex, np.ndarray]:
    """Sessions and slot returns (days, stocks, 13): first bar's open to last bar's close, NaN if either is missing."""
    files = [p for p in sorted(Path("stock_5min").glob("*/*.parquet")) if int(p.parent.name) <= data.check_end().year]
    days = NYSE.valid_days("2017-01-01", data.check_end()).tz_localize(None).as_unit("ns")
    inst = {n: k for k, n in enumerate(sorted({p.stem for p in files}))}
    R = np.full((len(days), len(inst), SLOTS), np.nan)

    def one(p):
        df = data.read_parquet([p], "t", columns=["t", "o", "c"]).drop_duplicates("t")
        if df.empty:
            return
        t = pd.DatetimeIndex(df["t"])
        data.assert_clean(t)
        d = days.get_indexer(t.normalize().as_unit("ns"))
        bar = np.asarray((t.hour * 60 + t.minute - 570) // 5)
        ok = (d >= 0) & (bar >= 0) & (bar < SLOTS * SLOT_BARS)
        O, C = np.full((2, len(days), SLOTS * SLOT_BARS), np.nan)
        O[d[ok], bar[ok]], C[d[ok], bar[ok]] = df["o"].to_numpy()[ok], df["c"].to_numpy()[ok]
        r = C[:, SLOT_BARS - 1 :: SLOT_BARS] / O[:, ::SLOT_BARS] - 1
        hit = np.unique(d[ok])
        R[hit, inst[p.stem]] = r[hit]

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, files))
    return days, R


def lag_mean(R):
    """Mean over the previous 5 sessions, needing at least 4 of them; row d uses days d-5 to d-1 only."""
    n, s = np.zeros(R.shape, np.int8), np.zeros(R.shape)
    for k in range(1, LAGS + 1):
        n[k:] += np.isfinite(R[:-k])
        s[k:] += np.nan_to_num(R[:-k])
    return np.where(n >= MIN_LAGS, s / np.maximum(n, 1), np.nan)


def spread(signal, R):
    """Top minus bottom quintile return in bps, per day and slot, and the rank correlation."""
    out, ic = np.full((2, len(R), SLOTS), np.nan)
    for d in range(len(R)):
        for s in range(SLOTS):
            ok = np.isfinite(signal[d, :, s])
            if ok.sum() < MIN_STOCKS:
                continue
            x, y = signal[d, ok, s], R[d, ok, s]
            order, q = np.argsort(x, kind="stable"), len(x) // SIDES
            if not np.isfinite(y).any():
                continue  # early close
            out[d, s] = (np.nanmean(y[order[-q:]]) - np.nanmean(y[order[:q]])) * 1e4
            both = np.isfinite(y)
            ic[d, s] = np.corrcoef(stats.rankdata(x[both]), stats.rankdata(y[both]))[0, 1]
    return out, ic


def analyse(R):
    """Same-slot spread, its rank correlation, and the control: the same stocks' mean return in the 12 other slots."""
    same = lag_mean(R)
    other = (same.sum(2, keepdims=True) - same) / (SLOTS - 1)
    good = np.isfinite(same) & np.isfinite(other)  # score both signals on identical stock-slots
    g, ic = spread(np.where(good, same, np.nan), R)
    c, _ = spread(np.where(good, other, np.nan), R)
    return g, ic, c


def evaluate(days, g, ic, c, sl):
    def daily(a):
        a = pd.DataFrame(a[:, sl], index=days).dropna()  # days with every slot of the test
        return a.mean(axis=1)

    gross, net, ex, rank = daily(g), daily(g) - COST, daily(g - c), daily(ic)
    ps, ts, text = [], [], []
    for k, (a, b) in data.PERIODS.items():
        x, y = net[a:b], gross[a:b]
        ts.append(tstat(x))
        ps.append(float(stats.t.sf(ts[-1], len(x) - 1)))
        text.append(f"{k} n={len(x)} days gross {y.mean():.2f} bps t={tstat(y):.2f}, net {x.mean():.2f} t={ts[-1]:.2f}, "
                    f"IC {rank[a:b].mean():.4f} t={tstat(rank[a:b]):.2f}")  # fmt: skip
    text.append(f"pooled gross excess over other-slot control {ex.mean():.2f} t={tstat(ex):.2f}")
    text.append(f"break-even cost {gross.mean() / 4:.2f} bps per side")
    ok = min(ts) > 2 and tstat(net) > 3 and tstat(ex) > 2
    return max(ps), ok, "; ".join(text)


def main():
    ledger.require(TESTS)
    days, R = load()
    print(f"{len(days)} sessions to {days[-1].date()}, {R.shape[1]} stocks, "
          f"median {np.median(np.isfinite(R[:, :, 0]).sum(1)):.0f} with a first slot per day")  # fmt: skip
    g, ic, c = analyse(R)
    print("gross bps by slot, discovery / validation:")
    for k, (a, b) in data.PERIODS.items():
        print(f"  {k:4s}", " ".join(f"{v:5.1f}" for v in np.nanmean(g[(days >= a) & (days <= b)], axis=0)))
    res = {t: evaluate(days, g, ic, c, sl) for t, sl in TESTS.items()}
    for t, r in res.items():
        print(f"{t} ({NAMES[t]}): {r[2]}")
    ledger.record(res)


if __name__ == "__main__":
    main()
