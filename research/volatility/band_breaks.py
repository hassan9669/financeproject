"""When SPY/QQQ closes outside the website's 95% expected-move band, does the move continue or reverse?

Band for day t = 2.01 x HAR forecast vol (the app's calibrated 1-day 95% multiplier), forecast made at t-1.
Signed forward return = sign(day t move) x return over the next h days (positive = continuation).
Control: for each break, the 20 non-break days in the same year with the closest forecast vol, signed by their
own day's move. Discovery (2019-2021) picks the direction and horizon with the largest |excess t|; validation
(2022-2026) tests only that cell. Pass: excess in the discovered direction with t > T_CRIT, gross > 0.
"""

import numpy as np
import pandas as pd

from research.common import SYMBOLS, T_CRIT, VALIDATION, nearest_by_vol, tstat
from research.volatility.forecast_comparison import daily, forecasts

DISCOVERY = (2019, 2021)
BAND_MULT = 2.01
HORIZONS = (1, 2, 5)
N_CTRL = 20


def events(sym: str) -> pd.DataFrame:
    d = daily(sym)
    vol = np.sqrt(forecasts(d)["har_gk"]).to_numpy()
    r = d["ret"].to_numpy()
    yr = np.asarray(d.index.year)
    brk = np.abs(r) > BAND_MULT * vol
    fwd = {h: pd.Series(r).rolling(h).sum().shift(-h).to_numpy() for h in HORIZONS}   # return over t+1..t+h
    rows = []
    for t in np.where(brk & np.isfinite(vol))[0]:
        if t + max(HORIZONS) >= len(r):
            continue
        pool = np.where((yr == yr[t]) & ~brk & np.isfinite(vol) & (np.arange(len(r)) + max(HORIZONS) < len(r)))[0]
        ctrl = nearest_by_vol(pool, vol, t, N_CTRL)
        row = {"date": d.index[t], "year": yr[t], "dir": np.sign(r[t]), "z": r[t] / vol[t]}
        for h in HORIZONS:
            row[f"sig_{h}"] = np.sign(r[t]) * fwd[h][t] * 1e4
            row[f"ctl_{h}"] = np.mean(np.sign(r[ctrl]) * fwd[h][ctrl]) * 1e4
        rows.append(row)
    return pd.DataFrame(rows)


def run(sym: str) -> None:
    e = events(sym)
    inp = lambda y: (e["year"] >= y[0]) & (e["year"] <= y[1])
    disc, val = e[inp(DISCOVERY)], e[inp(VALIDATION)]
    print(f"\n{'=' * 18} {sym}: {len(disc)} band breaks in discovery, {len(val)} in validation "
          f"({(disc['dir'] < 0).mean():.0%} / {(val['dir'] < 0).mean():.0%} down days) {'=' * 18}")
    print("  horizon | discovery: signed  control  excess (t)  | validation: signed  control  excess (t)   [bps, + = continuation]")
    best = None
    for h in HORIZONS:
        out = []
        for g in (disc, val):
            ex = g[f"sig_{h}"] - g[f"ctl_{h}"]
            out.append((g[f"sig_{h}"].mean(), g[f"ctl_{h}"].mean(), ex.mean(), tstat(ex)))
        (s0, c0, x0, t0), (s1, c1, x1, t1) = out
        print(f"  {h} day(s) |            {s0:7.1f}  {c0:7.1f}  {x0:7.1f} ({t0:5.2f})  |"
              f"             {s1:7.1f}  {c1:7.1f}  {x1:7.1f} ({t1:5.2f})")
        if best is None or abs(t0) > abs(best[1]):
            best = (h, t0)
    h, t0 = best
    way = 1 if t0 > 0 else -1
    ex = way * (val[f"sig_{h}"] - val[f"ctl_{h}"])
    gross = way * val[f"sig_{h}"].mean()
    t1 = tstat(ex)
    ok = ex.mean() > 0 and t1 > T_CRIT and gross > 0
    print(f"  Discovered cell: {'CONTINUATION' if way > 0 else 'REVERSAL'} over {h} day(s) (discovery t={t0:.2f})")
    print(f"  VALIDATION: n={len(val)}, gross {gross:.1f} bps, excess vs control {ex.mean():.1f} bps (t={t1:.2f}) -> "
          f"{'PASS' if ok else 'FAIL'}")
    for name, g in [("down breaks", e[e["dir"] < 0]), ("up breaks", e[e["dir"] > 0])]:
        print(f"  {name} (all years, descriptive): n={len(g)}, next-day signed {g['sig_1'].mean():6.1f} bps, "
              f"5-day signed {g['sig_5'].mean():6.1f} bps")


def main() -> None:
    for sym in SYMBOLS:
        run(sym)


if __name__ == "__main__":
    main()
