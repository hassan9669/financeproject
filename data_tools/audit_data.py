import pandas as pd
import pandas_market_calendars as mcal
from pathlib import Path

nyse = mcal.get_calendar("NYSE")
rows = []

for sym in ["SPY", "QQQ"]:
    for y in range(2017, 2027):
        for m in range(1, 13):
            if (y, m) > (2026, 10):
                continue
            f = Path(f"data/raw/{sym}_{y}_{m:02d}.csv")
            if not f.exists() or f.stat().st_size == 0:
                rows.append(dict(sym=sym, y=y, m=m, status="MISSING_FILE"))
                continue

            df = pd.read_csv(f)
            df["t"] = pd.to_datetime(df["t"], utc=True)

            start = pd.Timestamp(y, m, 1)
            end = start + pd.offsets.MonthEnd(0)
            sched = nyse.schedule(start, end)
            mask = pd.Series(False, index=df.index)
            expected = 0
            for _, s in sched.iterrows():
                mask |= (df["t"] >= s["market_open"]) & (df["t"] < s["market_close"])
                expected += int((s["market_close"] - s["market_open"]).total_seconds() // 60)

            reg = df[mask].sort_values("t")
            ret = reg["c"].pct_change().abs()
            rows.append(dict(
                sym=sym, y=y, m=m, status="OK",
                raw=len(df), regular=len(reg), expected=expected,
                coverage=round(len(reg) / expected, 4) if expected else None,
                dupes=int(reg["t"].duplicated().sum()),
                bad_ohlc=int(((reg["l"] > reg[["o", "c"]].min(axis=1)) |
                              (reg["h"] < reg[["o", "c"]].max(axis=1))).sum()),
                nonpos=int((reg[["o", "h", "l", "c"]] <= 0).any(axis=1).sum()),
                zero_vol=int((reg["v"] == 0).sum()),
                max_1min_move=round(ret.max(), 4) if len(ret) > 1 else None,
                moves_over_2pct=int((ret > 0.02).sum()),
                median_n=float(reg["n"].median()),
                pct_thin=round(float((reg["n"] < 5).mean()), 4),
                vw_outside_hl=int(((reg["vw"] > reg["h"]) | (reg["vw"] < reg["l"])).sum()),
            ))

out = pd.DataFrame(rows)
out.to_csv("audit_report.csv", index=False)

print(out["status"].value_counts())

print("\nWorst coverage:")
print(out.sort_values("coverage").head(10)[["sym", "y", "m", "coverage"]])

print("\nIntegrity problems:")
print(out[(out.dupes > 0) | (out.bad_ohlc > 0) | (out.nonpos > 0) | (out.vw_outside_hl > 0)])

print("\nBiggest 1-min moves:")
print(out.sort_values("max_1min_move", ascending=False).head(10)[["sym", "y", "m", "max_1min_move"]])

print("\nFeed thickness by year (median trades per minute, share of thin bars):")
ok = out[out["status"] == "OK"]
print(ok.groupby(["sym", "y"])[["median_n", "pct_thin", "coverage"]].mean().round(3))