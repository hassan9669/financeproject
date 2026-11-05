import warnings
warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd
from pathlib import Path

SPLIT = np.datetime64("2022-01-01")
N_CTRL = 20
VAL_T = 2.5                                  # 2 strategies x 2 symbols


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan


def load_bars(sym, minutes):
    df = pd.concat([pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
                   ignore_index=True).sort_values("t")
    df = df[df.groupby("date")["t"].transform("size") == 390]
    o, h, l, c, v = (df[k].to_numpy().reshape(-1, 390) for k in ["o", "h", "l", "c", "v"])
    n, nb = len(o), 390 // minutes
    B = dict(O=o[:, ::minutes], C=c[:, minutes - 1::minutes], H=h.reshape(n, nb, minutes).max(2),
             L=l.reshape(n, nb, minutes).min(2), V=v.reshape(n, nb, minutes).sum(2),
             n=n, nb=nb, minutes=minutes, dates=pd.to_datetime(df["date"].to_numpy()[::390]))
    tp = (B["H"] + B["L"] + B["C"]) / 3
    B["VWAP"] = np.cumsum(tp * B["V"], 1) / np.cumsum(B["V"], 1)      # session VWAP, resets every morning
    return B


flat = lambda a: a.reshape(-1)
ema = lambda x, span: pd.Series(x).ewm(span=span, adjust=False).mean().to_numpy()
wilder = lambda x, n: pd.Series(x).ewm(alpha=1 / n, adjust=False).mean().to_numpy()
recent = lambda b, w: pd.Series(b.astype(int)).rolling(w).max().to_numpy() == 1     # True on any of the last w bars
cross_up = lambda a, b: (a > b) & np.r_[False, (a <= b)[:-1]]
cross_dn = lambda a, b: (a < b) & np.r_[False, (a >= b)[:-1]]
I_ = lambda x: x.astype(int)


def indicators(B):
    o, h, l, c, v = (flat(B[k]) for k in ["O", "H", "L", "C", "V"])
    I = dict(o=o, h=h, l=l, c=c, v=v, vwap=flat(B["VWAP"]))
    I["ema9"], I["ema21"], I["ema200"] = ema(c, 9), ema(c, 21), ema(c, 200)
    I["macd"] = ema(c, 12) - ema(c, 26)
    I["macds"] = ema(I["macd"], 9)
    d = pd.Series(c).diff()
    g, ls = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    I["rsi"] = (100 - 100 / (1 + g / ls)).to_numpy()
    pc = np.r_[np.nan, c[:-1]]
    tr = np.maximum.reduce([h - l, np.abs(h - pc), np.abs(l - pc)])
    tr[0] = h[0] - l[0]
    I["atr"] = wilder(tr, 14)
    I["volma"] = pd.Series(v).rolling(20).mean().to_numpy()
    lo14, hi14 = pd.Series(l).rolling(14).min(), pd.Series(h).rolling(14).max()
    k = (100 * (pd.Series(c) - lo14) / (hi14 - lo14)).rolling(3).mean()
    I["stk"], I["std"] = k.to_numpy(), k.rolling(3).mean().to_numpy()
    I["hh20"] = pd.Series(h).rolling(20).max().shift(1).to_numpy()
    I["ll20"] = pd.Series(l).rolling(20).min().shift(1).to_numpy()
    return I


def swings(h, l, k=3):
    """Most recent confirmed swing low/high as of each bar (a pivot is known k bars after it forms)."""
    n = len(h)
    last_l, last_h = np.full(n, np.nan), np.full(n, np.nan)
    cl = ch = np.nan
    for i in range(n):
        p = i - k
        if p >= k:
            if l[p] < l[p - k:p].min() and l[p] <= l[p + 1:p + 1 + k].min():
                cl = l[p]
            if h[p] > h[p - k:p].max() and h[p] >= h[p + 1:p + 1 + k].max():
                ch = h[p]
        last_l[i], last_h[i] = cl, ch
    return last_l, last_h


def clock(minutes, b):
    t = 570 + minutes * b
    return f"{t // 60}:{t % 60:02d}"


# ---------- Strategy A: the 15-minute EMA / RSI / MACD / volume breakout ----------
def events_stack(B, I):
    n, nb, m = B["n"], B["nb"], B["minutes"]
    ru, rd = recent(cross_up(I["ema9"], I["ema21"]), 3), recent(cross_dn(I["ema9"], I["ema21"]), 3)
    mu, md = recent(cross_up(I["macd"], I["macds"]), 3), recent(cross_dn(I["macd"], I["macds"]), 3)
    prev_h, prev_l = np.r_[np.nan, I["h"][:-1]], np.r_[np.nan, I["l"][:-1]]
    vol_ok = I["v"] >= 1.25 * I["volma"]
    c, rsi = I["c"], I["rsi"]
    long_ = (c > I["ema21"]) & ru & (rsi >= 40) & (rsi <= 70) & mu & (c > prev_h) & vol_ok
    short_ = (c < I["ema21"]) & rd & (rsi >= 30) & (rsi <= 60) & md & (c < prev_l) & vol_ok
    sl, sh = swings(I["h"], I["l"])
    b = np.tile(np.arange(nb), n)
    ok = (np.arange(n * nb) >= 300) & (b <= nb - 3)
    ev = []
    for i in np.nonzero((long_ | short_) & ok)[0]:
        d, bi = divmod(i, nb)
        s, e = (1 if long_[i] else -1), bi + 1
        entry = B["O"][d, e]
        if s > 0:
            c_ = [x for x in (sl[i], I["ema21"][i]) if x < entry]
            stop = max(c_) if c_ else None                       # the nearer one
        else:
            c_ = [x for x in (sh[i], I["ema21"][i]) if x > entry]
            stop = min(c_) if c_ else None
        if stop is None:
            continue
        sf = abs(entry - stop) / entry
        if sf > 0:
            ev.append((d, e, s, (sf,), dict(time=clock(m, e), entry=round(float(entry), 2), stop_bps=round(sf * 1e4, 1))))
    return ev


def outcome_two(B, d, e, s, sf):
    O, H, L, C, nb = B["O"][d], B["H"][d], B["L"][d], B["C"][d], B["nb"]
    entry = O[e]
    R = sf * entry
    stop, t1, t2 = entry - s * R, entry + s * 1.5 * R, entry + s * 2.5 * R
    got1, banked = False, 0.0
    for j in range(e, nb):
        w = 0.5 if got1 else 1.0
        if j == nb - 1:                                           # flat 15 minutes before the close
            return banked + w * s * (O[j] / entry - 1) * 1e4, j
        if (L[j] <= stop) if s > 0 else (H[j] >= stop):
            px = stop if j == e else (min(O[j], stop) if s > 0 else max(O[j], stop))
            return banked + w * s * (px / entry - 1) * 1e4, j
        if not got1 and ((H[j] >= t1) if s > 0 else (L[j] <= t1)):
            banked += 0.5 * s * (t1 / entry - 1) * 1e4
            got1, stop = True, entry                              # half off, stop to breakeven
        if got1 and ((H[j] >= t2) if s > 0 else (L[j] <= t2)):
            return banked + 0.5 * s * (t2 / entry - 1) * 1e4, j
        if not got1 and j - e + 1 >= 8:                           # no progress within 2 hours
            return s * (C[j] / entry - 1) * 1e4, j
    return banked, nb - 1


# ---------- Strategy B: Options Scalper v2 signals, tested on the underlying ----------
def events_scalper(B, I):
    n, nb, m = B["n"], B["nb"], B["minutes"]
    f, sl_, tr, c, o, h, l, v = I["ema9"], I["ema21"], I["ema200"], I["c"], I["o"], I["h"], I["l"], I["v"]
    ru, rd = recent(cross_up(f, sl_), 3), recent(cross_dn(f, sl_), 3)
    spike = v > 1.2 * I["volma"]
    rsi, vw, mac, mas, k, dd = I["rsi"], I["vwap"], I["macd"], I["macds"], I["stk"], I["std"]
    call = (2 * I_(ru) + I_(f > sl_) + I_((rsi >= 45) & (rsi <= 65)) + I_(c > vw) + I_(mac > mas)
            + I_(spike & (c > o)) + I_((k < 20) | (k > dd)) + I_(c > tr) + I_(h > I["hh20"]))
    put = (2 * I_(rd) + I_(f < sl_) + I_((rsi >= 35) & (rsi <= 55)) + I_(c < vw) + I_(mac < mas)
           + I_(spike & (c < o)) + I_((k > 80) | (k < dd)) + I_(c < tr) + I_(l < I["ll20"]))
    sig = np.where(ru & (call >= 4) & (call > put), 1, np.where(rd & (put >= 4) & (put > call), -1, 0))
    b = np.tile(np.arange(nb), n)
    ok = (np.arange(n * nb) >= 300) & ((b <= 17) | ((b >= 60) & (b <= 76)))      # 9:30-11:00 and 14:30-15:55
    ev, last = [], -10 ** 9
    for i in np.nonzero((sig != 0) & ok)[0]:
        if i - last < 5:                                           # cooldown: 5 bars between signals
            continue
        last = i
        d, bi = divmod(i, nb)
        e, s = bi + 1, int(sig[i])
        entry = B["O"][d, e]
        a = I["atr"][i]
        ev.append((d, e, s, (1.5 * a / entry, 2.0 * a / entry),
                   dict(time=clock(m, e), entry=round(float(entry), 2), stop_bps=round(1.5 * a / entry * 1e4, 1))))
    return ev


def outcome_atr(B, d, e, s, sf, tf):
    O, H, L, C, nb = B["O"][d], B["H"][d], B["L"][d], B["C"][d], B["nb"]
    entry = O[e]
    stop, tp = entry * (1 - s * sf), entry * (1 + s * tf)
    for j in range(e, nb):
        if (L[j] <= stop) if s > 0 else (H[j] >= stop):
            px = stop if j == e else (min(O[j], stop) if s > 0 else max(O[j], stop))
            return s * (px / entry - 1) * 1e4, j
        if (H[j] >= tp) if s > 0 else (L[j] <= tp):
            px = tp if j == e else (max(O[j], tp) if s > 0 else min(O[j], tp))
            return s * (px / entry - 1) * 1e4, j
    return s * (C[nb - 1] / entry - 1) * 1e4, nb - 1


# ---------- evaluation against volatility-matched controls ----------
def pre_vol(B, e, cache):
    if e not in cache:
        lb = max(1, 60 // B["minutes"])
        lo = max(0, e - lb)
        r = ((B["H"][:, lo:e] - B["L"][:, lo:e]) / B["C"][:, lo:e]) ** 2
        cache[e] = np.maximum(np.sqrt(r.mean(1)), 1e-6)
    return cache[e]


def evaluate(B, events, fn):
    dates, yrs = B["dates"].to_numpy(), np.asarray(B["dates"].year)
    rows, busy, cache = [], {}, {}
    for d, e, s, params, info in events:
        if e <= busy.get(d, -1):                                   # one position at a time
            continue
        pnl, jx = fn(B, d, e, s, *params)
        busy[d] = jx
        pv = pre_vol(B, e, cache)
        pool = np.where((yrs == yrs[d]) & (np.arange(B["n"]) != d))[0]
        near = pool[np.argsort(np.abs(np.log(pv[pool]) - np.log(pv[d])))[:N_CTRL]]
        ctrl = np.mean([fn(B, u, e, s, *params)[0] for u in near])
        rows.append(dict(date=dates[d], dir=s, pnl=pnl, ctrl=ctrl, **info))
    return rows


def report(sym, name, rows):
    print(f"\n{'=' * 14} {sym} | {name} {'=' * 14}")
    if len(rows) < 30:
        print(f"  only {len(rows)} trades: too few to evaluate")
        return
    df = pd.DataFrame(rows)
    pnl, ex = df["pnl"].to_numpy(), (df["pnl"] - df["ctrl"]).to_numpy()
    dm = df["date"].to_numpy() < SPLIT
    t = tstat(ex)
    wins, losses = pnl[pnl > 0], pnl[pnl <= 0]
    print(f"  trades: {len(df)} ({dm.sum()} in 2017-21, {(~dm).sum()} in 2022-26), longs {(df['dir'] > 0).sum()}, shorts {(df['dir'] < 0).sum()}")
    print(f"  gross {pnl.mean():.2f} bps per trade (hit rate {np.mean(pnl > 0):.0%}, average win {wins.mean():.1f}, "
          f"average loss {losses.mean():.1f}) | matched control {df['ctrl'].mean():.2f} | excess {ex.mean():.2f} (t={t:.2f})")
    print(f"  excess by half: 2017-21 {ex[dm].mean():.2f} (t={tstat(ex[dm]):.2f}) | 2022-26 {ex[~dm].mean():.2f} (t={tstat(ex[~dm]):.2f})")
    for sd, lab in [(1, "longs"), (-1, "shorts")]:
        mk = (df["dir"] == sd).to_numpy()
        if mk.sum() > 2:
            print(f"  {lab}: n={mk.sum()}, gross {pnl[mk].mean():.2f}, excess {ex[mk].mean():.2f}")
    print(f"  net of costs: @0.2bp {pnl.mean() - 0.2:.2f} | @1bp {pnl.mean() - 1:.2f} | @3bps {pnl.mean() - 3:.2f}")
    ok = ex.mean() > 0 and t > VAL_T and pnl.mean() > 0 and ex[dm].mean() > 0 and ex[~dm].mean() > 0
    print(f"  PRE-REGISTERED (excess > 0, t > {VAL_T}, gross > 0, positive in both halves): {'PASS' if ok else 'FAIL'}")
    print("  Examples to check on a chart (entry bar start time, New York):")
    pick = np.random.default_rng(1).choice(len(df), size=min(5, len(df)), replace=False)
    print(df.iloc[sorted(pick)][["date", "dir", "time", "entry", "stop_bps", "pnl"]].round(1).to_string(index=False))


for sym in ["SPY", "QQQ"]:
    for name, minutes, ev_fn, out_fn in [("A: 15-minute EMA/RSI/MACD/volume breakout", 15, events_stack, outcome_two),
                                         ("B: Options Scalper v2 entries on the underlying", 5, events_scalper, outcome_atr)]:
        B = load_bars(sym, minutes)
        events = ev_fn(B, indicators(B))
        print(f"\n[{sym} | {name}] raw entry signals before the one-position rule: {len(events)}")
        report(sym, name, evaluate(B, events, out_fn))