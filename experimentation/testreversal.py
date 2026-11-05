import pandas as pd
import numpy as np
from pathlib import Path

COST_BPS = 3.0          # round trip, in basis points
Z_THRESHOLD = 1.5
LOOKBACK = 20
# entry minute index (0 = the 9:30 bar) -> label
SLOTS = {0: "09:30", 30: "10:00", 60: "10:30", 330: "15:00", 360: "15:30"}

def load_days(sym):
    df = pd.concat(
        [pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
        ignore_index=True,
    ).sort_values("t")
    sizes = df.groupby("date")["t"].transform("size")
    df = df[sizes == 390]
    shape = (-1, 390)
    o, c, v, vw = (df[k].to_numpy().reshape(shape) for k in ["o", "c", "v", "vw"])
    dates = pd.to_datetime(df["date"].to_numpy()[::390])
    return o, c, v, vw, dates

def get_trades(sym):
    o, c, v, vw, dates = load_days(sym)
    prev_close = np.roll(c[:, 389], 1)
    cum_pv = np.cumsum(vw * v, axis=1)
    cum_v = np.cumsum(v, axis=1)
    out = []
    for e, label in SLOTS.items():
        if e == 0:
            move = o[:, 0] / prev_close - 1              # overnight gap
            above = np.zeros(len(dates), dtype=bool)
        else:
            move = c[:, e - 1] / o[:, e - 30] - 1        # 30 min before entry
            vwap = cum_pv[:, e - 1] / cum_v[:, e - 1]
            above = c[:, e - 1] > vwap
        sd = pd.Series(move).rolling(LOOKBACK).std().shift(1).to_numpy()
        z = move / sd
        strong = np.abs(z) >= Z_THRESHOLD                # NaN compares as False
        if e == 0:
            confirmed = np.zeros(len(dates), dtype=bool)  # no VWAP before the open
        else:
            confirmed = strong & (((move > 0) & above) | ((move < 0) & ~above))
        gross = -np.sign(move) * (c[:, e + 29] / o[:, e] - 1) * 1e4
        d = pd.DataFrame({"y": dates.year, "slot": label, "gross": gross,
                          "strong": strong, "confirmed": confirmed})
        out.append(d[d["strong"]])
    return pd.concat(out, ignore_index=True)

def summarize(g):
    n = len(g)
    if n < 30:
        return pd.Series(dict(n=n, gross_bps=np.nan, net_bps=np.nan, t_net=np.nan, hit=np.nan))
    net = g["gross"] - COST_BPS
    return pd.Series(dict(n=n, gross_bps=g["gross"].mean(), net_bps=net.mean(),
                          t_net=net.mean() / (net.std() / np.sqrt(n)), hit=(net > 0).mean()))

for sym in ["SPY", "QQQ"]:
    t = get_trades(sym)
    print(f"\n=== {sym} (cost {COST_BPS} bps round trip) ===")
    print("\nSignal only, by slot:")
    print(t.groupby("slot").apply(summarize).round(3))
    print("Signal only, pooled:")
    print(summarize(t).round(3).to_string())
    conf = t[t["confirmed"]]
    print("\nSignal + VWAP confirmed, by slot:")
    print(conf.groupby("slot").apply(summarize).round(3))
    print("PRIMARY: confirmed, pooled:")
    print(summarize(conf).round(3).to_string())
    print("\nConfirmed, by year (descriptive):")
    print(conf.groupby("y").apply(summarize).round(3))