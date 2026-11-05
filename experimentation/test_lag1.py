import pandas as pd
import numpy as np
import pandas_market_calendars as mcal
from pathlib import Path

nyse = mcal.get_calendar("NYSE")
for sym in ["SPY", "QQQ"]:
    df = pd.concat([pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
                   ignore_index=True).sort_values("t")
    df = df[df.groupby("date")["t"].transform("size") == 390]
    c = df["c"].to_numpy().reshape(-1, 390)[:, 389]
    dates = pd.to_datetime(df["date"].to_numpy()[::390])
    valid = nyse.valid_days(dates.min(), dates.max()).tz_localize(None)
    consec = np.r_[False, np.diff(valid.get_indexer(dates)) == 1]
    r = pd.Series(c, index=dates).pct_change().where(consec)   # only returns between consecutive sessions
    p = pd.DataFrame({"r0": r, "r1": r.shift(-1)}).dropna()
    p["fade"] = -np.sign(p["r0"]) * p["r1"] * 1e4
    print(f"\n=== {sym} ===")
    by = p.groupby(p.index.year).apply(lambda g: pd.Series(
        {"n": len(g), "rho1": g["r0"].corr(g["r1"]), "rho1_rank": g["r0"].corr(g["r1"], method="spearman"),
         "fade_bps": g["fade"].mean()}))
    print(by.round(3).to_string())
    for label, g in [("2017 on", p), ("2020 on", p[p.index >= "2020-01-01"])]:
        rho = g["r0"].corr(g["r1"])
        print(f"{label}: n={len(g)}, rho1={rho:.3f}, t={rho * np.sqrt(len(g)):.2f}, "
              f"rank rho={g['r0'].corr(g['r1'], method='spearman'):.3f}, fade gross {g['fade'].mean():.2f} bps")