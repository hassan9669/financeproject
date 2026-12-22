"""Do the stock page's odds mean what they say? The page turns a stock's last 250 forecasts into the chance of closing
beyond a price: the share of days whose move, measured in expected moves, was at least that far, halved for direction.

Sample: 160 stocks drawn at random (seed 0) from those with a price on every session from 2016 to 30 June 2025 and an
average of $5m traded a day. The model is fitted on the first 300 sessions only, then replayed day by day exactly as
backend/vol/record.py does. Every day from the 251st on, the odds for nine distances are compared with what happened next.

    python -m research.volatility.odds_calibration
"""

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backend.vol.record import replay
from research.program import data

N, BACK = 160, 250
FAR = np.array([0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0])  # distance in expected moves
BINS = [0.0, 0.01, 0.02, 0.05, 0.10, 0.20, 0.30, 0.40, 0.50]


def one(prices: pd.DataFrame) -> pd.DataFrame:
    x = pd.DataFrame(replay(prices, window=len(prices)))
    u = (x["r"] / x["h68"]).to_numpy()
    out = []
    for i in range(BACK, len(u)):
        p = (np.abs(u[i - BACK : i])[:, None] >= FAR).mean(0) / 2
        out += [(x["d"][i], q, (a + b) / 2) for q, a, b in zip(p, u[i] >= FAR, u[i] <= -FAR, strict=True)]
    return pd.DataFrame(out, columns=["d", "p", "hit"])


def sample() -> list[pd.DataFrame]:
    px = data.read_parquet(["stock_daily.parquet"], "t", columns=["t", "o", "h", "l", "c", "dv", "instrument"])
    data.assert_clean(px["t"])
    g = px.groupby("instrument").agg(n=("c", "size"), dv=("dv", "mean"))
    names = g[(g["n"] == g["n"].max()) & (g["dv"] > 5e6)].index.to_series().sample(N, random_state=0)
    px = px[px["instrument"].isin(names)].rename(columns={"o": "Open", "h": "High", "l": "Low", "c": "Close"})
    return [x.set_index(x["t"].dt.normalize()).sort_index()[["Open", "High", "Low", "Close"]]
            for _, x in px.groupby("instrument")]  # fmt: skip


def main():
    with ProcessPoolExecutor(4) as pool:
        df = pd.concat(pool.map(one, sample(), chunksize=8), ignore_index=True)
    df["d"] = pd.to_datetime(df["d"])
    df["bin"] = pd.cut(df["p"], BINS, include_lowest=True)
    for name, (a, b) in data.PERIODS.items():
        x = df[df["d"].between(a, b)]
        t = x.groupby("bin", observed=True).agg(said=("p", "mean"), happened=("hit", "mean"), n=("p", "size"))
        print(f"\n{name}, {x['d'].min().date()} to {x['d'].max().date()}")
        print((t.assign(said=t["said"] * 100, happened=t["happened"] * 100)).round(1).to_string())


if __name__ == "__main__":
    main()
