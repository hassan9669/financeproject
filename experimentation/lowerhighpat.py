import numpy as np
import pandas as pd
from pathlib import Path

GAP_MULT = 1.0               # big FVG: gap >= 1 unit
PULL = 3.0                   # pullback >= 3 units
LH_MIN, LH_MAX = 0.25, 2.0   # lower high sits 0.25 to 2 units below the reference high
MIN_BARS, MAX_BARS = 3, 24   # 15 minutes to 2 hours, in 5-minute bars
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
    return o5, h5, l5, c5, U, pd.to_datetime(df["date"].to_numpy()[::390])

def bar_time(i):
    m = 30 + 5 * i
    return f"{9 + m // 60}:{m % 60:02d}"

def scan(B, double):
    o5, h5, l5, c5, U, dates = B
    out = []
    for d in range(len(dates)):
        u = U[d]
        if np.isnan(u):
            continue
        cands = []
        for k in range(1, 76):
            for s in (1, -1):
                g = (l5[d, k + 1] - h5[d, k - 1]) if s > 0 else (l5[d, k - 1] - h5[d, k + 1])
                if g < GAP_MULT * u:
                    continue
                hi, lo, cl = (h5[d], l5[d], c5[d]) if s > 0 else (-l5[d], -h5[d], -c5[d])  # mirror bearish
                hb = k - 1 + int(np.argmax(hi[k - 1:k + 2]))
                H = hi[hb]
                phase, LH, lhb, LH1 = 0, None, None, None
                for j in range(k + 2, 77):               # starts after the gap is confirmed: no look-ahead
                    if j - hb > MAX_BARS:
                        break                            # too slow
                    if phase == 0:                       # building the high, waiting for the pullback
                        if H - lo[j] >= PULL * u:
                            phase = 1
                        elif hi[j] > H:
                            H, hb = hi[j], j
                        continue
                    if hi[j] > H:
                        break                            # new high: pattern failed
                    if phase == 2:                       # double test: waiting for the second dip
                        if LH1 - lo[j] >= PULL * u:
                            phase, LH = 3, None
                        continue
                    if LH is None or hi[j] > LH:         # rally still rising: update the lower high
                        if phase == 3 and hi[j] >= LH1 - LH_MIN * u:
                            break                        # second test is not lower than the first
                        LH, lhb = hi[j], j
                        continue
                    ref = H if phase == 1 else LH1
                    if cl[j] < lo[lhb] and H - LH_MAX * u <= LH <= ref - LH_MIN * u:
                        if phase == 1 and double:
                            LH1, phase = LH, 2
                            continue
                        if j - hb >= MIN_BARS:
                            cands.append((j + 1, s, H, LH, hb, lhb, j))
                        break
        busy = -1
        for e, s, H, LH, hb, lhb, j in sorted(cands):    # one position at a time
            if e <= busy or e > 77:
                continue
            hi = h5[d] if s > 0 else -l5[d]
            op = o5[d] * s
            hold = int(np.clip(j - hb, MIN_BARS, MAX_BARS))
            x = min(e + hold, 78)
            exit_m, stopped = None, False
            for b in range(e, x):
                if hi[b] >= H:                           # stop above the high
                    exit_m, stopped = max(op[b], H), True
                    break
            if exit_m is None:
                exit_m = s * c5[d, 77] if x == 78 else op[x]
            ret = (op[e] - exit_m) / abs(op[e]) * 1e4    # short in mirrored space = fade in real space
            out.append((dates[d], s, ret, (j - hb) * 5, stopped,
                        bar_time(hb), s * H, bar_time(lhb), s * LH, bar_time(e), o5[d, e]))
            busy = x
    return pd.DataFrame(out, columns=["date", "dir", "fade_bps", "form_min", "stopped",
                                      "high_time", "high", "lh_time", "lower_high", "entry_time", "entry_px"])

def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan

def report(t, label):
    if len(t) < 3:
        print(f"  {label}: n={len(t)}, too few")
        return
    r = t["fade_bps"]
    print(f"  {label}: n={len(t)}, gross {r.mean():.2f} bps, t={tstat(r):.2f}, hit {np.mean(r > 0):.0%}, "
          f"stopped {t['stopped'].mean():.0%}, net@0.2bp {r.mean() - 0.2:.2f}, net@1bp {r.mean() - 1:.2f}, "
          f"net@3bps {r.mean() - 3:.2f}")

for sym in ["SPY", "QQQ"]:
    B = bars5(sym)
    print(f"\n{'=' * 16} {sym} {'=' * 16}")
    print(f"  1 unit = ${np.nanmedian(B[4][-252:]):.2f} over the last year")
    for name, dbl in [("SINGLE lower high", False), ("DOUBLE lower high", True)]:
        t = scan(B, dbl)
        report(t, f"{name} (PRIMARY)")
        if len(t) > 2:
            r = t["fade_bps"]
            print(f"  PRE-REGISTERED (gross > 0, t > {VAL_T}): "
                  f"{'PASS' if r.mean() > 0 and tstat(r) > VAL_T else 'FAIL'}")
            report(t[t["dir"] > 0], "    after bullish gap (short)")
            report(t[t["dir"] < 0], "    after bearish gap (long)")
            for a, b in [(15, 45), (50, 90), (95, 120)]:
                report(t[(t["form_min"] >= a) & (t["form_min"] <= b)], f"    formed in {a}-{b} min")
            print("  Examples to check on a chart:")
            print(t.sample(min(5, len(t)), random_state=1)[["date", "dir", "high_time", "high", "lh_time",
                  "lower_high", "entry_time", "entry_px", "fade_bps"]].round(2).to_string(index=False))