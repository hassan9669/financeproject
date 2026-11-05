import pandas as pd
import numpy as np
from pathlib import Path
from scipy import stats

def load_days(sym):
    df = pd.concat(
        [pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
        ignore_index=True,
    ).sort_values("t")
    sizes = df.groupby("date")["t"].transform("size")
    df = df[sizes == 390]
    o = df["o"].to_numpy().reshape(-1, 390)
    c = df["c"].to_numpy().reshape(-1, 390)
    v = df["v"].to_numpy().reshape(-1, 390)
    dates = pd.to_datetime(df["date"].to_numpy()[::390])
    return o, c, v, dates

def build_features(o, c, v):
    prev_close = np.roll(c[:, 389], 1)
    day_ret = c[:, 389] / prev_close - 1
    lr = np.diff(np.log(c), axis=1)              # 1-minute log returns within each day
    rv = np.sqrt((lr ** 2).sum(axis=1))          # realized volatility per day
    vol30 = v[:, :30].sum(axis=1)
    vol30_avg = pd.Series(vol30).rolling(20).mean().shift(1).to_numpy()  # excludes today

    feats = {
        "gao_prevclose_to_0959": c[:, 29] / prev_close - 1,
        "overnight_gap": o[:, 0] / prev_close - 1,
        "first30_intraday": c[:, 29] / o[:, 0] - 1,
        "midday_0959_to_1529": c[:, 359] / c[:, 29] - 1,
        "prior_day_return": np.roll(day_ret, 1),
        "prior_day_rv": np.roll(rv, 1),
        "first30_rel_volume": vol30 / vol30_avg,
    }
    target = c[:, 389] / o[:, 360] - 1           # 15:30 open to 15:59 close
    return feats, target

def heterogeneity(d):
    """Cochran's Q on Fisher-z yearly correlations."""
    z, w = [], []
    for y, g in d.groupby("y"):
        if len(g) < 30:
            continue
        z.append(np.arctanh(g["x"].corr(g["r"], method="spearman")))
        w.append(len(g) - 3)
    z, w = np.array(z), np.array(w)
    zbar = (w * z).sum() / w.sum()
    Q = (w * (z - zbar) ** 2).sum()
    df_ = len(z) - 1
    return Q, df_, 1 - stats.chi2.cdf(Q, df_)

results, yearly = [], {}
for sym in ["SPY", "QQQ"]:
    o, c, v, dates = load_days(sym)
    feats, target = build_features(o, c, v)
    for name, x in feats.items():
        d = pd.DataFrame({"y": dates.year, "x": x, "r": target}).iloc[2:]
        d = d.replace([np.inf, -np.inf], np.nan).dropna()
        Q, df_, p = heterogeneity(d)
        results.append(dict(sym=sym, feature=name, n=len(d),
                            pooled_corr=d["x"].corr(d["r"], method="spearman"), Q=Q, df=df_, p_het=p))
        yearly[(sym, name)] = d.groupby("y")[["x", "r"]].apply(lambda g: g["x"].corr(g["r"]))

res = pd.DataFrame(results)
threshold = 0.05 / len(res)
res["varies"] = res["p_het"] < threshold
print(res.round(4).to_string(index=False))
print(f"\nBonferroni threshold for {len(res)} tests: {threshold:.4f}")
print("\nCorrelation by year:")
print(pd.DataFrame(yearly).T.round(3).to_string())
res.to_csv("screen_results.csv", index=False)