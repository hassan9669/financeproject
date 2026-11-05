import numpy as np
import pandas as pd
from pathlib import Path

GAP_MULT = 1.0    # big FVG: gap >= 1x trailing 20-day average 5-minute bar range
PULL_MULT = 1.0   # pullback of at least 1x the gap from the local extreme
TOL_MULT = 0.25   # retest: within 0.25x the gap of the local extreme
HOLD = 6          # 6 five-minute bars = 30 minutes
VAL_T = 2.24

def bars5(sym):
    df = pd.concat([pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
                   ignore_index=True).sort_values("t")
    df = df[df.groupby("date")["t"].transform("size") == 390]
    o, h, l, c = (df[k].to_numpy().reshape(-1, 390) for k in ["o", "h", "l", "c"])
    n = len(o)
    o5, c5 = o[:, ::5], c[:, 4::5]
    h5, l5 = h.reshape(n, 78, 5).max(2), l.reshape(n, 78, 5).min(2)
    U = pd.Series((h5 - l5).mean(1)).rolling(20).mean().shift(1).to_numpy()   # excludes today
    dates = pd.to_datetime(df["date"].to_numpy()[::390])
    return o5, h5, l5, c5, U, dates

def scan(o5, h5, l5, c5, U, dates, big):
    out = []
    for d in range(len(dates)):
        u = U[d]
        if np.isnan(u):
            continue
        cands = []
        for k in range(1, 76):                       # k is the middle bar; the gap is confirmed at k+1
            for s in (1, -1):
                g = (l5[d, k + 1] - h5[d, k - 1]) if s > 0 else (l5[d, k - 1] - h5[d, k + 1])
                if g <= 0 or (g >= GAP_MULT * u) != big:
                    continue
                ext = h5[d, k - 1:k + 2].max() if s > 0 else l5[d, k - 1:k + 2].min()
                pulled = False
                for j in range(k + 2, 77):           # starts after confirmation: no look-ahead
                    if not pulled:
                        if s > 0:
                            if ext - l5[d, j] >= PULL_MULT * g:
                                pulled = True
                            else:
                                ext = max(ext, h5[d, j])
                        else:
                            if h5[d, j] - ext >= PULL_MULT * g:
                                pulled = True
                            else:
                                ext = min(ext, l5[d, j])
                    else:
                        hit = h5[d, j] >= ext - TOL_MULT * g if s > 0 else l5[d, j] <= ext + TOL_MULT * g
                        if hit:
                            e = j + 1
                            x = min(e + HOLD, 78)
                            px_out = c5[d, 77] if x == 78 else o5[d, x]
                            cands.append((e, x, s, -s * (px_out / o5[d, e] - 1) * 1e4, g / u))
                            break
        busy = -1
        for e, x, s, r, gx in sorted(cands):         # one position at a time, in time order
            if e > busy:
                out.append((dates[d], s, r, gx))
                busy = x
    return pd.DataFrame(out, columns=["date", "fvg_dir", "fade_bps", "gap_x"])

def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan

def report(t, label):
    r = t["fade_bps"]
    print(f"  {label}: n={len(t)}, gross {r.mean():.2f} bps, t={tstat(r):.2f}, hit {np.mean(r > 0):.0%}, "
          f"net@0.2bp {r.mean() - 0.2:.2f}, net@1bp {r.mean() - 1:.2f}, net@3bps {r.mean() - 3:.2f}")

for sym in ["SPY", "QQQ"]:
    B = bars5(sym)
    big, small = scan(*B, big=True), scan(*B, big=False)
    print(f"\n{'=' * 16} {sym} {'=' * 16}")
    report(big, "BIG FVG + retest (PRIMARY)")
    r = big["fade_bps"]
    print(f"  PRE-REGISTERED (gross > 0, t > {VAL_T}): {'PASS' if r.mean() > 0 and tstat(r) > VAL_T else 'FAIL'}")
    report(big[big["fvg_dir"] > 0], "  after bullish FVG (short the retest of the high)")
    report(big[big["fvg_dir"] < 0], "  after bearish FVG (buy the retest of the low)")
    report(small, "CONTROL: small FVG + retest")
    by = big.groupby(big["date"].dt.year)["fade_bps"].agg(["size", "mean"]).round(2)
    by.columns = ["n", "fade_bps"]
    print("  Big FVG by year:\n" + by.to_string())