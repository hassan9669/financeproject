import pandas as pd
import numpy as np
import pandas_market_calendars as mcal
import statsmodels.api as sm
from pathlib import Path

nyse = mcal.get_calendar("NYSE")
DEC = list(range(30, 361, 30))       # decision minutes: 10:00, 10:30, ..., 15:30
PAPER_END, OOS_START, WEAK_START = "2024-04-30", "2024-05-01", "2025-09-02"
POST_IS_PAPER = "2025-11-26"         # Iwanaga-Sakemoto working paper date
VAL_T = 2.24
COSTS = {"paper ($0.0045/share/side)": (0.0045, 0.0),
         "1 bp round trip": (0.0, 0.5),
         "3 bps round trip": (0.0, 1.5)}   # (fixed $ per share per side, bps per side)

def load_days(sym):
    df = pd.concat(
        [pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
        ignore_index=True,
    ).sort_values("t")
    sizes = df.groupby("date")["t"].transform("size")
    df = df[sizes == 390]
    o, c, v, vw = (df[k].to_numpy().reshape(-1, 390) for k in ["o", "c", "v", "vw"])
    dates = pd.to_datetime(df["date"].to_numpy()[::390])
    valid = nyse.valid_days(dates.min(), dates.max()).tz_localize(None)
    ok = np.r_[False, np.diff(valid.get_indexer(dates)) == 1]
    return o, c, v, vw, dates, ok

def run_strategy(sym, fixed, bps):
    o, c, v, vw, dates, ok = load_days(sym)
    n = len(dates)
    prev_close = np.roll(c[:, 389], 1)
    dret = c[:, 389] / prev_close - 1
    dret[0] = np.nan
    vol14 = pd.Series(dret).rolling(14).std().shift(1).to_numpy()
    lev = np.minimum(4.0, 0.02 / vol14)
    moves = np.abs(c[:, [e - 1 for e in DEC]] / o[:, [0]] - 1)          # |move from open| at each decision time
    sig = pd.DataFrame(moves).rolling(14).mean().shift(1).to_numpy()   # 14-day average, excluding today
    cum_pv, cum_v = np.cumsum(vw * v, axis=1), np.cumsum(v, axis=1)
    out = np.full(n, np.nan)
    entries = 0
    for d in range(n):
        if not ok[d] or np.isnan(sig[d]).any() or np.isnan(lev[d]):
            continue
        ub0, lb0 = max(o[d, 0], prev_close[d]), min(o[d, 0], prev_close[d])
        pos, entry, pnl, n_exec = 0, 0.0, 0.0, 0
        for k, e in enumerate(DEC):
            p = c[d, e - 1]                                   # last known price at the decision time
            ub, lb = ub0 * (1 + sig[d, k]), lb0 * (1 - sig[d, k])
            vwap = cum_pv[d, e - 1] / cum_v[d, e - 1]
            fill = o[d, e]                                    # executed at the open of the next minute bar
            new = pos
            if pos == 0:
                new = 1 if p > ub else (-1 if p < lb else 0)
            elif pos == 1:
                if p < lb: new = -1
                elif p < max(ub, vwap): new = 0
            else:
                if p > ub: new = 1
                elif p > min(lb, vwap): new = 0
            if new != pos:
                if pos != 0:
                    pnl += pos * (fill - entry); n_exec += 1
                if new != 0:
                    entry = fill; n_exec += 1; entries += 1
                pos = new
        if pos != 0:                                          # flat at the close
            pnl += pos * (c[d, 389] - entry); n_exec += 1
        out[d] = lev[d] * (pnl / o[d, 0] - n_exec * (fixed / o[d, 0] + bps / 1e4))
    r = pd.Series(out, index=dates).dropna()
    return r, entries / len(r)

def summarize(r, label):
    r = r.dropna()
    if len(r) < 60:
        print(f"   {label}: too few days")
        return None
    sd = r.std(ddof=1)
    sr, yrs = r.mean() / sd * np.sqrt(252), len(r) / 252
    t = r.mean() / (sd / np.sqrt(len(r)))
    print(f"   {label}: {len(r)} days, Sharpe {sr:.2f} (+/- {1.96 / np.sqrt(yrs):.2f}), "
          f"t={t:.2f}, total return {((1 + r).prod() - 1) * 100:.0f}%")
    return sr, t

def fit(d):
    m = sm.OLS(d["rfh"], sm.add_constant(d["ron"])).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
    return m.params["ron"], m.tvalues["ron"], m.rsquared * 100

for sym in ["SPY", "QQQ"]:
    print(f"\n{'=' * 18} {sym} {'=' * 18}")
    print("TEST 1: Zarattini-Aziz-Barbon Noise Area strategy (VWAP + band stop, volatility-targeted)")
    for cname, (fixed, bps) in COSTS.items():
        r, epd = run_strategy(sym, fixed, bps)
        print(f"\n  Costs: {cname}; entries per day {epd:.2f} (paper: 1.8)")
        ins = summarize(r[:PAPER_END], "2017 to Apr 2024 (paper's sample)")
        oos = summarize(r[OOS_START:], "May 2024 to Oct 2026 (out of sample)")
        summarize(r[WEAK_START:], "Sep 2025 to Oct 2026 (Delgado's weak window)")
        if cname.startswith("paper"):
            by = r.groupby(r.index.year).apply(lambda x: x.mean() / x.std(ddof=1) * np.sqrt(252))
            print("   Sharpe by year:", by.round(2).to_dict())
            if ins and oos:
                print(f"   REPLICATION CHECK (in-sample Sharpe >= 0.8): {'OK' if ins[0] >= 0.8 else 'LOW, check implementation'}")
                print(f"   TEST 1 PRE-REGISTERED (out-of-sample t > {VAL_T}): {'PASS' if oos[1] > VAL_T else 'FAIL'}")

    print("\nTEST 2: Iwanaga-Sakemoto overnight return vs. first half-hour return")
    o, c, v, vw, dates, ok = load_days(sym)
    prev_close = np.roll(c[:, 389], 1)
    dret = c[:, 389] / prev_close - 1
    dret[0] = np.nan
    d = pd.DataFrame({
        "date": dates, "ron": o[:, 0] / prev_close - 1, "rfh": c[:, 29] / o[:, 0] - 1,
        "rv": pd.Series(dret).rolling(20).std().shift(1).to_numpy(),
    })[ok].dropna()
    b, t, r2 = fit(d)
    print(f"  Full sample: n={len(d)}, slope={b:.3f}, HAC t={t:.2f}, R2={r2:.2f}%")
    print(f"  TEST 2 PRE-REGISTERED (slope < 0 and t < -{VAL_T}): {'PASS' if b < 0 and t < -VAL_T else 'FAIL'}")
    q1, q2 = d["rv"].quantile([1 / 3, 2 / 3])
    groups = {"calm (low volatility)": d[d["rv"] <= q1],
              "middle": d[(d["rv"] > q1) & (d["rv"] <= q2)],
              "stressed (high volatility)": d[d["rv"] > q2],
              f"after {POST_IS_PAPER}": d[d["date"] >= POST_IS_PAPER]}
    for name, g in groups.items():
        b, t, r2 = fit(g)
        fade = -np.sign(g["ron"]) * g["rfh"] * 1e4
        print(f"  {name}: n={len(g)}, slope={b:.3f}, t={t:.2f}; fade gross {fade.mean():.2f} bps, "
              f"net@1bp {fade.mean() - 1:.2f}, net@3bps {fade.mean() - 3:.2f}")