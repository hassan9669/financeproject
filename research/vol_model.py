import numpy as np
import pandas as pd
import statsmodels.api as sm
from arch import arch_model
from sklearn.linear_model import LogisticRegression
from pathlib import Path

START_OOS = "2019-01-01"   # first two years are training only
REFIT = 21                 # refit models about monthly

def daily(sym):
    df = pd.concat([pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
                   ignore_index=True).sort_values("t")
    df = df[df.groupby("date")["t"].transform("size") == 390]
    o, h, l, c = (df[k].to_numpy().reshape(-1, 390) for k in "ohlc")
    pc = np.roll(c[:, 389], 1)
    ron = np.log(o[:, 0] / pc)                                      # overnight return
    path = np.concatenate([o[:, :1], c[:, 4::5]], 1)
    rv = ron ** 2 + (np.diff(np.log(path), axis=1) ** 2).sum(1)    # "true" variance from 5-minute returns
    O, H, L, C = o[:, 0], h.max(1), l.min(1), c[:, 389]
    gk = ron ** 2 + 0.5 * np.log(H / L) ** 2 - (2 * np.log(2) - 1) * np.log(C / O) ** 2   # from daily OHLC only
    d = pd.DataFrame({"rv": rv, "gk": gk, "ret": np.log(C / pc)},
                     index=pd.to_datetime(df["date"].to_numpy()[::390]))
    return d.iloc[1:]

def forecasts(d):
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
        tr = X.iloc[:s].dropna()                                    # only data before the block
        m = sm.OLS(lg.loc[tr.index], sm.add_constant(tr)).fit()
        har.iloc[s:e] = np.exp(m.predict(sm.add_constant(X.iloc[s:e], has_constant="add")) + 0.5 * m.mse_resid)
        res = arch_model(r.iloc[:s], vol="GARCH", p=1, q=1, dist="t").fit(disp="off")
        fixed = arch_model(r.iloc[:e], vol="GARCH", p=1, q=1, dist="t").fix(res.params)
        v = fixed.forecast(start=s - 1, horizon=1, reindex=False).variance["h.1"].to_numpy()
        gar.iloc[s:e] = v[:e - s] / 1e4                             # forecast made at s-1 is for day s
    f["har_gk"], f["garch"] = har, gar
    return f

def hac_t(x):
    m = sm.OLS(np.asarray(x), np.ones(len(x))).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
    return m.tvalues[0]

for sym in ["SPY", "QQQ"]:
    d = daily(sym)
    f = forecasts(d)
    oos = (d.index >= START_OOS) & f.notna().all(1) & (d["rv"] > 0)
    rv, ret = d.loc[oos, "rv"], d.loc[oos, "ret"]
    print(f"\n{'=' * 14} {sym}: {oos.sum()} out-of-sample days from {START_OOS} {'=' * 14}")
    loss = {}
    for name in f:
        fc = f.loc[oos, name]
        loss[name] = rv / fc - np.log(rv / fc) - 1
        sd = np.sqrt(fc)
        print(f"  {name:7s}: QLIKE {loss[name].mean():.4f} | inside 1 sd {np.mean(np.abs(ret) <= sd):.0%} "
              f"(68% expected) | inside 1.96 sd {np.mean(np.abs(ret) <= 1.96 * sd):.0%} (95% expected)")
    for name in ["ewma", "har_gk", "garch"]:
        diff = loss[name] - loss["hist20"]
        t = hac_t(diff)
        print(f"  {name} vs 20-day baseline: loss difference {diff.mean():+.4f}, DM t={t:.2f} -> "
              f"{'BEATS BASELINE' if t < -2 else 'no reliable improvement'}")

    lags = pd.concat({f"r{i}": d["ret"].shift(i) for i in range(1, 6)}, axis=1)
    y = (d["ret"] > 0).astype(int)
    pred = pd.Series(np.nan, index=d.index)
    for yr in range(2019, d.index.year.max() + 1):
        ok = lags.notna().all(1)
        tr, te = ok & (d.index < f"{yr}-01-01"), ok & (d.index.year == yr)
        if te.any():
            pred[te] = LogisticRegression().fit(lags[tr], y[tr]).predict(lags[te])
    m = pred.notna() & (d.index >= START_OOS)
    print(f"  Direction check: model accuracy {np.mean(pred[m] == y[m]):.1%}, "
          f"'always up' accuracy {y[m].mean():.1%}, model said 'up' on {pred[m].mean():.0%} of days")