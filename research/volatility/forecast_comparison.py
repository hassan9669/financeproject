"""Which daily variance forecast is best for SPY/QQQ? 20-day history vs EWMA vs HAR on Garman-Klass vs GARCH(1,1)-t.

Truth is 5-minute realized variance (plus the overnight gap). Loss is QLIKE; comparisons use a Diebold-Mariano
test with HAC errors against the 20-day baseline. Forecasts are walk-forward (refit monthly on data before each
block); 2017-2018 is the first training window, so scoring starts in 2019.
"""
import numpy as np
import pandas as pd
import statsmodels.api as sm
from arch import arch_model

from research.common import GK_K, SYMBOLS, T_CRIT, VALIDATION, hac_tstat, load_minutes

START_OOS = "2019-01-01"
REFIT = 21
PERIODS = {"discovery": (2019, 2021), "validation": VALIDATION}     # verdict comes from validation only


def daily(sym: str) -> pd.DataFrame:
    m = load_minutes(sym)
    o, h, l, c = m.o, m.h, m.l, m.c
    pc = np.roll(c[:, 389], 1)
    ron = np.log(o[:, 0] / pc)                                             # overnight return
    path = np.concatenate([o[:, :1], c[:, 4::5]], 1)
    rv = ron ** 2 + (np.diff(np.log(path), axis=1) ** 2).sum(1)           # "true" variance from 5-minute returns
    O, H, L, C = o[:, 0], h.max(1), l.min(1), c[:, 389]
    gk = ron ** 2 + 0.5 * np.log(H / L) ** 2 - GK_K * np.log(C / O) ** 2  # from daily OHLC only
    return pd.DataFrame({"rv": rv, "gk": gk, "ret": np.log(C / pc)}, index=m.dates).iloc[1:]


def forecasts(d: pd.DataFrame) -> pd.DataFrame:
    f = pd.DataFrame(index=d.index)
    r2 = d["ret"] ** 2
    f["hist20"] = r2.rolling(20).mean().shift(1)
    f["ewma"] = r2.ewm(alpha=0.06, adjust=False).mean().shift(1)

    lg = np.log(d["gk"].clip(lower=1e-10))
    X = pd.DataFrame({"d": lg, "w": lg.rolling(5).mean(), "m": lg.rolling(22).mean()}).shift(1)
    start = int(np.searchsorted(d.index, pd.Timestamp(START_OOS)))
    har, gar = pd.Series(np.nan, index=d.index), pd.Series(np.nan, index=d.index)
    r = d["ret"] * 100
    for s in range(start, len(d), REFIT):
        e = min(s + REFIT, len(d))
        tr = X.iloc[:s].dropna()                                           # only data before the block
        m = sm.OLS(lg.loc[tr.index], sm.add_constant(tr)).fit()
        har.iloc[s:e] = np.exp(m.predict(sm.add_constant(X.iloc[s:e], has_constant="add")) + 0.5 * m.mse_resid)
        res = arch_model(r.iloc[:s], vol="GARCH", p=1, q=1, dist="t").fit(disp="off")
        fixed = arch_model(r.iloc[:e], vol="GARCH", p=1, q=1, dist="t").fix(res.params)
        v = fixed.forecast(start=s - 1, horizon=1, reindex=False).variance["h.1"].to_numpy()
        gar.iloc[s:e] = v[:e - s] / 1e4                                    # forecast made at s-1 is for day s
    f["har_gk"], f["garch"] = har, gar
    return f


def evaluate(label: str, d: pd.DataFrame, f: pd.DataFrame, years: tuple[int, int]) -> None:
    in_p = (d.index.year >= years[0]) & (d.index.year <= years[1])
    oos = in_p & f.notna().all(axis=1) & (d["rv"] > 0)
    rv, ret = d.loc[oos, "rv"], d.loc[oos, "ret"]
    print(f"\n  --- {label} {years[0]}-{years[1]}: {oos.sum()} days ---")
    loss = {}
    for name in f:
        fc = f.loc[oos, name]
        loss[name] = rv / fc - np.log(rv / fc) - 1
        sd = np.sqrt(fc)
        print(f"  {name:7s}: QLIKE {loss[name].mean():.4f} | inside 1 sd {np.mean(np.abs(ret) <= sd):.0%} "
              f"(68% expected) | inside 1.96 sd {np.mean(np.abs(ret) <= 1.96 * sd):.0%} (95% expected)")
    for name in ["ewma", "har_gk", "garch"]:
        diff = loss[name] - loss["hist20"]
        t = hac_tstat(diff)
        print(f"  {name} vs 20-day baseline: loss difference {diff.mean():+.4f}, DM t={t:.2f} -> "
              f"{'BEATS BASELINE' if t < -T_CRIT else 'no reliable improvement'}")


if __name__ == "__main__":
    for sym in SYMBOLS:
        d = daily(sym)
        f = forecasts(d)
        print(f"\n{'=' * 20} {sym} (|t| > {T_CRIT:g} required) {'=' * 20}")
        for label, years in PERIODS.items():
            evaluate(label, d, f, years)
