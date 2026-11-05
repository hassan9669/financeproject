import pandas as pd
import numpy as np
from pathlib import Path

COST_BPS = 3.0
LOOKBACK = 20
SLOTS = {0: "09:30", 30: "10:00", 60: "10:30", 330: "15:00", 360: "15:30"}
Z_LEVELS = [1.0, 1.5, 2.0]
HOLDS = [10, 20, 30]
DIRECTIONS = {"fade": -1, "follow": 1}
FIRST_TEST_YEAR = 2020
MIN_TRAIN_TRADES = 100

def load_days(sym):
    df = pd.concat(
        [pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
        ignore_index=True,
    ).sort_values("t")
    sizes = df.groupby("date")["t"].transform("size")
    df = df[sizes == 390]
    o = df["o"].to_numpy().reshape(-1, 390)
    c = df["c"].to_numpy().reshape(-1, 390)
    dates = pd.to_datetime(df["date"].to_numpy()[::390])
    return o, c, dates

def build_trades(sym):
    o, c, dates = load_days(sym)
    years = np.asarray(dates.year)
    prev_close = np.roll(c[:, 389], 1)
    parts = []
    for e, label in SLOTS.items():
        if e == 0:
            move = o[:, 0] / prev_close - 1          # overnight gap
            move[0] = np.nan                          # first row has no previous day
        else:
            move = c[:, e - 1] / o[:, e - 30] - 1     # 30 minutes before entry
        sd = pd.Series(move).rolling(LOOKBACK).std().shift(1).to_numpy()
        z = move / sd
        for hold in HOLDS:
            raw = (c[:, e + hold - 1] / o[:, e] - 1) * 1e4
            for zl in Z_LEVELS:
                fire = np.abs(z) >= zl                # NaN compares as False
                for dname, dsign in DIRECTIONS.items():
                    net = dsign * np.sign(move) * raw - COST_BPS
                    parts.append(pd.DataFrame({
                        "cfg": f"{label}|z{zl}|h{hold}|{dname}",
                        "year": years[fire],
                        "net": net[fire],
                    }))
    return pd.concat(parts, ignore_index=True)

def tstat(x):
    x = np.asarray(x, dtype=float)
    if len(x) < 2 or x.std() == 0:
        return np.nan
    return x.mean() / (x.std() / np.sqrt(len(x)))

def walk_forward(sym):
    trades = build_trades(sym)
    print(f"\n=== {sym}: {trades['cfg'].nunique()} configs tried, cost {COST_BPS} bps ===")
    test_years = sorted(y for y in trades["year"].unique() if y >= FIRST_TEST_YEAR)
    rows, stitched = [], []
    for ty in test_years:
        train = trades[trades["year"] < ty]
        g = train.groupby("cfg")["net"].agg(["count", "mean", "std"])
        g = g[g["count"] >= MIN_TRAIN_TRADES]
        g["t"] = g["mean"] / (g["std"] / np.sqrt(g["count"]))
        best = g["t"].idxmax()
        test_all = trades[trades["year"] == ty]
        test = test_all[test_all["cfg"] == best]["net"]
        stitched.append(test)
        rows.append(dict(
            test_year=ty, chosen=best,
            train_n=int(g.loc[best, "count"]), train_net=g.loc[best, "mean"], train_t=g.loc[best, "t"],
            test_n=len(test), test_net=test.mean() if len(test) else np.nan,
            no_selection_net=test_all.groupby("cfg")["net"].mean().mean(),
        ))
    res = pd.DataFrame(rows)
    print(res.round(2).to_string(index=False))

    all_test = pd.concat(stitched)
    pos_years = int((res["test_net"] > 0).sum())
    pooled_t = tstat(all_test)
    print(f"\nStitched test trades: n={len(all_test)}, "
          f"net {all_test.mean():.2f} bps, gross {all_test.mean() + COST_BPS:.2f} bps, t={pooled_t:.2f}")
    print(f"Test years with net > 0: {pos_years} of {len(res)}")
    print(f"Average of all configs, no selection: {res['no_selection_net'].mean():.2f} bps")
    passed = pos_years >= 5 and pooled_t > 2.5
    print(f"PRE-REGISTERED CRITERIA (>=5 of 7 years net positive AND pooled t > 2.5): "
          f"{'PASS' if passed else 'FAIL'}")

for s in ["SPY", "QQQ"]:
    walk_forward(s)