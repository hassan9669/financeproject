import warnings
warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd
import yfinance as yf

HOLD, SPACING, N_CTRL = 2, 10, 20      # fixed in advance: the validated QQQ cell was RSI(14) < 30, exit after 2 days
SPLIT = pd.Timestamp("2013-01-01")
NEW = ["IWM", "DIA", "EFA", "EEM", "TLT", "GLD"]     # instruments not used to find the pattern


def tstat(x):
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan


def load(tk):
    df = yf.download(tk, start="1993-01-01", auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close"]].dropna()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    now = pd.Timestamp.now(tz="America/New_York")
    if df.index[-1].date() == now.date() and now.hour < 16:      # drop today's unfinished bar
        df = df.iloc[:-1]
    return df


def rsi14(C):
    d = pd.Series(C).diff()
    g = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    l = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    r = (100 - 100 / (1 + g / l)).to_numpy().copy()
    r[:30] = np.nan
    return r


def events(tk):
    df = load(tk)
    O, L, C = (df[k].to_numpy() for k in ["Open", "Low", "Close"])
    n = len(C)
    dates, yrs = df.index, np.asarray(df.index.year)
    sig = rsi14(C) < 30                                          # long only: buy weakness
    vol = pd.Series(C).pct_change().rolling(20).std().to_numpy()
    R, MAE = np.full(n, np.nan), np.full(n, np.nan)
    R[:n - HOLD] = (C[HOLD:] / O[1:n - HOLD + 1] - 1) * 1e4     # buy the open of t+1, sell the close of t+HOLD
    for t in range(n - HOLD):
        MAE[t] = (L[t + 1:t + 1 + HOLD].min() / O[t + 1] - 1) * 1e4   # worst point while holding
    usable = ~np.isnan(R) & ~np.isnan(vol)
    keep, last = [], -10 ** 9
    for t in np.nonzero(sig & usable)[0]:
        if t - last > SPACING:                                   # skip overlapping signals
            keep.append(t)
            last = t
    rows = []
    for t in keep:
        pool = np.where((yrs == yrs[t]) & usable & ~sig)[0]
        near = pool[np.argsort(np.abs(np.log(vol[pool]) - np.log(vol[t])))[:N_CTRL]]
        rows.append(dict(date=dates[t], R=R[t], ctrl=R[near].mean(), mae=MAE[t]))
    return pd.DataFrame(rows), np.nanmean(R)


def line(d):
    ex = d["R"] - d["ctrl"]
    return (f"n={len(d):3d} | mean {d['R'].mean():7.1f}, median {d['R'].median():7.1f}, hit {np.mean(d['R'] > 0):4.0%} | "
            f"control {d['ctrl'].mean():6.1f}, excess {ex.mean():7.1f} (t={tstat(ex):5.2f})")


print("RSI(14) < 30 -> buy the next open, sell the close 2 days later (long only); all numbers in bps\n")
res = {}
for tk in ["QQQ", "SPY"] + NEW:
    d, base = events(tk)
    res[tk] = d
    print(f"{tk}: {d['date'].iloc[0].date()} to {d['date'].iloc[-1].date()}; average 2-day return on ALL days: {base:.1f}")
    print("   all years    " + line(d))
    print("   before 2013  " + line(d[d["date"] < SPLIT]))
    print("   2013 on      " + line(d[d["date"] >= SPLIT]))
    print(f"   worst point while holding: average {d['mae'].mean():.0f}, worst {d['mae'].min():.0f}\n")

new = pd.concat([res[t].assign(tk=t) for t in NEW], ignore_index=True)
new["ex"] = new["R"] - new["ctrl"]
clusters = new.groupby(new["date"].dt.to_period("M"))["ex"].mean()     # one number per calendar month: ETFs fall together
positive = sum((res[t]["R"] - res[t]["ctrl"]).mean() > 0 for t in NEW)
tc = tstat(clusters)
ok = positive >= 5 and tc > 2.0
print(f"CONFIRMATION on the 6 untouched ETFs: positive excess on {positive} of 6; pooled excess {new['ex'].mean():.1f} bps, "
      f"monthly-cluster t={tc:.2f} over {len(clusters)} months -> {'PASS' if ok else 'FAIL'}")

q = res["QQQ"].copy()
q["year"] = q["date"].dt.year
srt = q.sort_values("R", ascending=False)
pos_sum = q.loc[q["R"] > 0, "R"].sum()
print("\nQQQ deep-dive (the validated cell)")
print(f"   mean {q['R'].mean():.1f}, median {q['R'].median():.1f}, mean without the 3 largest events {srt['R'].iloc[3:].mean():.1f}")
print(f"   the 5 largest events supply {srt['R'].head(5).sum() / pos_sum:.0%} of all positive return")
for ys in [(2008,), (2020,), (2022,), (2008, 2020, 2022)]:
    sub = q[~q["year"].isin(ys)]
    print(f"   mean without {ys}: {sub['R'].mean():.1f} bps (n={len(sub)}), excess {(sub['R'] - sub['ctrl']).mean():.1f} (t={tstat(sub['R'] - sub['ctrl']):.2f})")
print("   largest events:")
print(srt.head(8)[["date", "R", "mae"]].round(1).to_string(index=False))
print("   smallest events:")
print(srt.tail(4)[["date", "R", "mae"]].round(1).to_string(index=False))