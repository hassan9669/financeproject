import numpy as np
import pandas as pd
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Pattern definition: identical to test_lower_high.py, plus a cap on how long the rejection may take
GAP_MULT, PULL, LH_MIN, LH_MAX = 1.0, 3.0, 0.25, 2.0
MIN_BARS, MAX_BARS = 3, 24
CAPS = (2, 3, 5)                     # max 5-minute bars between the lower-high bar and the rejection bar
HOLD_MIN = 120                       # follow every trade for 2 hours
HOLD_BARS = HOLD_MIN // 5
LAST_ENTRY_BAR = 78 - HOLD_BARS      # entries up to 14:00 so 2 hours always fit
N_CTRL = 20                          # matched control days per setup
KS = [1.0, 2.0, 3.0]                 # target = k x the distance from entry to the high
MIN_K = 5                            # ignore minutes 1-4: trade prices bounce between bid and ask
SPLIT = np.datetime64("2022-01-01")
VAL_T = 2.5                          # 3 caps x 2 symbols x 2 tests
MIN_HALF = 20                        # minimum setups per half to evaluate a cap
SEL = [5, 10, 15, 20, 30, 45, 60, 75, 90, 105, 120]


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan


def tvec(P):
    with np.errstate(divide="ignore", invalid="ignore"):
        return P.mean(0) / (P.std(0, ddof=1) / np.sqrt(len(P)))


def load(sym):
    df = pd.concat([pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
                   ignore_index=True).sort_values("t")
    df = df[df.groupby("date")["t"].transform("size") == 390]
    o1, h1, l1, c1 = (df[k].to_numpy().reshape(-1, 390) for k in ["o", "h", "l", "c"])
    n = len(o1)
    h5, l5 = h1.reshape(n, 78, 5).max(2), l1.reshape(n, 78, 5).min(2)
    c5 = c1[:, 4::5]
    U = pd.Series((h5 - l5).mean(1)).rolling(20).mean().shift(1).to_numpy()
    return dict(o1=o1, h1=h1, l1=l1, c1=c1, h5=h5, l5=l5, c5=c5, U=U, pv_cache={},
                dates=pd.to_datetime(df["date"].to_numpy()[::390]))


def pre_vol(D, m0):
    """Volatility of the hour before minute m0, for every day: root mean square of 1-minute returns, in bps."""
    if m0 not in D["pv_cache"]:
        c1 = D["c1"]
        lo = max(1, m0 - 60)
        r = np.log(c1[:, lo:m0] / c1[:, lo - 1:m0 - 1])
        D["pv_cache"][m0] = np.sqrt((r ** 2).mean(1)) * 1e4
    return D["pv_cache"][m0]


def scan(D, cap):
    h5, l5, c5, U = D["h5"], D["l5"], D["c5"], D["U"]
    out = []
    for d in range(len(U)):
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
                phase, LH, lhb = 0, None, None
                for j in range(k + 2, 77):
                    if j - hb > MAX_BARS:
                        break
                    if phase == 0:
                        if H - lo[j] >= PULL * u:
                            phase = 1
                        elif hi[j] > H:
                            H, hb = hi[j], j
                        continue
                    if hi[j] > H:
                        break                                  # new high: the breakout worked, no setup
                    if LH is None or hi[j] > LH:
                        LH, lhb = hi[j], j                     # rally still rising: nothing is confirmed yet
                        continue
                    if j - lhb > cap:
                        break                                  # rejection took too long: no setup
                    if cl[j] < lo[lhb] and H - LH_MAX * u <= LH <= H - LH_MIN * u:
                        if j - hb >= MIN_BARS and j + 1 <= LAST_ENTRY_BAR:
                            cands.append((j + 1, s, s * H, (j - hb) * 5))   # s*H = actual price of the high (or low)
                        break
        busy = -1
        for e, s, Hp, form in sorted(cands):                   # one trade per 2 hours
            if e > busy:
                out.append((d, e, s, Hp, form))
                busy = e + HOLD_BARS
    return out


def fill_at_stop(open_px, stop_px, s):
    return max(open_px, stop_px) if s > 0 else min(open_px, stop_px)     # a gap through the stop fills worse


def path(D, d, m0, s, stop_px):
    o1, h1, l1, c1 = D["o1"], D["h1"], D["l1"], D["c1"]
    entry = o1[d, m0]
    sl = slice(m0, m0 + HOLD_MIN)
    raw = -s * (c1[d, sl] / entry - 1) * 1e4                  # fade return if we exit at the close of minute k
    hit = (h1[d, sl] >= stop_px) if s > 0 else (l1[d, sl] <= stop_px)
    stopped = raw.copy()
    if hit.any():
        ks = int(hit.argmax())
        stopped[ks:] = -s * (fill_at_stop(o1[d, m0 + ks], stop_px, s) / entry - 1) * 1e4
    return raw, stopped, bool(hit.any())


def barrier(D, d, m0, s, dist, k):
    o1, h1, l1, c1 = D["o1"], D["h1"], D["l1"], D["c1"]
    entry = o1[d, m0]
    stop_px, tgt_px = entry * (1 + s * dist), entry * (1 - s * k * dist)
    sl = slice(m0, m0 + HOLD_MIN)
    if s > 0:
        sh, th = h1[d, sl] >= stop_px, l1[d, sl] <= tgt_px
    else:
        sh, th = l1[d, sl] <= stop_px, h1[d, sl] >= tgt_px
    ks = int(sh.argmax()) if sh.any() else HOLD_MIN
    kt = int(th.argmax()) if th.any() else HOLD_MIN
    if ks == HOLD_MIN and kt == HOLD_MIN:                    # neither hit: exit after 2 hours
        return -s * (c1[d, m0 + HOLD_MIN - 1] / entry - 1) * 1e4, 0.0
    if ks <= kt:                                             # stop first (or same minute: assume stop)
        return -s * (fill_at_stop(o1[d, m0 + ks], stop_px, s) / entry - 1) * 1e4, 0.0
    return k * dist * 1e4, 1.0


def analyze(D, cap):
    dates, yrs = D["dates"].to_numpy(), np.asarray(D["dates"].year)
    rec = []
    for d, e, s, Hp, form in scan(D, cap):
        m0 = 5 * e
        entry = D["o1"][d, m0]
        dist = s * (Hp / entry - 1)                          # distance from entry to the high, as a fraction
        if dist <= 0:
            continue
        raw, stp, sstop = path(D, d, m0, s, Hp)
        bars = [barrier(D, d, m0, s, dist, k) for k in KS]
        pv = pre_vol(D, m0)
        pool = np.where((yrs == yrs[d]) & (np.arange(len(yrs)) != d))[0]
        gap = np.abs(np.log(np.maximum(pv[pool], 1e-6)) - np.log(max(pv[d], 1e-6)))
        ctrl = pool[np.argsort(gap)[:N_CTRL]]                # same year, minute, direction, stop distance, closest volatility
        cr, cs, cst, cb = [], [], [], []
        for dc in ctrl:
            r_, s_, f_ = path(D, dc, m0, s, D["o1"][dc, m0] * (1 + s * dist))
            cr.append(r_); cs.append(s_); cst.append(f_)
            cb.append([barrier(D, dc, m0, s, dist, k) for k in KS])
        cb = np.array(cb)
        rec.append(dict(date=dates[d], raw=raw, stp=stp, craw=np.mean(cr, 0), cstp=np.mean(cs, 0),
                        s_stop=float(sstop), c_stop=np.mean(cst),
                        s_ever=float(raw.max() > 0), s_best=raw.max(),
                        c_ever=np.mean([x.max() > 0 for x in cr]), c_best=np.mean([x.max() for x in cr]),
                        b_ret=np.array([b[0] for b in bars]), b_win=np.array([b[1] for b in bars]),
                        cb_ret=cb[:, :, 0].mean(0), cb_win=cb[:, :, 1].mean(0),
                        pv_s=pv[d], pv_c=pv[ctrl].mean(), pv_pool=pv[pool].mean()))
    return rec


def evaluate(rec):
    X = lambda key: np.array([r[key] for r in rec])
    dt = X("date")
    dm, vm = dt < SPLIT, dt >= SPLIT
    A = dict(X=X, dm=dm, vm=vm, SR=X("raw"), SS=X("stp"), CR=X("craw"), CS=X("cstp"),
             Br=X("b_ret"), Bw=X("b_win"), CBr=X("cb_ret"), CBw=X("cb_win"))
    A["ex"] = A["SS"] - A["CS"]
    A["td"], A["tv"] = tvec(A["ex"][dm]), tvec(A["ex"][vm])
    k0 = MIN_K + int(np.nanargmax(A["td"][MIN_K - 1:]))      # best minute, hypothesis direction only
    ev, rv = A["ex"][vm, k0 - 1], A["SS"][vm, k0 - 1]
    A["p1"] = dict(k0=k0, td=A["td"][k0 - 1], ev=ev, rv=rv,
                   ok=ev.mean() > 0 and tstat(ev) > VAL_T and rv.mean() > 0)
    res = []
    for i, k in enumerate(KS):
        ex3 = A["Br"][:, i] - A["CBr"][:, i]
        res.append((tstat(ex3[dm]), i, k, ex3))
    td3, i, k, ex3 = max(res, key=lambda r: r[0])
    ev3, rv3 = ex3[vm], A["Br"][vm, i]
    A["p3"] = dict(i=i, k=k, td=td3, ev=ev3, rv=rv3,
                   ok=ev3.mean() > 0 and tstat(ev3) > VAL_T and rv3.mean() > 0)
    A["res3"] = res
    return A


def verdict(label, p):
    ev, rv = p["ev"], p["rv"]
    print(f"  {label}: n={len(rv)}, gross {rv.mean():.2f} bps, excess vs control {ev.mean():.2f} bps "
          f"(t={tstat(ev):.2f}), net@1bp {rv.mean() - 1:.2f}, net@3bps {rv.mean() - 3:.2f} -> "
          f"{'PASS' if p['ok'] else 'FAIL'}")


def detail(sym, cap, A):
    dm, vm, X = A["dm"], A["vm"], A["X"]

    def show(title, Sx, Cx):
        ex = Sx - Cx
        td, tv = tvec(ex[dm]), tvec(ex[vm])
        print(f"\n{title}")
        print("   min | 2017-21: setup  control  excess (t) | 2022-26: excess (t)")
        for k in SEL:
            print(f"   {k:3d} |        {Sx[dm, k-1].mean():6.1f} {Cx[dm, k-1].mean():6.1f} {ex[dm, k-1].mean():6.1f} "
                  f"({td[k-1]:5.2f}) |        {ex[vm, k-1].mean():6.1f} ({tv[k-1]:5.2f})")

    print(f"\n{'#' * 10} DETAIL FOR {sym}, WINNING CAP = {cap} bars ({cap * 5} min) {'#' * 10}")
    print(f"  Hit the stop (new high) within 2 hours: setups {X('s_stop').mean():.0%}, "
          f"volatility-matched controls {X('c_stop').mean():.0%}")
    show("PART 1a: average fade return in bps if you exit k minutes after entry, WITH the stop at the high "
         "(positive excess = the pattern beats volatility-matched entries at the same time of day)", A["SS"], A["CS"])
    show("PART 1b: same, with NO stop (the raw path)", A["SR"], A["CR"])
    verdict(f"VALIDATION at minute {A['p1']['k0']} (best discovery minute, excess t={A['p1']['td']:.2f})", A["p1"])

    pd.DataFrame({"minute": np.arange(1, HOLD_MIN + 1), "setup_disc": A["SS"][dm].mean(0),
                  "control_disc": A["CS"][dm].mean(0), "excess_disc": A["ex"][dm].mean(0), "t_disc": A["td"],
                  "excess_val": A["ex"][vm].mean(0), "t_val": A["tv"]}).to_csv(f"lowerhigh_profile_{sym}.csv", index=False)
    x = np.arange(1, HOLD_MIN + 1)
    plt.figure(figsize=(10, 5))
    for lab, m in [("2017-2021", dm), ("2022-2026", vm)]:
        mu, se = A["ex"][m].mean(0), A["ex"][m].std(0, ddof=1) / np.sqrt(m.sum())
        plt.plot(x, mu, label=lab)
        plt.fill_between(x, mu - 1.96 * se, mu + 1.96 * se, alpha=0.15)
    plt.axhline(0, color="k", lw=0.8)
    plt.xlabel("minutes after entry")
    plt.ylabel("excess fade return vs volatility-matched control (bps)")
    plt.title(f"{sym}: lower-high setups (cap {cap * 5} min), exit at each minute, stop at the high")
    plt.legend()
    plt.savefig(f"lowerhigh_profile_{sym}.png", dpi=120, bbox_inches="tight")
    plt.close()

    print("\nPART 2: was the trade ever in profit within 2 hours? (hindsight diagnostic, not a strategy)")
    print(f"   setups:   positive at some point {X('s_ever').mean():.0%}, best moment averages {X('s_best').mean():.1f} bps")
    print(f"   controls: positive at some point {X('c_ever').mean():.0%}, best moment averages {X('c_best').mean():.1f} bps")

    print("\nPART 3: target at k x R (R = distance from entry to the high), stop at the high, exit after 2 hours otherwise")
    print("   (compare each target-first rate with its volatility-matched control, not with 50%)")
    for td3, i, k, ex3 in A["res3"]:
        print(f"   k={k}: 2017-21 target first {A['Bw'][dm, i].mean():.0%} (control {A['CBw'][dm, i].mean():.0%}), "
              f"P&L {A['Br'][dm, i].mean():.1f} vs {A['CBr'][dm, i].mean():.1f} bps, excess t={td3:.2f} | "
              f"2022-26 target first {A['Bw'][vm, i].mean():.0%} (control {A['CBw'][vm, i].mean():.0%}), "
              f"excess t={tstat(ex3[vm]):.2f}")
    verdict(f"VALIDATION at k={A['p3']['k']} (best discovery target, excess t={A['p3']['td']:.2f})", A["p3"])


for sym in ["SPY", "QQQ"]:
    D = load(sym)
    results = {}
    for cap in CAPS:
        rec = analyze(D, cap)
        if len(rec) < 2 * MIN_HALF:
            print(f"{sym} cap {cap}: only {len(rec)} setups, skipped")
            continue
        A = evaluate(rec)
        if A["dm"].sum() < MIN_HALF or A["vm"].sum() < MIN_HALF:
            print(f"{sym} cap {cap}: too few setups in one half, skipped")
            continue
        results[cap] = A

    print(f"\n{'=' * 22} {sym}: SUMMARY BY CAP (pass bar: excess t > {VAL_T}) {'=' * 22}")
    print("  Matching check: average volatility of the hour before entry (bps per minute)")
    for cap, A in results.items():
        X = A["X"]
        print(f"   cap {cap * 5:2d}m: setups {X('pv_s').mean():.2f} | matched controls {X('pv_c').mean():.2f} | "
              f"all same-year days {X('pv_pool').mean():.2f}")
    print("\n  cap  setups(disc/val) stop% setup/ctrl | PART 1a: best min  disc t  val gross  val excess (t)  | "
          "PART 3: best k  disc t  val gross  val excess (t)")
    for cap, A in results.items():
        p1, p3, X = A["p1"], A["p3"], A["X"]
        print(f"  {cap * 5:3d}m  {len(X('s_stop')):4d} ({A['dm'].sum()}/{A['vm'].sum()})   "
              f"{X('s_stop').mean():.0%}/{X('c_stop').mean():.0%}   | "
              f"{p1['k0']:15d}  {p1['td']:6.2f}  {p1['rv'].mean():9.2f}  {p1['ev'].mean():8.2f} ({tstat(p1['ev']):5.2f}) "
              f"{'PASS' if p1['ok'] else 'FAIL'} | "
              f"{p3['k']:11.1f}  {p3['td']:6.2f}  {p3['rv'].mean():9.2f}  {p3['ev'].mean():8.2f} ({tstat(p3['ev']):5.2f}) "
              f"{'PASS' if p3['ok'] else 'FAIL'}")
    if not results:
        continue
    winner = max(results, key=lambda c: results[c]["p1"]["td"])     # chosen on discovery results only
    print(f"\n  Winning cap, chosen on 2017-2021 results only: {winner * 5} minutes")
    detail(sym, winner, results[winner])