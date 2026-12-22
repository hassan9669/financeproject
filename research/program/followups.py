"""Does the month-end Treasury result hold up, and does it show elsewhere? T33 to T37, then a placebo check.

python -m research.program.followups
"""

import numpy as np
import pandas as pd
from scipy import stats

from research.common import tstat
from research.program import data, ledger, panel
from research.program.etfs import load, matched, month_end

COSTS = {"T34": 1.0, "T35": 2.0, "T36": 2.0, "T37": 2.0}
IDS = ["T33", *COSTS]


def last_days(index: pd.DatetimeIndex) -> pd.Series:
    """1 on the last session of each month (30 June 2025 is one), else 0."""
    m = pd.Series(index.to_period("M"), index)
    return (m != m.shift(-1)).astype(int)


def window_control(r, pos, width):
    """Matched control that skips every day whose window overlaps the event window."""
    near = (pos != 0).astype(int).rolling(2 * width - 1, center=True, min_periods=1).max().astype(bool) & (pos == 0)
    return matched(r.mask(near), pos)


def t33():
    g, _ = month_end("IEF", start="2002-07-01")
    g = g.dropna()
    refund = g.index.month.isin([2, 5, 8, 11])
    a, b = g[refund], g[~refund]
    w = stats.ttest_ind(a, b, equal_var=False, alternative="greater")
    text = (f"refunding months n={len(a)} gross {a.mean():.2f} bps t={tstat(a):.2f}; others n={len(b)} gross "
            f"{b.mean():.2f} t={tstat(b):.2f}; difference {a.mean() - b.mean():.2f} t={w.statistic:.2f}")  # fmt: skip
    return float(w.pvalue), bool(w.statistic > 2), text


def t34():
    c = load(["IEF"])["IEF"].dropna()
    r, pos = (c.shift(-3) / c - 1) * 1e4, -last_days(c.index)
    return -r[pos != 0], window_control(r, pos, 3)


def t36():
    P = load(["LQD", "IEF"]).dropna()
    r = P.pct_change()
    beta = (r["LQD"].rolling(60).cov(r["IEF"]) / r["IEF"].rolling(60).var()).shift(3)
    three = P / P.shift(3) - 1
    h, pos = (three["LQD"] - beta * three["IEF"]) * 1e4, last_days(P.index)
    return h[pos != 0], window_control(h, pos, 3)


def t37():
    P = load(["FXE", "SPY"]).dropna()
    end = last_days(P.index)
    start = P["SPY"].where(end == 1).ffill().shift(1)  # last month's final close
    side = np.sign(P["SPY"].shift(2) / start - 1)
    r, pos = (P["FXE"] / P["FXE"].shift(2) - 1) * 1e4, (side * end).fillna(0)
    return (pos * r)[pos != 0], window_control(r, pos, 2)


def placebo():
    """IEF's three-session return ending k sessions before month end, 2002 to June 2025. Not a test: no p-value."""
    c = load(["IEF"], start="2002-07-01")["IEF"].dropna()
    r = (c / c.shift(3) - 1) * 1e4
    left = r[::-1].groupby(r.index[::-1].to_period("M")).cumcount()[::-1]
    out = pd.DataFrame({k: (x.mean(), tstat(x)) for k in range(18) if len(x := r[left == k].dropna())}).T
    out.columns = ["gross_bps", "t"]
    return out


def main():
    ledger.require(IDS)
    res, start = {"T33": t33()}, data.PERIODS["disc"][0]
    for t, fn in {"T34": t34, "T35": lambda: month_end("BNDX"), "T36": t36, "T37": t37}.items():
        g, x = (z[z.index >= start].dropna() for z in fn())
        res[t] = panel.evaluate(g, x, COSTS[t])
    for t, r in res.items():
        print(f"{t}: {r[2]}")
    print("\nplacebo, sessions before month end:\n" + placebo().round(2).to_string())
    ledger.record(res)


if __name__ == "__main__":
    main()
