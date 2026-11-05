import warnings
warnings.filterwarnings("ignore", message=".*inplace.*")
import numpy as np
import pandas as pd
import yfinance as yf

SPLIT = pd.Timestamp("2013-01-01")
HORIZONS = (1, 2, 3, 5, 10)      # exit at the close of day t+h; entry at the open of day t+1
SPACING = 10                     # after a signal, skip the next 10 trading days
N_CTRL = 20
MIN_HALF = 25
VAL_T = 2.5                      # 4 patterns x 2 symbols
PIV = 5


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


def double_top(H, L, C, atr):
    """Bearish double-top signals (True on the day of the neckline break). Call with mirrored prices for double bottoms."""
    n = len(H)
    sig = np.zeros(n, bool)
    pivots, armed = [], None
    for t in range(n):
        if armed is not None:                                    # check for the break BEFORE arming anything new today
            neck, cap, deadline = armed
            if C[t] > cap or t > deadline:
                armed = None
            elif C[t] < neck:
                sig[t] = True
                armed = None
        p = t - PIV
        if p >= PIV and H[p] > H[p - PIV:p].max() and H[p] >= H[p + 1:p + 1 + PIV].max():
            pivots.append(p)
            if len(pivots) >= 2 and not np.isnan(atr[t]):
                a, b = pivots[-2], pivots[-1]
                neck = L[a:b + 1].min()
                if (10 <= b - a <= 60 and abs(H[b] - H[a]) <= 0.5 * atr[t] and a >= 20 and C[a] > C[a - 20]
                        and neck <= min(H[a], H[b]) - 1.5 * atr[t] and C[t] >= neck):
                    armed = (neck, max(H[a], H[b]), t + 30)
    return sig


def patterns(df):
    O, H, L, C = (df[k].to_numpy() for k in ["Open", "High", "Low", "Close"])
    n = len(C)
    up = np.r_[False, C[1:] > C[:-1]]
    dn = np.r_[False, C[1:] < C[:-1]]

    def run(b, w):                                               # True where the last w values (including today) are all True
        return pd.Series(b.astype(int)).rolling(w).sum().to_numpy() == w

    prev = lambda b: np.r_[False, b[:-1]]
    out = {}
    out["streak"] = np.where(run(up, 4), -1, np.where(run(dn, 4), 1, 0))

    d = pd.Series(C).diff()
    g = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    l = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = (100 - 100 / (1 + g / l)).to_numpy().copy()    
    rsi[:30] = np.nan
    out["rsi14"] = np.where(rsi > 70, -1, np.where(rsi < 30, 1, 0))

    R, body = H - L, np.abs(C - O)
    lower, upper = np.minimum(O, C) - L, H - np.maximum(O, C)
    ok = R > 0
    hammer = ok & (body <= 0.3 * R) & (lower >= 0.6 * R) & (upper <= 0.1 * R)
    star = ok & (body <= 0.3 * R) & (upper >= 0.6 * R) & (lower <= 0.1 * R)
    doji = ok & (body <= 0.1 * R)
    dn3, up3 = run(prev(dn), 3), run(prev(up), 3)                # the 3 days BEFORE today
    out["candle"] = np.where((hammer | doji) & dn3, 1, np.where((star | doji) & up3, -1, 0))

    tr = np.maximum.reduce([H - L, np.abs(H - np.r_[np.nan, C[:-1]]), np.abs(L - np.r_[np.nan, C[:-1]])])
    atr = pd.Series(tr).ewm(alpha=1 / 14, adjust=False).mean().to_numpy().copy()
    atr[:30] = np.nan
    top, bot = double_top(H, L, C, atr), double_top(-L, -H, -C, atr)
    out["double"] = np.where(top, -1, np.where(bot, 1, 0))
    return out


def thin(dirs, n):
    keep, last = [], -10 ** 9
    for t in range(n - 1 - max(HORIZONS)):
        if dirs[t] != 0 and t - last > SPACING:
            keep.append((t, int(dirs[t])))
            last = t
    return keep


TITLES = {"streak": "STREAK: 4 up closes -> short, 4 down closes -> long (the article's own example)",
          "rsi14": "RSI(14): above 70 -> short, below 30 -> long",
          "candle": "REVERSAL CANDLE (hammer / shooting star / doji) after a 3-day streak",
          "double": "DOUBLE TOP / BOTTOM, entry on the neckline break"}

for tk in ["SPY", "QQQ"]:
    df = load(tk)
    n = len(df)
    O, C = df["Open"].to_numpy(), df["Close"].to_numpy()
    dates = df.index
    yrs = np.asarray(dates.year)
    Rm = np.full((n, len(HORIZONS)), np.nan)
    for j, h in enumerate(HORIZONS):
        Rm[:n - h, j] = (C[h:] / O[1:n - h + 1] - 1) * 1e4      # long trade: open of t+1 to close of t+h
    vol = pd.Series(C).pct_change().rolling(20).std().to_numpy()
    usable = ~np.isnan(Rm[:, -1]) & ~np.isnan(vol)
    print(f"\n{'=' * 22} {tk}: {n} days, {dates[0].date()} to {dates[-1].date()} {'=' * 22}")

    for name, dirs in patterns(df).items():
        ev = thin(dirs, n)
        print(f"\n-- {TITLES[name]}")
        print(f"   raw signals {int((dirs != 0).sum())}, after skipping overlaps {len(ev)}")
        if not ev:
            continue
        sigs = dirs != 0
        pnl = np.zeros((len(ev), len(HORIZONS)))
        ctl = np.zeros_like(pnl)
        for i, (t, d) in enumerate(ev):
            pool = np.where((yrs == yrs[t]) & usable & ~sigs)[0]
            near = pool[np.argsort(np.abs(np.log(vol[pool]) - np.log(vol[t])))[:N_CTRL]]
            pnl[i] = d * Rm[t]
            ctl[i] = d * Rm[near].mean(0)
        ex = pnl - ctl
        edate = np.array([dates[t] for t, _ in ev])
        edir = np.array([d for _, d in ev])
        dm, vm = edate < SPLIT, edate >= SPLIT
        print(f"   events: {dm.sum()} before 2013, {vm.sum()} from 2013 on")
        if dm.sum() < MIN_HALF or vm.sum() < MIN_HALF:
            print("   too few events in one half: cannot be evaluated")
            continue
        print("   exit after |  before 2013: trade  control  excess (t)  | 2013 on: trade  control  excess (t)   [bps]")
        for j, h in enumerate(HORIZONS):
            print(f"   {h:3d} day(s) |            {pnl[dm, j].mean():6.1f} {ctl[dm, j].mean():7.1f} {ex[dm, j].mean():7.1f} "
                  f"({tstat(ex[dm, j]):5.2f})  |          {pnl[vm, j].mean():6.1f} {ctl[vm, j].mean():7.1f} "
                  f"{ex[vm, j].mean():7.1f} ({tstat(ex[vm, j]):5.2f})")
        td = [tstat(ex[dm, j]) for j in range(len(HORIZONS))]
        jb = int(np.nanargmax(td))
        ev_v, rv = ex[vm, jb], pnl[vm, jb]
        ok = ev_v.mean() > 0 and tstat(ev_v) > VAL_T and rv.mean() > 0
        print(f"   Best discovery horizon: {HORIZONS[jb]} day(s) (excess t={td[jb]:.2f}), in the pattern's direction only")
        print(f"   VALIDATION: n={len(rv)}, gross {rv.mean():.2f} bps, excess {ev_v.mean():.2f} bps (t={tstat(ev_v):.2f}), "
              f"net@0.2bp {rv.mean() - 0.2:.2f}, net@1bp {rv.mean() - 1:.2f} -> {'PASS' if ok else 'FAIL'}")
        for sd, lab in [(-1, "shorts"), (1, "longs")]:
            m = edir == sd
            if m.sum() > 2:
                print(f"   {lab} (all years, descriptive): n={m.sum()}, trade {pnl[m, jb].mean():.1f} bps, "
                      f"excess vs control {ex[m, jb].mean():.1f} bps")