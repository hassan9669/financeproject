import pandas as pd
import numpy as np
from pathlib import Path

def study(sym):
    df = pd.concat(
        [pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
        ignore_index=True,
    ).sort_values("t")

    # keep only full 390-minute sessions (drops early closes and any gappy day)
    sizes = df.groupby("date")["t"].transform("size")
    df = df[sizes == 390]
    o = df["o"].to_numpy().reshape(-1, 390)
    c = df["c"].to_numpy().reshape(-1, 390)
    dates = pd.to_datetime(df["date"].to_numpy()[::390])

    prev_close = np.roll(c[:, 389], 1)        # previous day's final close
    r_first = c[:, 29] / prev_close - 1       # prev close -> 9:59 close
    r_first[0] = np.nan                       # no previous day for the first row
    r_last = c[:, 389] / o[:, 360] - 1    # 15:30 open -> 15:59 close
    d = pd.DataFrame({"y": dates.year, "x": r_first, "r": r_last})
    d = d.dropna()
    d["pnl_bps"] = np.sign(d["x"]) * d["r"] * 1e4

    def summarize(g):
        n = len(g)
        corr = g["x"].corr(g["r"])
        t_corr = corr * np.sqrt((n - 2) / (1 - corr**2))
        mean = g["pnl_bps"].mean()
        t_mean = mean / (g["pnl_bps"].std() / np.sqrt(n))
        return pd.Series(dict(n=n, corr=corr, t_corr=t_corr,
                              mean_bps=mean, t_mean=t_mean,
                              hit=(g["pnl_bps"] > 0).mean()))

    by_year = d.groupby("y").apply(summarize)
    pooled = summarize(d)
    print(f"\n=== {sym} ===")
    print(by_year.round(3))
    print("\nPooled:")
    print(pooled.round(3))

for s in ["SPY", "QQQ"]:
    study(s)