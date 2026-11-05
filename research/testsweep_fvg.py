import numpy as np
import pandas as pd
from pathlib import Path

ATR_N, BODY_ATR, GAP_ATR = 14, 0.8, 0.15
PIV = 3                       # a swing point needs 3 bars on each side, so it is known 3 bars late
SETUP_BARS = 10               # the gap and the structure break must come within 10 bars of the sweep
WINDOW_BARS = 20              # the retrace into the gap must happen within 20 bars of the break
HOLD_MIN = 120
ENTRIES = ("bottom", "mid", "top")    # where the limit order sits inside the gap
KS = (1.0, 2.0, 3.0)                  # target = k x R, R = distance from entry to the stop
N_CTRL = 20
MIN_HALF = 25
SPLIT = np.datetime64("2022-01-01")
VAL_T = 2.24


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan


def tlab(minute):
    t = 570 + int(minute)
    return f"{t // 60}:{t % 60:02d}"


def load(sym):
    df = pd.concat([pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
                   ignore_index=True).sort_values("t")
    df = df[df.groupby("date")["t"].transform("size") == 390]
    o1, h1, l1, c1 = (df[k].to_numpy().reshape(-1, 390) for k in ["o", "h", "l", "c"])
    n = len(o1)
    o5, c5 = o1[:, ::5], c1[:, 4::5]
    h5, l5 = h1.reshape(n, 78, 5).max(2), l1.reshape(n, 78, 5).min(2)
    tr = np.empty_like(h5)
    tr[:, 0] = h5[:, 0] - l5[:, 0]
    tr[:, 1:] = np.maximum.reduce([h5[:, 1:] - l5[:, 1:], np.abs(h5[:, 1:] - c5[:, :-1]),
                                   np.abs(l5[:, 1:] - c5[:, :-1])])
    atr = np.full_like(h5, np.nan)
    atr[:, ATR_N - 1] = tr[:, :ATR_N].mean(1)
    for b in range(ATR_N, 78):                                   # Wilder smoothing, within each day
        atr[:, b] = (atr[:, b - 1] * (ATR_N - 1) + tr[:, b]) / ATR_N
    return dict(o1=o1, h1=h1, l1=l1, c1=c1, o5=o5, h5=h5, l5=l5, c5=c5, atr=atr, pv_cache={},
                dates=pd.to_datetime(df["date"].to_numpy()[::390]))


def pre_vol(D, m0):
    """Volatility of the hour before minute m0, for every day (bps per minute)."""
    if m0 not in D["pv_cache"]:
        c1 = D["c1"]
        lo = max(1, m0 - 60)
        r = np.log(c1[:, lo:m0] / c1[:, lo - 1:m0 - 1])
        D["pv_cache"][m0] = np.sqrt((r ** 2).mean(1)) * 1e4
    return D["pv_cache"][m0]


def swings(H, L):
    """Confirmed swing points as (bar when it becomes known, level)."""
    ph, pl = [], []
    for p in range(PIV, 78 - PIV):
        if H[p] > H[p - PIV:p].max() and H[p] > H[p + 1:p + 1 + PIV].max():
            ph.append((p + PIV, H[p]))
        if L[p] < L[p - PIV:p].min() and L[p] < L[p + 1:p + 1 + PIV].min():
            pl.append((p + PIV, L[p]))
    return ph, pl


def last(lst, i, n):
    v = [lv for cb, lv in lst if cb <= i]
    return v[-n:] if len(v) >= n else None


def find_setup(D, d, sg, stats):
    """The short setup in 'short space'. sg=+1 is the real short setup; sg=-1 is its exact mirror (a long)."""
    h5, l5, o5, c5, atr = D["h5"][d], D["l5"][d], D["o5"][d], D["c5"][d], D["atr"][d]
    H, L = (h5, l5) if sg > 0 else (-l5, -h5)
    O, C = sg * o5, sg * c5
    ph, pl = swings(H, L)
    i = ATR_N - 1
    while i < 77:
        hs, lsw = last(ph, i, 1), last(pl, i, 2)
        if (C[i] > O[i] and C[i] - O[i] >= BODY_ATR * atr[i] and hs is not None and C[i] > hs[-1]
                and lsw is not None and lsw[1] > lsw[0]):               # uptrend (higher lows) and a bullish sweep
            stats["sweeps"] += 1
            s, L1, gap = i, lsw[1], None
            for j in range(s + 1, min(s + SETUP_BARS, 77) + 1):
                a = atr[j]
                if H[j] < L[j - 2] and L[j - 2] - H[j] >= GAP_ATR * a:      # bearish fair value gap (most recent kept)
                    gap = (j, H[j], L[j - 2])
                bear = C[j] < O[j] and O[j] - C[j] >= BODY_ATR * a
                if bear and C[j] < L1 and gap is not None:                  # structure break: the signal
                    return dict(sg=sg, s=s, j=j, gap_bot=gap[1], gap_top=gap[2], stop_s=H[s], L1=L1)
                ln = last(pl, j, 1)
                if bear and ln is not None and C[j] < ln[-1]:
                    break                                                   # an opposite sweep cancels the setup
        i += 1
    return None


def find_fill(D, d, sg, sig, level_s):
    Hs = D["h1"][d] if sg > 0 else -D["l1"][d]
    Os = sg * D["o1"][d]
    m0 = 5 * (sig["j"] + 1)                                      # the window starts after the break bar closes
    m1 = min(5 * (sig["j"] + 1 + WINDOW_BARS), 390)
    if m0 >= m1:
        return None
    idx = np.nonzero(Hs[m0:m1] > level_s)[0]                     # price must trade through the level
    if len(idx) == 0:
        return None
    m = m0 + int(idx[0])
    return m, sg * max(level_s, Os[m])                           # a gap through the level fills at the open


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
    th[0] = False                                                # fill minute: the low may have come before the fill
    ks = int(sh.argmax()) if sh.any() else None
    kt = int(th.argmax()) if th.any() else None
    if ks is not None and (kt is None or ks <= kt):              # stop first (or same minute)
        px = max(o1[d, m + ks], stop) if dir_ < 0 else min(o1[d, m + ks], stop)
        return dir_ * (px / entry - 1) * 1e4, 0.0
    if kt is not None:
        return k * R / entry * 1e4, 1.0
    return dir_ * (c1[d, x] / entry - 1) * 1e4, 0.0


def analyze(D):
    dates, yrs = D["dates"].to_numpy(), np.asarray(D["dates"].year)
    stats = dict(sweeps=0, signals=0)
    cells = {(lv, k): [] for lv in ENTRIES for k in KS}
    for d in range(len(dates)):
        sigs = [x for x in (find_setup(D, d, 1, stats), find_setup(D, d, -1, stats)) if x]
        if not sigs:
            continue
        sig = min(sigs, key=lambda x: x["j"])                    # at most one setup per day: the first signal
        stats["signals"] += 1
        sg, dir_ = sig["sg"], -sig["sg"]
        stop = sg * sig["stop_s"]
        levels = {"bottom": sig["gap_bot"], "mid": (sig["gap_bot"] + sig["gap_top"]) / 2, "top": sig["gap_top"]}
        pool = np.where((yrs == yrs[d]) & (np.arange(len(yrs)) != d))[0]
        for lv, level_s in levels.items():
            if level_s >= sig["stop_s"]:
                continue
            fill = find_fill(D, d, sg, sig, level_s)
            if fill is None:
                continue
            m, entry = fill
            if dir_ * (stop - entry) >= 0:
                continue
            frac = abs(stop - entry) / entry
            pv = pre_vol(D, m)
            gapv = np.abs(np.log(np.maximum(pv[pool], 1e-6)) - np.log(max(pv[d], 1e-6)))
            ctrl = pool[np.argsort(gapv)[:N_CTRL]]               # same year, minute, direction, stop distance; closest volatility
            info = dict(date=str(dates[d])[:10], side="short" if dir_ < 0 else "long", sweep_bar=tlab(5 * sig["s"]),
                        sweep_extreme=round(float(stop), 2), prior_swing=round(float(sg * sig["L1"]), 2),
                        gap=sorted([round(float(sg * sig["gap_bot"]), 2), round(float(sg * sig["gap_top"]), 2)]),
                        break_closed=tlab(5 * sig["j"] + 5), filled=tlab(m), entry=round(float(entry), 2))
            for k in KS:
                p, w = outcome(D, d, m, dir_, entry, stop, k)
                cp, cw = [], []
                for dc in ctrl:
                    e_c = D["o1"][dc, m]
                    q, z = outcome(D, dc, m, dir_, e_c, e_c * (1 - dir_ * frac), k)
                    cp.append(q); cw.append(z)
                cells[(lv, k)].append(dict(date=dates[d], dir=dir_, pnl=p, win=w, cpnl=float(np.mean(cp)),
                                           cwin=float(np.mean(cw)), info=info))
    return cells, stats


def arrays(lst):
    dt = np.array([r["date"] for r in lst])
    pnl, cp = np.array([r["pnl"] for r in lst]), np.array([r["cpnl"] for r in lst])
    return dict(dm=dt < SPLIT, vm=dt >= SPLIT, pnl=pnl, cp=cp, ex=pnl - cp,
                win=np.array([r["win"] for r in lst]), cwin=np.array([r["cwin"] for r in lst]),
                dirs=np.array([r["dir"] for r in lst]))


for sym in ["SPY", "QQQ"]:
    D = load(sym)
    cells, stats = analyze(D)
    print(f"\n{'=' * 20} {sym} {'=' * 20}")
    print(f"  Funnel: sweeps found {stats['sweeps']} -> signals (sweep + FVG + structure break) {stats['signals']}, at most one per day")
    if stats["signals"] < 60:
        print("  WARNING: fewer than 60 signals in 10 years: only a very large effect could be detected")
    print("  Limit order fill rates: " + ", ".join(
        f"{lv} {len(cells[(lv, 1.0)]) / max(stats['signals'], 1):.0%}" for lv in ENTRIES))
    print("\n  entry   k | n (disc/val) | 2017-21: target-first setup/ctrl   P&L setup/ctrl (bps)   excess t | "
          "2022-26: P&L setup/ctrl   excess t")
    best = None
    for (lv, k), lst in cells.items():
        if not lst:
            continue
        A = arrays(lst)
        dm, vm = A["dm"], A["vm"]
        if dm.sum() < MIN_HALF or vm.sum() < MIN_HALF:
            print(f"  {lv:6s} {k:.0f} | {dm.sum():3d}/{vm.sum():3d} | too few trades in one half")
            continue
        td, tv = tstat(A["ex"][dm]), tstat(A["ex"][vm])
        print(f"  {lv:6s} {k:.0f} | {dm.sum():3d}/{vm.sum():3d} | {A['win'][dm].mean():5.0%} / {A['cwin'][dm].mean():5.0%}"
              f"          {A['pnl'][dm].mean():6.1f} / {A['cp'][dm].mean():6.1f}          {td:6.2f} | "
              f"{A['pnl'][vm].mean():6.1f} / {A['cp'][vm].mean():6.1f}      {tv:6.2f}")
        if best is None or td > best[0]:
            best = (td, lv, k, lst, A)
    if best is None:
        print("\n  No cell has enough trades in both halves: this pattern cannot be evaluated on this symbol.")
        continue
    td, lv, k, lst, A = best
    vm = A["vm"]
    ev, rv = A["ex"][vm], A["pnl"][vm]
    ok = ev.mean() > 0 and tstat(ev) > VAL_T and rv.mean() > 0
    print(f"\n  Best cell, chosen on 2017-2021 only: entry at the gap {lv}, target {k:.0f}R (discovery excess t={td:.2f})")
    print(f"  VALIDATION: n={len(rv)}, gross {rv.mean():.2f} bps, excess vs control {ev.mean():.2f} bps "
          f"(t={tstat(ev):.2f}), net@1bp {rv.mean() - 1:.2f}, net@3bps {rv.mean() - 3:.2f} -> {'PASS' if ok else 'FAIL'}")
    print("  By side (all years, descriptive):")
    for sd, name in [(-1, "shorts"), (1, "longs")]:
        mk = A["dirs"] == sd
        if mk.sum() > 2:
            print(f"    {name}: n={mk.sum()}, P&L {A['pnl'][mk].mean():.1f} bps, excess vs control {A['ex'][mk].mean():.1f} bps")
    print("  Examples to check on a chart (bar start times, New York):")
    pick = np.random.default_rng(1).choice(len(lst), size=min(6, len(lst)), replace=False)
    print(pd.DataFrame([lst[i]["info"] for i in sorted(pick)]).to_string(index=False))