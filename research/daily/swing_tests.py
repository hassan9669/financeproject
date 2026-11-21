"""Swing strategies (holds of days to weeks) on ETFs, daily Yahoo data. ETFs have no survivorship problem.

Daily-study protocol (see README): discovery before 2013, validation 2013 on. Rules are the published ones, fixed
in advance. PASS needs discovery > 0 and validation > 0 with t > 3.0 (monthly-cluster t for event studies).

1. Connors RSI(2) pullback: close > 200-day SMA and RSI(2) < 10 -> buy the next open; sell the next open after a
   close above the 5-day SMA, or after 10 days. Compared with the same holding length on volatility-matched control
   days that are also above their 200-day SMA (same year, nearest 20-day vol). 2 bps round trip.
2. Short-lookback time-series momentum (Moskowitz, Ooi & Pedersen 2012; 1- and 3-month versions are primary, 12
   months is for reference): weekly, each ETF long or short by the sign of its past return (lagged one day),
   sized to 10% annual vol on 60-day realised vol, averaged across ETFs. 2 bps per unit of turnover.
3. Turn of the month (Lakonishok & Smidt; McConnell & Xu 2008): buy the close two days before month-end, sell the
   close of the 3rd trading day. Compared with all other 4-day windows on volatility-matched days. 2 bps.

    python -m research.daily.swing_tests
"""
import numpy as np
import pandas as pd

from research.common import T_CRIT, hac_tstat, load_daily_yahoo, nearest_by_vol, tstat, verdict

SPLIT = pd.Timestamp("2013-01-01")
COST = 2.0                       # bps round trip
N_CTRL = 20
RSI_ETFS = ["SPY", "QQQ", "IWM", "DIA", "EFA", "EEM", "XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLU", "XLB"]
TREND_ETFS = ["SPY", "EFA", "EEM", "TLT", "IEF", "GLD", "SLV", "USO", "DBC", "UUP", "FXE", "FXY", "VNQ"]
TOM_ETFS = ["SPY", "QQQ", "IWM", "DIA", "EFA", "EEM"]


def rsi(c: pd.Series, n: int) -> pd.Series:
    d = c.diff()
    g = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + g / loss)


def split_report(name, ev):
    """ev: DataFrame with date and ex (excess bps, net). Monthly-cluster t, pooled across instruments."""
    out = {}
    for label, g in [("discovery", ev[ev["date"] < SPLIT]), ("validation", ev[ev["date"] >= SPLIT])]:
        cl = g.groupby(g["date"].dt.to_period("M"))["ex"].mean()
        out[label] = (g["ex"].mean(), tstat(cl))
        print(f"  {label:10s} trades {len(g):5d}  raw {g['R'].mean():+7.1f} bps  control {g['ctrl'].mean():+7.1f}  "
              f"excess net {g['ex'].mean():+7.1f}  cluster t {tstat(cl):+5.2f}  hit {np.mean(g['R'] > 0):.0%}")
    ok = out["discovery"][0] > 0 and out["validation"][0] > 0 and out["validation"][1] > T_CRIT
    print(f"  {name} VERDICT: {verdict(ok)}")
    return ok


# ---------------- 1. RSI(2) ----------------
def rsi2_events(tk):
    df = load_daily_yahoo(tk)
    close = df["Close"]
    n = len(close)
    sma200, sma5 = close.rolling(200).mean(), close.rolling(5).mean()
    up = (close > sma200).to_numpy()
    sig = up & (rsi(close, 2) < 10).to_numpy()
    above5 = (close > sma5).to_numpy()
    vol = close.pct_change().rolling(20).std().to_numpy()
    o, yrs = df["Open"].to_numpy(), np.asarray(df.index.year)
    rows, t = [], 200
    while t < n - 2:
        if not sig[t]:
            t += 1
            continue
        x = t + 1                                         # first day held is t+1 (bought at its open)
        while x < n - 1 and x - t < 10 and not above5[x]:
            x += 1
        if x >= n - 1:
            break
        h = x - t                                         # sell at the open of x+1: an h-day open-to-open hold
        R = (o[x + 1] / o[t + 1] - 1) * 1e4
        pool = np.where((yrs == yrs[t]) & up & ~sig & ~np.isnan(vol))[0]
        pool = pool[(pool > 200) & (pool + 1 + h < n)]
        near = nearest_by_vol(pool, vol, t, N_CTRL)
        ctrl = np.mean((o[near + 1 + h] / o[near + 1] - 1) * 1e4)
        rows.append(dict(date=df.index[t], tk=tk, h=h, R=R, ctrl=ctrl, ex=R - ctrl - COST))
        t = x + 1
    return pd.DataFrame(rows)


def test_rsi2():
    print("\n1. CONNORS RSI(2) PULLBACK (long only, trend-filtered), bps per trade")
    ev = pd.concat([rsi2_events(tk) for tk in RSI_ETFS], ignore_index=True)
    per = ev.assign(v=ev["date"] >= SPLIT).groupby(["tk", "v"])["ex"].mean().unstack()
    print("  per-ETF excess (discovery / validation): " + "  ".join(f"{k} {a:+.0f}/{b:+.0f}" for k, (a, b) in per.iterrows()))
    print(f"  average hold {ev['h'].mean():.1f} days")
    return split_report("RSI(2)", ev)


# ---------------- 2. short-lookback TSMOM ----------------
def test_tsmom():
    print("\n2. TIME-SERIES MOMENTUM, 13 ETFs, weekly, vol-scaled to 10% per asset")
    C = pd.DataFrame({tk: load_daily_yahoo(tk, start="2000-01-01")["Close"] for tk in TREND_ETFS}).sort_index()
    r = C.pct_change(fill_method=None)
    vol = r.rolling(60, min_periods=40).std() * np.sqrt(252)
    fridays = C.index[C.index.to_series().dt.day_of_week == 4]
    results = {}
    for L in [21, 63, 252]:
        past = (C.shift(1) / C.shift(1 + L) - 1)          # lagged one day: computed before the Friday close
        w = (np.sign(past) * 0.10 / vol.shift(1)).clip(-2, 2)
        W = w.loc[fridays]
        nxt = (C.shift(-5) / C - 1).loc[fridays]           # Friday close to next Friday close (approximately)
        n_live = W.notna().sum(1)
        port = (W * nxt).sum(1) / n_live
        turn = W.fillna(0).diff().abs().sum(1) / n_live
        net = (port - turn * COST / 1e4)[n_live >= 5].dropna()
        res = {}
        for label, g in [("discovery", net[net.index < SPLIT]), ("validation", net[net.index >= SPLIT])]:
            res[label] = (g.mean(), hac_tstat(g.to_numpy(), 4))
            print(f"  L={L:3d}d {label:10s} weeks {len(g):4d}  ann {g.mean() * 52 * 100:+6.2f}%  "
                  f"Sharpe {g.mean() / g.std() * np.sqrt(52):+5.2f}  t {res[label][1]:+5.2f}")
        ok = res["discovery"][0] > 0 and res["validation"][0] > 0 and res["validation"][1] > T_CRIT
        by_year = net.groupby(net.index.year).sum() * 100
        print(f"  L={L:3d}d by year %: " + " ".join(f"{y % 100:02d}:{v:+.0f}" for y, v in by_year.items()))
        print(f"  L={L}d VERDICT: {verdict(ok)}{'' if L < 252 else ' (reference only)'}")
        results[L] = ok
    return results


# ---------------- 3. turn of the month ----------------
def tom_events(tk):
    df = load_daily_yahoo(tk)
    C = df["Close"].to_numpy()
    n = len(C)
    ym = df.index.to_period("M")
    pos_in_month = pd.Series(np.arange(n)).groupby(np.asarray(ym)).cumcount().to_numpy()
    last_of_month = np.r_[ym[1:] != ym[:-1], False]
    R4 = np.full(n, np.nan)
    R4[:n - 4] = (C[4:] / C[:n - 4] - 1) * 1e4                 # close t -> close t+4
    vol = pd.Series(C).pct_change().rolling(20).std().to_numpy()
    yrs = np.asarray(df.index.year)
    entries = np.where(last_of_month)[0] - 1                    # close of the day before the last trading day
    entries = entries[(entries > 20) & (entries < n - 4)]
    # sanity: the exit (t+4) must be the 3rd trading day of the new month
    entries = entries[pos_in_month[entries + 4] == 2]
    tom_days = np.zeros(n, bool)
    for e in entries:
        tom_days[max(e - 3, 0):e + 4] = True                    # keep controls from overlapping the window
    rows = []
    for t in entries:
        pool = np.where((yrs == yrs[t]) & ~tom_days & ~np.isnan(R4) & ~np.isnan(vol))[0]
        near = nearest_by_vol(pool, vol, t, N_CTRL)
        rows.append(dict(date=df.index[t], tk=tk, R=R4[t], ctrl=R4[near].mean(), ex=R4[t] - R4[near].mean() - COST))
    return pd.DataFrame(rows)


def test_tom():
    print("\n3. TURN OF THE MONTH (day -2 close to day +3 close), bps per month")
    ev = pd.concat([tom_events(tk) for tk in TOM_ETFS], ignore_index=True)
    return split_report("Turn of month", ev)


def main():
    res = {"RSI(2) pullback": test_rsi2()}
    res |= {f"TSMOM {k}d": v for k, v in test_tsmom().items()}
    res["Turn of month"] = test_tom()
    print("\nSUMMARY: " + "  ".join(f"{k} {verdict(v)}" for k, v in res.items()))


if __name__ == "__main__":
    main()
