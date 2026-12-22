"""T1: which part of the pre-FOMC window earns the return? Rules are registered in LEDGER.md (T1a, T1b, T1c).

python -m research.program.t1_fomc_split
"""

import numpy as np
import pandas as pd
from scipy import stats

from research.common import FOMC_DATES, nearest_by_vol, tstat
from research.program import data, ledger

COST = 1.0  # bps round trip, per leg
N_CONTROLS = 10
LEGS = {"T1a": "14:00 to close, day before", "T1b": "overnight", "T1c": "open to 13:59"}
SPLIT = pd.Timestamp("2016-02-23")  # first SPX Wednesday weeklys
# scheduled meetings before the minute data starts, second day, from federalreserve.gov/monetarypolicy/fomchistorical*
EARLY = pd.to_datetime([
    "2011-01-26", "2011-03-15", "2011-04-27", "2011-06-22", "2011-08-09", "2011-09-21", "2011-11-02", "2011-12-13",
    "2012-01-25", "2012-03-13", "2012-04-25", "2012-06-20", "2012-08-01", "2012-09-13", "2012-10-24", "2012-12-12",
    "2013-01-30", "2013-03-20", "2013-05-01", "2013-06-19", "2013-07-31", "2013-09-18", "2013-10-30", "2013-12-18",
    "2014-01-29", "2014-03-19", "2014-04-30", "2014-06-18", "2014-07-30", "2014-09-17", "2014-10-29", "2014-12-17",
    "2015-01-28", "2015-03-18", "2015-04-29", "2015-06-17", "2015-07-29", "2015-09-17", "2015-10-28", "2015-12-16",
    "2016-01-27", "2016-03-16", "2016-04-27", "2016-06-15", "2016-07-27", "2016-09-21", "2016-11-02", "2016-12-14"])  # fmt: skip


def vix_at_entry(dates, vix: pd.Series, lag: int = 2) -> pd.DataFrame:
    """For an announcement day D, the VIX close of session D-2 (the last one known at 14:00 on D-1) and the median of
    the 252 closes before it. lag=1 is the older script's version, which peeks at the entry day's close."""
    f = pd.DataFrame({"vix": vix, "med": vix.rolling(252).median().shift(1)})
    pos = f.index.searchsorted(pd.DatetimeIndex(dates)) - lag
    return f.iloc[pos].set_axis(pd.DatetimeIndex(dates))


def legs(m) -> pd.DataFrame:
    """Gross bps of each leg for the window ending on each day; NaN when the previous session is missing."""
    o, c = m.o, m.c
    buy, close, sell = np.roll(o[:, 270], 1), np.roll(c[:, 389], 1), o[:, 269]
    df = pd.DataFrame({"T1a": close / buy - 1, "T1b": o[:, 0] / close - 1, "T1c": sell / o[:, 0] - 1,
                       "full": sell / buy - 1}, index=m.dates) * 1e4  # fmt: skip
    return df[m.consecutive]


def ex_div_risk(idx) -> np.ndarray:
    """Third Friday to the next Monday of Mar/Jun/Sep/Dec, when SPY and QQQ go ex-dividend (prices are unadjusted)."""
    return np.asarray(idx.month % 3 == 0) & (
        (np.asarray(idx.day_of_week == 4) & np.asarray((idx.day >= 15) & (idx.day <= 21)))
        | (np.asarray(idx.day_of_week == 0) & np.asarray((idx.day >= 18) & (idx.day <= 24)))
    )


def controls(df: pd.DataFrame, events: pd.DatetimeIndex) -> pd.DataFrame:
    """Mean of the nearest-VIX non-FOMC windows from the same year, high VIX only, for every event."""
    near = np.zeros(len(df), bool)
    for d in np.where(df.index.isin(FOMC_DATES))[0]:
        near[max(0, d - 1) : d + 2] = True
    ok = ~near & (df["vix"] > df["med"]).to_numpy() & ~ex_div_risk(df.index)
    year, v, out = np.asarray(df.index.year), df["vix"].to_numpy(), {}
    for d in np.where(df.index.isin(events))[0]:
        pool = np.where(ok & (year == year[d]))[0]
        if len(pool):
            out[df.index[d]] = df.iloc[nearest_by_vol(pool, v, d, N_CONTROLS)][[*LEGS, "full"]].mean()
    return pd.DataFrame(out).T


def one_sided(x) -> float:
    return float(stats.t.sf(tstat(x), len(x) - 1))


def evaluate(net: pd.Series, ctrl_net: pd.Series):
    """(p for BH, own criteria met, summary) from net event returns and their matched controls."""
    part = {k: net[(net.index >= a) & (net.index <= b)] for k, (a, b) in data.PERIODS.items()}
    t = {k: tstat(x) for k, x in part.items()}
    ex = (net - ctrl_net.reindex(net.index)).dropna()
    ok = t["disc"] > 2 and t["val"] > 2 and tstat(net) > 3 and tstat(ex) > 2
    text = "; ".join(f"{k} n={len(x)} net {x.mean():.1f} bps t={t[k]:.2f}" for k, x in part.items())
    text += f"; pooled {net.mean():.1f} t={tstat(net):.2f}; excess over controls {ex.mean():.1f} t={tstat(ex):.2f}"
    text += f"; at 3 bps cost pooled {net.mean() + COST - 3:.1f}"
    return max(one_sided(x) for x in part.values()), ok, text


def line(label, x):
    print(f"  {label:44s} n={len(x):3d}  mean {x.mean():6.1f} bps  t={tstat(x):5.2f}")


def before_after(sym, vix):
    """Descriptive only: the overnight leg from daily bars, before and after Feb 2016."""
    d = data.load_daily_yahoo(sym, start="2010-12-01")
    gap = (d["Open"] / d["Close"].shift(1) - 1) * 1e4
    ev = EARLY.append(pd.DatetimeIndex(FOMC_DATES[FOMC_DATES < data.HOLDOUT_START]))
    ev = ev[ev.isin(gap.index)]
    v = vix_at_entry(ev, vix)
    for label, keep in (
        ("all meetings", np.ones(len(ev), bool)),
        ("VIX above median", (v["vix"] > v["med"]).to_numpy()),
    ):
        x = gap[ev[keep]]
        pre, post = x[x.index < SPLIT], x[x.index >= SPLIT]
        line(f"overnight, 2011 to Feb 2016, {label}", pre)
        line(f"overnight, Feb 2016 to Jun 2025, {label}", post)
        print(f"    after minus before: {post.mean() - pre.mean():.1f} bps, "
              f"Welch t={stats.ttest_ind(post, pre, equal_var=False).statistic:.2f}")  # fmt: skip


def main():
    ids = [f"{leg}-{s}" for leg in LEGS for s in ("SPY", "QQQ")]
    ledger.require(ids)
    vix, results = data.load_vix(), {}
    for sym in ("SPY", "QQQ"):
        df = legs(data.load_minutes(sym))
        df = df.join(vix_at_entry(df.index, vix))
        fomc = df[df.index.isin(FOMC_DATES)]
        ev = fomc[fomc["vix"] > fomc["med"]]
        ctrl = controls(df, ev.index)
        print(f"\n{sym}: {len(fomc)} meetings, {len(ev)} with VIX above median. Gross, descriptive:")
        for k, name in {**LEGS, "full": "full window"}.items():
            line(name, ev[k])
        peek = vix_at_entry(fomc.index, vix, lag=1)
        line("full window, older rule (entry-day VIX close)", fomc.loc[peek["vix"] > peek["med"], "full"])
        before_after(sym, vix)
        for leg in LEGS:
            results[f"{leg}-{sym}"] = evaluate(ev[leg] - COST, ctrl[leg] - COST)
    print()
    for t in ids:
        print(f"{t}: {results[t][2]}")
    ledger.record(results)


if __name__ == "__main__":
    main()
