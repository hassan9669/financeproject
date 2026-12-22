"""Bonds, volatility, country, oil, gas, gold and Bitcoin: T9, T14, T18, T19, T20, T25, T26, T27. Yahoo daily prices.

python -m research.program.etfs            # the batch
python -m research.program.etfs earlier    # T32
"""

import sys

import numpy as np
import pandas as pd
from scipy import stats

from research.common import nearest_by_vol, tstat
from research.program import data, ledger, panel
from research.program.t4_macro_days import FOMC

ASIA = ["EWA", "EWH", "EWJ", "EWM", "EWS", "EWT", "EWY"]
COSTS = {"T9": 2.0, "T14": 1.0, "T18a": 1.0, "T18b": 1.0, "T19": 3.0, "T20": 6.0, "T25": 1.0, "T27": 1.0}
IDS = [*COSTS, "T26"]


def load(tickers, field="Close", start="2015-01-01"):
    return pd.DataFrame({t: data.load_daily_yahoo(t, start=start)[field] for t in tickers})


def matched(r: pd.Series, pos: pd.Series, n=10) -> pd.Series:
    """Position return minus the same position on the n nearest-volatility days of the year without a signal."""
    vol = r.rolling(20, min_periods=15).std().shift(1)
    ok = (r.notna() & vol.notna()).to_numpy()
    quiet, year, v, out = ok & (pos == 0).to_numpy(), np.asarray(r.index.year), vol.to_numpy(), {}
    for d in np.where(ok & (pos != 0).to_numpy())[0]:
        pool = np.where(quiet & (year == year[d]))[0]
        if len(pool) >= n:
            out[r.index[d]] = pos.iloc[d] * (r.iloc[d] - r.iloc[nearest_by_vol(pool, v, d, n)].mean())
    return pd.Series(out, dtype=float)


def rebalance_signal(stock: pd.Series, bond: pd.Series, bands=(0.0, 0.005, 0.01, 0.015, 0.02, 0.025)) -> pd.Series:
    """Mean stock overweight at each close of 60/40 funds that go back to 60 once they drift past their band."""
    rs, rb, dev = stock.pct_change().fillna(0).to_numpy(), bond.pct_change().fillna(0).to_numpy(), []
    for band in bands:
        w, path = 0.6, []
        for a, b in zip(rs, rb, strict=True):
            w = w * (1 + a) / (1 + w * a + (1 - w) * b)
            path.append(w - 0.6)
            if abs(w - 0.6) > band:
                w = 0.6  # traded the next day, so the overweight above is what is known tonight
        dev.append(path)
    return pd.Series(np.mean(dev, axis=0), stock.index)


def t9():
    P = load(["SPY", "IEF"]).dropna()
    s = rebalance_signal(P["SPY"], P["IEF"])
    hi, lo = s.rolling(252).quantile(0.8).shift(1), s.rolling(252).quantile(0.2).shift(1)
    pos = (-(s > hi).astype(int) + (s < lo).astype(int)).shift(1).fillna(0)
    r = (P["SPY"].pct_change() - P["IEF"].pct_change()) * 1e4
    return (pos * r)[pos != 0], matched(r, pos)


def t14():
    """Close of D-2 to close of D-1, for FOMC day D."""
    c = load(["TLT"])["TLT"].dropna()
    r, d = c.pct_change() * 1e4, c.index.searchsorted(FOMC) - 1
    pos = pd.Series(0, c.index)
    pos.iloc[d[d > 0]] = 1
    return r[pos != 0], matched(r, pos)


def month_end(ticker, start="2015-01-01"):
    """Close 4 sessions from the end to the last close of the month: one three-session return a month."""
    c = load([ticker], start=start)[ticker].dropna()
    r3 = (c / c.shift(3) - 1) * 1e4
    left = pd.Series(1, c.index).groupby(c.index.to_period("M")).cumsum()
    size = left.groupby(c.index.to_period("M")).transform("max")
    pos = (left == size).astype(int)
    pos.iloc[-1] = 1  # 30 June 2025 is a month end
    near = pos.rolling(5, center=True, min_periods=1).max().astype(bool) & (pos == 0)  # overlaps the event window
    return r3[pos != 0], matched(r3.mask(near), pos)


def t19():
    """Short VIXY hedged with SPY after a close with VIX below VIX3M, both read one session late."""
    v = load(["^VIX", "^VIX3M", "VIXY", "SPY"]).dropna()
    r, m = v["VIXY"].pct_change(), v["SPY"].pct_change()
    beta = (r.rolling(60).cov(m) / m.rolling(60).var()).shift(2)
    on = (v["^VIX"] < v["^VIX3M"]).shift(2, fill_value=False)
    g = (-(r - beta * m) * 1e4)[on].dropna()
    return g, g  # the SPY hedge is the control


def t20():
    """Buy the 3 Asian country funds that fell most against the group in US hours, short the 3 that rose most, overnight."""
    O, C = load(ASIA, "Open"), load(ASIA)
    day, night = C / O - 1, O.shift(-1) / C - 1
    ok = (day.notna() & night.notna()).all(axis=1)
    rk = day[ok].rank(axis=1, method="first")
    g = ((night[ok] * (rk <= 3)).sum(axis=1) - (night[ok] * (rk >= 5)).sum(axis=1)) / 3 * 1e4
    prior = C.pct_change().shift(1).loc[g.index].rank(axis=1, method="first")  # same trade sorted on the day before
    ctl = ((night[ok] * (prior <= 3)).sum(axis=1) - (night[ok] * (prior >= 5)).sum(axis=1)) / 3 * 1e4
    return g, g - ctl


def t25():
    """Short SPY from Monday's open to its close after Bitcoin's weekend return lands in its lowest fifth."""
    b = data.load_daily_yahoo("BTC-USD", start="2014-10-01")["Close"].asfreq("D").ffill()
    sun = b[b.index.day_of_week == 6]
    wk = sun / b.reindex(sun.index - pd.Timedelta(days=2)).to_numpy() - 1
    low = wk < wk.rolling(104, min_periods=52).quantile(0.2).shift(1)
    s = data.load_daily_yahoo("SPY", start="2015-01-01")
    r = (s["Close"] / s["Open"] - 1) * 1e4
    pos = pd.Series(np.where(r.index.isin(low[low].index + pd.Timedelta(days=1)), -1, 0), r.index)
    only = r[r.index.day_of_week == 0]
    return -r[pos != 0], matched(only, pos.loc[only.index])


def t26():
    """Oil and gas: hold the 12-month fund against the front-month fund, in the direction the pair moved over 21 days."""
    P, legs = load(["USL", "USO", "UNL", "UNG"]).dropna(), []
    for far, near in (("USL", "USO"), ("UNL", "UNG")):
        r = (P[far].pct_change() - P[near].pct_change()) * 1e4
        pos = np.sign(r.rolling(21).sum()).shift(2).fillna(0)
        legs.append((pos * r, pos * r - r, pos.diff().abs() / 2 * 20 + 1.5))
    g, x, cost = (sum(z) / 2 for z in zip(*legs, strict=True))
    return g, x, cost


def t27():
    p = data.load_daily_yahoo("GLD", start="2016-12-01")
    night, day = (p["Open"] / p["Close"].shift(1) - 1) * 1e4, (p["Close"] / p["Open"] - 1) * 1e4
    return night, night - day


def main():
    ledger.require(IDS)
    res, start = {}, data.PERIODS["disc"][0]
    runs = {"T9": t9, "T14": t14, "T18a": lambda: month_end("TLT"), "T18b": lambda: month_end("IEF"), "T19": t19,
            "T20": t20, "T25": t25, "T27": t27, "T26": t26}  # fmt: skip
    for t, fn in runs.items():
        g, x, *c = fn()
        g, x = g[g.index >= start].dropna(), x[x.index >= start].dropna()
        cost = float(c[0].reindex(g.index).mean()) if c else COSTS[t]
        res[t] = panel.evaluate(g, x, cost)
        print(f"{t}: {res[t][2]}; worst {g.min():.0f} bps")
    ledger.record(res)


def earlier():
    """T32: the T18b trade before 2017."""
    ledger.require(["T32"])
    g, x = (z[z.index < "2017"].dropna() for z in month_end("IEF", start="2002-07-01"))
    net = g - 1.0
    old, new = net[net.index < "2015"], net[net.index >= "2015"]
    text = (f"n={len(g)} months, gross {g.mean():.2f} bps, net {net.mean():.2f} t={tstat(net):.2f}; excess over control "
            f"{x.mean():.2f} t={tstat(x):.2f}; to 2014 net {old.mean():.2f} t={tstat(old):.2f}, "
            f"2015-2016 net {new.mean():.2f} t={tstat(new):.2f}")  # fmt: skip
    print("T32:", text)
    p = float(stats.t.sf(tstat(net), len(net) - 1))
    ledger.record({"T32": (p, tstat(net) > 3 and tstat(x) > 2, text)})


if __name__ == "__main__":
    earlier() if sys.argv[1:] == ["earlier"] else main()
