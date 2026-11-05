"""Open flush reversal (Riley Coleman style), adapted from sweep_fvg.py. Pre-registered; no tuning after results.

- Flush: |open -> 10:00| move > THRESH x the average |first-30-minute move| of the previous 20 days (1.0x primary,
  1.5x reported). The 10:00 price must sit within 0.1% of the prior-day high/low or the nearest whole dollar.
  Overnight (pre-market) levels are skipped: the dataset holds regular-session bars only.
- Fade the flush: a down flush at a level is a long, an up flush a short.
- Confirmation on 5-minute bars after 10:00 (long; shorts mirrored): a confirmed 5-bar swing low (2 bars each side)
  above the flush low, then a bar closing above the prior swing high (the last confirmed swing high between the
  flush low and the higher low; if none, the highest high in that span). Entry at the next bar's open.
  A trade below the higher low before the break cancels the day.
- Stop beyond the higher low; targets 2R and 3R tested separately; time stop 120 minutes; one trade per day.
- Controls: 20 same-year days nearest in prior-hour volatility, same entry minute, direction and stop distance.
- Pass (per target, 1.0x flush): excess > 0 and t > 2.24 in BOTH 2017-2021 and 2022-2026, for BOTH SPY and QQQ.
  One trade per day, so t-stats are already clustered by date.
"""

import numpy as np
import pandas as pd

from research.common import SYMBOLS, load_minutes, nearest_by_vol, pre_hour_vol, tstat

THRESHOLDS = (1.0, 1.5)
LEVEL_TOL = 0.001
PIV = 2                          # 5-bar swing: 2 bars on each side, known 2 bars after the pivot
FIRST_BAR = 6                    # 5-minute bar starting 10:00
KS = (2.0, 3.0)
HOLD_MIN = 120
N_CTRL = 20
COSTS = (0.2, 1.0, 3.0)
PERIODS = {"2017-21": (2017, 2021), "2022-26": (2022, 2026)}
VAL_T = 2.24


def load(sym):
    m = load_minutes(sym)
    b = m.bars(5)
    first30 = m.c[:, 29] / m.o[:, 0] - 1
    avg_abs = pd.Series(np.abs(first30)).rolling(20).mean().shift(1).to_numpy()
    return dict(o1=m.o, h1=m.h, l1=m.l, c1=m.c, h5=b.H, l5=b.L, c5=b.C, dates=m.dates, yrs=m.years,
                ok=m.consecutive, first30=first30, avg_abs=avg_abs, pv_cache={})


def pre_vol(D, m0):
    if m0 not in D["pv_cache"]:
        D["pv_cache"][m0] = pre_hour_vol(D["c1"], m0)
    return D["pv_cache"][m0]


def levels_hit(D, d):
    px = D["c1"][d, 29]
    near = lambda lv: abs(px - lv) / px <= LEVEL_TOL
    hits = []
    if D["ok"][d]:
        if near(D["h1"][d - 1].max()):
            hits.append("prior high")
        if near(D["l1"][d - 1].min()):
            hits.append("prior low")
    if near(round(px)):
        hits.append("round $")
    return hits


def confirm(D, d, dir_):
    """Long-space confirmation (shorts are mirrored by negating prices). Returns (entry minute, stop) or None."""
    H, L, C = (D["h5"][d], D["l5"][d], D["c5"][d]) if dir_ > 0 else (-D["l5"][d], -D["h5"][d], -D["c5"][d])
    ext_bar = int(np.argmin(L[:FIRST_BAR]))
    ext = L[ext_bar]
    hl = None                                                    # (pivot bar, level, prior swing high)
    for j in range(FIRST_BAR, 77):
        if hl is None:
            if L[j] < ext:                                       # new low before any higher low: the flush extends
                ext, ext_bar = L[j], j
            p = j - PIV                                          # pivot becomes known at bar j
            if p > ext_bar and L[p] < L[p - PIV:p].min() and L[p] <= L[p + 1:j + 1].min() and L[p] > ext:
                highs = [q for q in range(ext_bar + PIV, p - PIV + 1)
                         if H[q] >= H[q - PIV:q].max() and H[q] >= H[q + 1:q + 1 + PIV].max()]
                sh = H[highs[-1]] if highs else H[ext_bar:p + 1].max()
                hl = (p, L[p], sh)
            continue
        if L[j] < hl[1]:
            return None                                          # higher low broken before the breakout: no trade
        if C[j] > hl[2]:
            m = 5 * (j + 1)                                      # next bar's open
            return (m, dir_ * hl[1]) if m < 390 else None
    return None


def outcome(D, d, m, dir_, entry, stop, k):
    o1, h1, l1, c1 = D["o1"], D["h1"], D["l1"], D["c1"]
    R = abs(stop - entry)
    tgt = entry + dir_ * k * R
    x = min(m + HOLD_MIN, 389)
    sl = slice(m, x + 1)
    if dir_ < 0:
        sh, th = h1[d, sl] >= stop, l1[d, sl] <= tgt
    else:
        sh, th = l1[d, sl] <= stop, h1[d, sl] >= tgt
    ks = int(sh.argmax()) if sh.any() else None
    kt = int(th.argmax()) if th.any() else None
    if ks is not None and (kt is None or ks <= kt):              # stop first (or same minute)
        px = max(o1[d, m + ks], stop) if dir_ < 0 else min(o1[d, m + ks], stop)
        return dir_ * (px / entry - 1) * 1e4, 0.0
    if kt is not None:
        return k * R / entry * 1e4, 1.0
    return dir_ * (c1[d, x] / entry - 1) * 1e4, 0.0


def analyze(D, thresh):
    yrs, n = D["yrs"], len(D["dates"])
    funnel = dict(flushes=0, at_level=0, trades=0)
    lvl_count = {"prior high": 0, "prior low": 0, "round $": 0}
    rows = []
    for d in range(n):
        a = D["avg_abs"][d]
        mv = D["first30"][d]
        if not np.isfinite(a) or abs(mv) <= thresh * a:
            continue
        funnel["flushes"] += 1
        hits = levels_hit(D, d)
        if not hits:
            continue
        funnel["at_level"] += 1
        for h in hits:
            lvl_count[h] += 1
        dir_ = 1 if mv < 0 else -1
        sig = confirm(D, d, dir_)
        if sig is None:
            continue
        m, stop = sig
        entry = D["o1"][d, m]
        if dir_ * (entry - stop) <= 0:
            continue                                             # opened beyond the stop
        funnel["trades"] += 1
        frac = abs(stop - entry) / entry
        pool = np.where((yrs == yrs[d]) & (np.arange(n) != d))[0]
        ctrl = nearest_by_vol(pool, pre_vol(D, m), d, N_CTRL)
        row = dict(year=yrs[d], dir=dir_)
        for k in KS:
            row[f"pnl{k:g}"], row[f"win{k:g}"] = outcome(D, d, m, dir_, entry, stop, k)
            cp = [outcome(D, c, m, dir_, D["o1"][c, m], D["o1"][c, m] * (1 - dir_ * frac), k)[0] for c in ctrl]
            row[f"ctl{k:g}"] = float(np.mean(cp))
        rows.append(row)
    return pd.DataFrame(rows), funnel, lvl_count


def summarize(df, k, mask):
    g = df[mask]
    if len(g) < 3:
        return dict(n=len(g))
    pnl, ex = g[f"pnl{k:g}"], g[f"pnl{k:g}"] - g[f"ctl{k:g}"]
    return dict(n=len(g), gross=pnl.mean(), excess=ex.mean(), t=tstat(ex), hit=g[f"win{k:g}"].mean(),
                **{f"net{c:g}": pnl.mean() - c for c in COSTS})


def main():
    print("Overnight (pre-market) levels: SKIPPED, the dataset contains regular-session bars only.")
    results, table = {}, []
    for sym in SYMBOLS:
        D = load(sym)
        for thresh in THRESHOLDS:
            df, funnel, lvl = analyze(D, thresh)
            print(f"{sym} {thresh:g}x funnel: flushes {funnel['flushes']} -> at a level {funnel['at_level']} "
                  f"(prior high {lvl['prior high']}, prior low {lvl['prior low']}, round $ {lvl['round $']}) "
                  f"-> confirmed trades {funnel['trades']}")
            for k in KS:
                for pname, (y0, y1) in PERIODS.items():
                    per = (df["year"] >= y0) & (df["year"] <= y1) if len(df) else pd.Series(dtype=bool)
                    for side, sm in [("all", True), ("long", df.get("dir", 0) > 0), ("short", df.get("dir", 0) < 0)]:
                        s = summarize(df, k, per & sm) if len(df) else dict(n=0)
                        table.append(dict(sym=sym, flush=f"{thresh:g}x", target=f"{k:g}R", period=pname, side=side, **s))
                        if side == "all" and thresh == 1.0:
                            results[(sym, k, pname)] = s
    t = pd.DataFrame(table)
    cols = ["sym", "flush", "target", "period", "side", "n", "gross", "net0.2", "net1", "net3", "excess", "t", "hit"]
    print("\n" + t[cols].to_string(index=False, float_format=lambda x: f"{x:.2f}"))
    print()
    any_pass = False
    for k in KS:
        ok = all(results[(s, k, p)].get("n", 0) >= 3 and results[(s, k, p)]["excess"] > 0
                 and results[(s, k, p)]["t"] > VAL_T for s in SYMBOLS for p in PERIODS)
        any_pass |= ok
        print(f"{k:g}R target, 1.0x flush (excess > 0, t > {VAL_T} in both periods, SPY and QQQ): {'PASS' if ok else 'FAIL'}")
    print(f"OVERALL: {'PASS' if any_pass else 'FAIL'}")


if __name__ == "__main__":
    main()
