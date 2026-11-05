import numpy as np
import pandas as pd
from itertools import combinations, product
from pathlib import Path

GAP_MULT, PULL, LH_MIN, LH_MAX = 1.0, 3.0, 0.25, 2.0
MIN_BARS, MAX_BARS = 3, 24
SPLIT = "2022-01-01"     # discover before, validate after
MIN_N = 40               # minimum discovery trades per combination
N_PERM = 500
VAL_T = 2.24
rng = np.random.default_rng(0)

def bars5(sym):
    df = pd.concat([pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
                   ignore_index=True).sort_values("t")
    df = df[df.groupby("date")["t"].transform("size") == 390]
    o, h, l, c, v = (df[k].to_numpy().reshape(-1, 390) for k in ["o", "h", "l", "c", "v"])
    n = len(o)
    o5, c5 = o[:, ::5], c[:, 4::5]
    h5, l5 = h.reshape(n, 78, 5).max(2), l.reshape(n, 78, 5).min(2)
    v5 = v.reshape(n, 78, 5).sum(2)
    U = pd.Series((h5 - l5).mean(1)).rolling(20).mean().shift(1).to_numpy()
    return o5, h5, l5, c5, v5, U, pd.to_datetime(df["date"].to_numpy()[::390])

def scan(B):
    o5, h5, l5, c5, v5, U, dates = B
    close = c5[:, 77]
    out = []
    for d in range(6, len(dates)):
        u = U[d]
        if np.isnan(u):
            continue
        r5 = close[d - 1] / close[d - 6] - 1               # prior 5-day trend, known before the open
        cands = []
        for k in range(1, 76):
            for s in (1, -1):
                g = (l5[d, k + 1] - h5[d, k - 1]) if s > 0 else (l5[d, k - 1] - h5[d, k + 1])
                if g < GAP_MULT * u:
                    continue
                hi, lo, cl = (h5[d], l5[d], c5[d]) if s > 0 else (-l5[d], -h5[d], -c5[d])
                hb = k - 1 + int(np.argmax(hi[k - 1:k + 2]))
                H = hi[hb]
                phase, LH, lhb, pb = 0, None, None, None
                for j in range(k + 2, 77):
                    if j - hb > MAX_BARS:
                        break
                    if phase == 0:
                        if H - lo[j] >= PULL * u:
                            phase, pb = 1, j
                        elif hi[j] > H:
                            H, hb = hi[j], j
                        continue
                    if hi[j] > H:
                        break
                    if LH is None or hi[j] > LH:
                        LH, lhb = hi[j], j
                        continue
                    if cl[j] < lo[lhb] and H - LH_MAX * u <= LH <= H - LH_MIN * u:
                        if j - hb >= MIN_BARS:
                            cands.append((j + 1, s, H, LH, k, hb, pb, lhb, j))
                        break
        busy = -1
        for e, s, H, LH, k, hb, pb, lhb, j in sorted(cands):
            if e <= busy or e > 77:
                continue
            hi = h5[d] if s > 0 else -l5[d]
            lo = l5[d] if s > 0 else -h5[d]
            op = o5[d] * s
            x = min(e + int(np.clip(j - hb, MIN_BARS, MAX_BARS)), 78)
            exit_m = None
            for b in range(e, x):
                if hi[b] >= H:
                    exit_m = max(op[b], H)
                    break
            if exit_m is None:
                exit_m = s * c5[d, 77] if x == 78 else op[x]
            trough = pb + int(np.argmin(lo[pb:lhb + 1]))
            run_v = v5[d, k - 1:hb + 1].mean()
            rally_v = v5[d, trough + 1:lhb + 1].mean() if lhb > trough else v5[d, lhb]
            out.append(dict(date=dates[d], dir=s, ret=(op[e] - exit_m) / abs(op[e]) * 1e4,
                            vol_ratio=rally_v / run_v, depth=(H - LH) / u,
                            late=e >= 54, aligned=bool(np.sign(r5) == -s)))
            busy = x
    return pd.DataFrame(out)

def make_cells(df, cuts):
    vr, dp = np.digitize(df["vol_ratio"], cuts["vol"]), np.digitize(df["depth"], cuts["depth"])
    al, vh, lt = df["aligned"].to_numpy(bool), df["vix_high"].to_numpy(bool), df["late"].to_numpy(bool)
    lv = {
        "volume": {f"rally volume {n}": vr == i for i, n in enumerate(["low", "mid", "high"])},
        "depth": {f"lower high {n}": dp == i for i, n in enumerate(["shallow", "mid", "deep"])},
        "trend": {"with 5-day trend": al, "against 5-day trend": ~al},
        "vix": {"VIX high": vh, "VIX low": ~vh},
        "time": {"before 14:00": ~lt, "after 14:00": lt},
        "dir": {"short (bullish gap)": (df["dir"] > 0).to_numpy(), "long (bearish gap)": (df["dir"] < 0).to_numpy()},
    }
    cells = {}
    for group in lv.values():
        cells.update(group)
    for a, b in combinations(lv, 2):
        for (na, ma), (nb, mb) in product(lv[a].items(), lv[b].items()):
            cells[f"{na} & {nb}"] = ma & mb
    return cells

def cell_stats(M, r):
    n = M.sum(1)
    mean = (M @ r) / np.maximum(n, 1)
    var = ((M @ (r * r)) - n * mean ** 2) / np.maximum(n - 1, 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = mean / np.sqrt(var / n)
    return mean, t, n

vix = pd.read_csv("https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS", na_values=".")
vix.columns = ["date", "vix"]
vix["date"] = pd.to_datetime(vix["date"]).astype("datetime64[ns]")
vix = vix.dropna().sort_values("date")
vix["vix_med"] = vix["vix"].rolling(252).median().shift(1)

for sym in ["SPY", "QQQ"]:
    t = scan(bars5(sym))
    t["date"] = t["date"].astype("datetime64[ns]")
    t = pd.merge_asof(t.sort_values("date"), vix, on="date", allow_exact_matches=False).dropna()
    t["vix_high"] = t["vix"] > t["vix_med"]
    disc, val = t[t["date"] < SPLIT].reset_index(drop=True), t[t["date"] >= SPLIT].reset_index(drop=True)
    print(f"\n{'=' * 16} {sym}: {len(t)} setups ({len(disc)} discovery, {len(val)} validation) {'=' * 16}")
    print(f"  All setups: discovery {disc['ret'].mean():.2f} bps, validation {val['ret'].mean():.2f} bps")

    cuts = {"vol": np.quantile(disc["vol_ratio"], [1 / 3, 2 / 3]),
            "depth": np.quantile(disc["depth"], [1 / 3, 2 / 3])}          # thresholds from discovery only
    cd, cv = make_cells(disc, cuts), make_cells(val, cuts)
    names = list(cd)
    Md = np.array([cd[k] for k in names], float)
    rd = disc["ret"].to_numpy()
    mean, tt, n = cell_stats(Md, rd)
    ok = n >= MIN_N
    order = [i for i in np.argsort(-np.abs(np.nan_to_num(tt))) if ok[i]]
    best = order[0]
    print(f"  Combinations searched: {ok.sum()} (each in both directions)")

    maxes = []
    for _ in range(N_PERM):
        _, tp, _ = cell_stats(Md, rng.permutation(rd))
        maxes.append(np.nanmax(np.abs(tp[ok])))
    p_luck = np.mean(np.array(maxes) >= abs(tt[best]))
    print(f"  Best discovery |t| = {abs(tt[best]):.2f}; chance alone produces a best |t| this high {p_luck:.0%} of the time "
          f"(typical best by chance: {np.median(maxes):.2f})")

    print("  Top 5 discovery combinations and how they did in validation:")
    for i in order[:5]:
        sign = np.sign(mean[i])
        rv = sign * val["ret"].to_numpy()[cv[names[i]]]
        tv = rv.mean() / (rv.std(ddof=1) / np.sqrt(len(rv))) if len(rv) > 2 else np.nan
        print(f"    {names[i]} ({'fade' if sign > 0 else 'follow'}): discovery n={int(n[i])}, "
              f"{sign * mean[i]:.2f} bps, t={abs(tt[i]):.2f} | validation n={len(rv)}, {rv.mean():.2f} bps, t={tv:.2f}")

    sign = np.sign(mean[best])
    rv = sign * val["ret"].to_numpy()[cv[names[best]]]
    tv = rv.mean() / (rv.std(ddof=1) / np.sqrt(len(rv)))
    print(f"  VERDICT on '{names[best]}' ({'fade' if sign > 0 else 'follow'}): validation n={len(rv)}, "
          f"{rv.mean():.2f} bps gross, net@1bp {rv.mean() - 1:.2f}, net@3bps {rv.mean() - 3:.2f}, t={tv:.2f} -> "
          f"{'PASS' if rv.mean() > 0 and tv > VAL_T else 'FAIL'}")