"""Can a gradient-boosted model find ANY short-horizon edge in 28 intraday features (SPY/QQQ, 5-minute bars)?

Walk-forward by year from 2020, day-block bootstrap for the correlation CI, shuffled-target and planted-signal
controls, Bonferroni across 3 horizons x 2 symbols. Pre-registered pass rule printed per test.
"""
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from research.common import SYMBOLS, load_minutes, load_vix

warnings.filterwarnings("ignore", category=RuntimeWarning)

K = list(range(5, 66, 6))                # decision at the close of 5-minute bar k: 10:00, 10:30, ..., 15:00
HORIZONS = {15: 3, 30: 6, 60: 12}        # minutes -> number of 5-minute bars
FIRST_TEST_YEAR = 2020
N_BOOT, N_SHUF = 2000, 5
ALPHA = 0.05 / 6                         # 3 horizons x 2 symbols
rng = np.random.default_rng(0)


def build(sym, vix):
    mb = load_minutes(sym)
    b = mb.bars(5)
    n = len(mb.dates)
    O, C, H, L, V = b.O, b.C, b.H, b.L, b.V
    dates = mb.dates.astype("datetime64[ns]")
    ones = np.ones((1, 78))
    days = lambda a: a.reshape(n, 78)
    cf, hf, lf = C.reshape(-1), H.reshape(-1), L.reshape(-1)
    lr = np.log(cf)
    ema = lambda x, s: pd.Series(x).ewm(span=s, adjust=False).mean().to_numpy()
    F = {}
    for N in (1, 3, 6, 12, 36, 78):                                    # returns over the last N five-minute bars
        F[f"ret_{N}"] = days(lr - np.r_[np.full(N, np.nan), lr[:-N]])
    F["ret_day"] = np.log(C / O[:, [0]])
    prevC = np.r_[np.nan, C[:-1, 77]]
    F["gap"] = np.log(O[:, 0] / prevC)[:, None] * ones
    F["ret_prev_day"] = np.log(prevC / np.r_[np.nan, prevC[:-1]])[:, None] * ones
    F["ret_prev_5d"] = np.log(prevC / np.r_[np.full(5, np.nan), prevC[:-5]])[:, None] * ones
    F["dist_ema21"] = days(lr - np.log(ema(cf, 21)))
    F["dist_ema200"] = days(lr - np.log(ema(cf, 200)))
    d = pd.Series(cf).diff()
    g = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    ls = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    F["rsi14"] = days((100 - 100 / (1 + g / ls)).to_numpy())
    macd = ema(cf, 12) - ema(cf, 26)
    F["macd_hist"] = days((macd - ema(macd, 9)) / cf * 1e4)
    lo14, hi14 = pd.Series(lf).rolling(14).min(), pd.Series(hf).rolling(14).max()
    F["stoch_k"] = days((100 * (pd.Series(cf) - lo14) / (hi14 - lo14)).to_numpy())
    r1 = np.r_[np.nan, np.diff(lr)]
    F["rv_12"] = days(np.sqrt(pd.Series(r1 ** 2).rolling(12).mean().to_numpy()) * 1e4)
    F["rv_78"] = days(np.sqrt(pd.Series(r1 ** 2).rolling(78).mean().to_numpy()) * 1e4)
    F["rv_ratio"] = F["rv_12"] / F["rv_78"]
    pc = np.r_[np.nan, cf[:-1]]
    tr = np.maximum.reduce([hf - lf, np.abs(hf - pc), np.abs(lf - pc)])
    F["atr_bps"] = days(pd.Series(tr).ewm(alpha=1 / 14, adjust=False).mean().to_numpy() / cf * 1e4)
    hi_so, lo_so = np.maximum.accumulate(H, axis=1), np.minimum.accumulate(L, axis=1)
    F["day_range"] = (hi_so - lo_so) / O[:, [0]] * 1e4
    F["pos_in_range"] = (C - lo_so) / np.maximum(hi_so - lo_so, 1e-9)
    vwap = np.cumsum((H + L + C) / 3 * V, 1) / np.cumsum(V, 1)
    F["dist_vwap"] = np.log(C / vwap) * 1e4
    cumV = np.cumsum(V, 1)
    F["vol_cum_ratio"] = cumV / pd.DataFrame(cumV).rolling(20).mean().shift(1).to_numpy()
    s6 = pd.Series(V.reshape(-1)).rolling(6).sum().to_numpy().reshape(n, 78)
    F["vol_6_ratio"] = s6 / pd.DataFrame(s6).rolling(20).mean().shift(1).to_numpy()
    F["bar"] = np.tile(np.arange(78), (n, 1)).astype(float)
    F["weekday"] = np.tile(dates.dayofweek.to_numpy()[:, None], (1, 78)).astype(float)
    m = pd.merge_asof(pd.DataFrame({"date": dates}), vix, on="date", allow_exact_matches=False)   # prior day's VIX
    F["vix_prev"] = m["vix"].to_numpy()[:, None] * ones
    F["vix_chg5"] = (m["vix"] / m["vix5"] - 1).to_numpy()[:, None] * ones

    names = list(F)
    X = np.stack([F[nm][:, K] for nm in names], axis=2).reshape(-1, len(names))
    Y = {mins: np.stack([(C[:, k + hb] / O[:, k + 1] - 1) * 1e4 for k in K], axis=1).reshape(-1)
         for mins, hb in HORIZONS.items()}                    # buy the open after the decision, sell hb bars later
    day = np.repeat(np.arange(n), len(K))
    yr = np.repeat(np.asarray(dates.year), len(K))
    ok = np.isfinite(X).all(1) & (day >= 6)
    return dict(X=X[ok], Y={m_: y[ok] for m_, y in Y.items()}, day=day[ok], yr=yr[ok], names=names)


def make_model(kind):
    if kind == "gbm":
        return HistGradientBoostingRegressor(max_depth=3, learning_rate=0.03, max_iter=150, min_samples_leaf=200,
                                             l2_regularization=10.0, early_stopping=False, random_state=0)
    return make_pipeline(StandardScaler(), Ridge(alpha=1000.0))


def run(D, y, kind="gbm"):
    pred, models = np.full(len(y), np.nan), {}
    for ty in range(FIRST_TEST_YEAR, D["yr"].max() + 1):
        tr, te = D["yr"] < ty, D["yr"] == ty
        if te.sum() < 500:
            continue
        lo, hi = np.percentile(y[tr], [1, 99])
        mdl = make_model(kind).fit(D["X"][tr], np.clip(y[tr], lo, hi))
        pred[te], models[ty] = mdl.predict(D["X"][te]), mdl
    return pred, models


def boot_corr(p, y, day):
    ok = np.isfinite(p)
    p, y, day = p[ok], y[ok], day[ok]
    ud, inv = np.unique(day, return_inverse=True)
    S = np.stack([np.bincount(inv, weights=a) for a in [np.ones_like(p), p, y, p * p, y * y, p * y]], axis=1)
    cf = lambda N, sp, sy, spp, syy, spy: (spy - sp * sy / N) / np.sqrt(np.maximum((spp - sp ** 2 / N) * (syy - sy ** 2 / N), 1e-12))
    obs = cf(*S.sum(0))
    W = rng.multinomial(len(ud), np.ones(len(ud)) / len(ud), size=N_BOOT)       # resample whole days
    bs = cf(*(W @ S).T)
    return obs, np.percentile(bs, [2.5, 97.5]), np.mean(bs <= 0)


def year_corrs(p, y, yr):
    out = []
    for t in np.unique(yr[np.isfinite(p)]):
        mk = (yr == t) & np.isfinite(p)
        c = np.corrcoef(p[mk], y[mk])[0, 1]
        out.append(0.0 if np.isnan(c) else c)
    return np.array(out)


def shuffled(y, yr):
    ys = y.copy()
    for t in np.unique(yr):
        idx = np.where(yr == t)[0]
        ys[idx] = rng.permutation(y[idx])
    return ys


def main():
    vix = load_vix().assign(vix5=lambda x: x["vix"].shift(5))

    for sym in SYMBOLS:
        D = build(sym, vix)
        names = D["names"]
        print(f"\n{'=' * 20} {sym}: {len(D['yr'])} rows, {len(names)} features, test years {FIRST_TEST_YEAR}-{D['yr'].max()} {'=' * 20}")
        models30, y30 = None, None
        for mins in HORIZONS:
            y = D["Y"][mins]
            pg, models = run(D, y, "gbm")
            pr, _ = run(D, y, "ridge")
            te = np.isfinite(pg)
            obs, ci, pval = boot_corr(pg, y, D["day"])
            yc = year_corrs(pg, y, D["yr"])
            rc = np.corrcoef(pr[te], y[te])[0, 1]
            dec = pd.Series(y[te]).groupby(pd.qcut(pg[te], 10, labels=False, duplicates="drop")).mean()
            edge = 1.75 * obs * np.std(y[te])
            ok = obs > 0 and pval < ALPHA and (yc > 0).sum() >= 5
            print(f"\n  {mins}-minute horizon: GBM out-of-sample correlation {obs:.4f} (95% CI {ci[0]:.4f} to {ci[1]:.4f}), "
                  f"one-sided p={pval:.4f} | Ridge baseline {rc:.4f}")
            print(f"    positive in {(yc > 0).sum()} of {len(yc)} test years: {np.round(yc, 3)}")
            print(f"    mean outcome by predicted decile (bps), lowest to highest: {np.round(dec.to_numpy(), 2)}; "
                  f"spread {dec.iloc[-1] - dec.iloc[0]:.2f}")
            print(f"    implied top-decile edge (rough): {edge:.2f} bps vs the target's std {np.std(y[te]):.1f} bps")
            print(f"    PRE-REGISTERED (corr > 0, p < {ALPHA:.4f}, positive in 5+ years): {'PASS' if ok else 'FAIL'}")
            if mins == 30:
                models30, y30 = models, y

        print("\n  CONTROLS at the 30-minute horizon")
        sh = []
        for _ in range(N_SHUF):
            ps, _ = run(D, shuffled(y30, D["yr"]), "gbm")
            sh.append(np.corrcoef(ps[np.isfinite(ps)], y30[np.isfinite(ps)])[0, 1])
        print(f"    shuffled-target runs (the null, should hover around 0): {np.round(sh, 4)}")
        i6 = names.index("ret_6")
        planted = y30 + 0.5 * (D["X"][:, i6] - D["X"][:, i6].mean()) / D["X"][:, i6].std()
        pp, _ = run(D, planted, "gbm")
        po, pci, pp_ = boot_corr(pp, planted, D["day"])
        print(f"    planted faint signal (0.5 bps per std of 30-minute momentum): corr {po:.4f} (CI {pci[0]:.4f} to {pci[1]:.4f}), "
              f"p={pp_:.4f} -> the pipeline {'CAN' if pp_ < ALPHA else 'CANNOT'} detect an effect that small")

        drops = np.zeros(len(names))
        for ty, mdl in models30.items():
            te_ = D["yr"] == ty
            Xte, yte = D["X"][te_], y30[te_]
            b = np.corrcoef(mdl.predict(Xte), yte)[0, 1]
            for j in range(len(names)):
                Xp = Xte.copy()
                Xp[:, j] = rng.permutation(Xp[:, j])
                drops[j] += b - np.corrcoef(mdl.predict(Xp), yte)[0, 1]
        drops /= len(models30)
        top = np.argsort(-drops)[:8]
        print("    permutation importance, 30-minute model (average drop in correlation when the feature is scrambled; "
              "candidates only, not conclusions):")
        for j in top:
            print(f"      {names[j]:14s} {drops[j] * 1000:6.2f} (x0.001)")

if __name__ == "__main__":
    main()
