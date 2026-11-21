"""Strategy rotation test: does ranking 42 cross-sectional long-short strategies by trailing Sharpe pick winners?

    python -m research.test_strategy_rotation

Universe: top 150 instruments by 252-day dollar volume (close >= $5) at the end of the previous year, rebuilt from
stock_daily.parquet with the same rule as data_tools/build_universe.py (universe.csv is not on disk).
"""
import numpy as np
import pandas as pd

from research.common import tstat, verdict

COST = 0.0005            # per side, on turnover
TOP_N, PICK, DRAWS = 150, 5, 1000
LOOKBACKS, PRIMARY, T_PASS = (63, 21, 126), 63, 2.24
rng = np.random.default_rng(0)

# ---------- data and universe ----------
df = pd.read_parquet("stock_daily.parquet", columns=["t", "o", "h", "l", "c", "v", "instrument", "dv252"])
df["t"] = pd.to_datetime(df["t"])
uni = {}
for year in range(2017, 2027):
    cutoff = pd.Timestamp(f"{year - 1}-12-31")
    snap = df[(df["t"] <= cutoff) & (df["t"] > cutoff - pd.Timedelta(days=10))].sort_values("t")
    snap = snap.groupby("instrument").tail(1)
    snap = snap[(snap["c"] >= 5) & snap["dv252"].notna()].nlargest(TOP_N, "dv252")
    uni[year] = set(snap["instrument"])
insts = sorted(set().union(*uni.values()))
df = df[df["instrument"].isin(insts)]
wide = {k: df.pivot(index="t", columns="instrument", values=k).sort_index() for k in ["o", "h", "l", "c", "v"]}
O, H, L, C, V = (wide[k] for k in ["o", "h", "l", "c", "v"])
dates = C.index
member = pd.DataFrame(False, index=dates, columns=C.columns)
for year, s in uni.items():
    rows = dates.year == year
    member.loc[rows, sorted(s)] = True
member &= C.notna()

# ---------- signals (known at close t) ----------
ret = C / C.shift(1) - 1
logret = np.log(C / C.shift(1))


def rsi(n):
    d = C.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, min_periods=n).mean()
    return 100 - 100 / (1 + up / dn)


sig = {
    "mom5": C / C.shift(5) - 1,
    "mom21": C / C.shift(21) - 1,
    "mom63": C / C.shift(63) - 1,
    "mom126x21": C.shift(21) / C.shift(126) - 1,
    "mom252x21": C.shift(21) / C.shift(252) - 1,
    "rev1": -(C / C.shift(1) - 1),
    "rev2": -(C / C.shift(2) - 1),
    "rev5": -(C / C.shift(5) - 1),
    "vol21": logret.rolling(21, min_periods=21).std(),
    "vol63": logret.rolling(63, min_periods=63).std(),
    "volshock": V / V.shift(1).rolling(20, min_periods=20).mean(),
    "gap": O / C.shift(1) - 1,
    "intraday": C / O - 1,
    "near52wH": C / H.rolling(252, min_periods=252).max(),
    "maxret21": ret.rolling(21, min_periods=21).max(),
    "dollarvol": (C * V).rolling(21, min_periods=21).mean(),
    "hlrange21": ((H - L) / C).rolling(21, min_periods=21).mean(),
    "sma50dist": C / C.rolling(50, min_periods=50).mean() - 1,
    "sma200dist": C / C.rolling(200, min_periods=200).mean() - 1,
    "rsi14": rsi(14),
    "rsi2": rsi(2),
}
fwd = (C.shift(-1) / C - 1).fillna(0.0)          # close t -> close t+1; delisted next day earns 0


def strategy(s: pd.DataFrame) -> pd.Series:
    s = s.where(member)
    n = s.notna().sum(axis=1)
    k = np.maximum((n / 10).round(), 1)
    r = s.rank(axis=1, method="first")
    lo = r.le(k, axis=0)
    hi = r.gt(n - k, axis=0)
    w = hi.div(k, axis=0) - lo.div(k, axis=0)
    w[n < 20] = 0.0
    turn = (w - w.shift(1).fillna(0)).abs().sum(axis=1)
    pnl = (w * fwd).sum(axis=1) - COST * turn
    pnl[n < 20] = np.nan
    return pnl.shift(1)                              # dated by the day the return is earned


strat = pd.DataFrame({f"{name}{d}": strategy(s if d == "+" else -s) for name, s in sig.items() for d in "+-"})
strat = strat[strat.notna().all(axis=1)]
R = strat.to_numpy()
names = np.array(strat.columns)
sd = strat.index

# ---------- weekly rotation ----------
wk = pd.Series(sd.to_period("W-FRI"), index=sd)
fridays = np.array([np.where(sd == d)[0][0] for d in wk.groupby(wk).apply(lambda g: g.index.max())])
start = max(LOOKBACKS)
forms = fridays[(fridays >= start - 1) & (fridays < len(sd) - 1)]
hold_end = np.r_[forms[1:], min(len(sd) - 1, forms[-1] + 5)]


def stats(r: pd.Series):
    eq = (1 + r).cumprod()
    yrs = len(r) / 252
    return eq.iloc[-1] ** (1 / yrs) - 1, r.mean() / r.std() * np.sqrt(252), (eq / eq.cummax() - 1).min()


def run(lb: int):
    daily = {k: [] for k in ["top5", "all", "rand5", "bot5"]}
    ddates, weekly, wdates, picks, changes = [], [], [], [], []
    prev = None
    for f, e in zip(forms, hold_end, strict=True):
        win = R[f - lb + 1:f + 1]
        sh = win.mean(0) / win.std(0, ddof=1)
        order = np.argsort(-sh, kind="stable")
        top, bot = order[:PICK], order[-PICK:]
        hold = R[f + 1:e + 1]
        sel = np.zeros((DRAWS, R.shape[1]))
        idx = np.argsort(rng.random((DRAWS, R.shape[1])), axis=1)[:, :PICK]
        np.put_along_axis(sel, idx, 1 / PICK, axis=1)
        rand_daily = hold @ sel.T                                    # (days, draws)
        d_top, d_bot, d_all = hold[:, top].mean(1), hold[:, bot].mean(1), hold.mean(1)
        daily["top5"] += list(d_top)
        daily["bot5"] += list(d_bot)
        daily["all"] += list(d_all)
        daily["rand5"] += list(rand_daily.mean(1))
        ddates += list(sd[f + 1:e + 1])
        w_top = np.prod(1 + d_top) - 1
        w_rand = (np.prod(1 + rand_daily, axis=0) - 1).mean()
        weekly.append(w_top - w_rand)
        wdates.append(sd[e])
        picks.append(set(names[top]))
        changes.append(np.nan if prev is None else len(set(names[top]) - prev))
        prev = set(names[top])
    daily = pd.DataFrame(daily, index=pd.DatetimeIndex(ddates))
    weekly = pd.DataFrame({"diff": weekly, "chg": changes, "picks": picks}, index=pd.DatetimeIndex(wdates))
    return daily, weekly


mid = sd[forms[0] + 1] + (sd[-1] - sd[forms[0] + 1]) / 2
print(f"Strategies: {R.shape[1]}, strategy returns {sd[0].date()} to {sd[-1].date()}, "
      f"rotation from {sd[forms[0] + 1].date()}, split at {mid.date()}\n")
passes = []
for lb in LOOKBACKS:
    daily, weekly = run(lb)
    for half, dm, wm in [("H1", daily.index <= mid, weekly.index <= mid), ("H2", daily.index > mid, weekly.index > mid)]:
        d, w = daily[dm], weekly[wm]
        print(f"=== lookback {lb}d, {half}: {d.index[0].date()} to {d.index[-1].date()}, {len(w)} weeks ===")
        rows = {k: stats(d[k]) for k in ["top5", "all", "rand5", "bot5"]}
        tab = pd.DataFrame(rows, index=["ann_ret", "sharpe", "max_dd"]).T
        tab["ann_ret"] = (tab["ann_ret"] * 100).map("{:+.1f}%".format)
        tab["max_dd"] = (tab["max_dd"] * 100).map("{:.1f}%".format)
        tab["sharpe"] = tab["sharpe"].map("{:+.2f}".format)
        print(tab.to_string())
        m, t = w["diff"].mean(), tstat(w["diff"])
        chg = w["chg"].dropna()
        cnt = pd.Series([n for p in w["picks"] for n in p]).value_counts().head(5)
        print(f"top5 - rand5 weekly: mean {m * 1e4:+.1f} bps, t {t:+.2f}")
        print(f"top5 changes: {chg.mean():.2f} of 5 names per week, any change in {(chg > 0).mean() * 100:.0f}% of weeks")
        print("most selected: " + ", ".join(f"{n} {c / len(w) * 100:.0f}%" for n, c in cnt.items()) + "\n")
        if lb == PRIMARY:
            passes.append(m > 0 and t > T_PASS)
print(f"VERDICT (63d lookback, top5 - rand5 > 0 with t > {T_PASS} in both halves): {verdict(all(passes))}")
