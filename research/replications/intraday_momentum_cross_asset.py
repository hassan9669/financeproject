"""Replication: market intraday momentum "everywhere" (Gao, Han, Li & Zhou 2018; the multi-asset futures follow-up
covering bonds, currencies and commodities). The return from the previous close to 15:30 (rest of day) predicts
the last half hour, 15:30-16:00.

No free intraday futures data, so liquid ETFs stand in for the futures: TLT and IEF (Treasury futures), GLD (gold),
USO (crude), UUP (dollar index). SPY is included as the reference market already tested in this repo. Caveat: the
ETFs trade the NYSE session, while gold and crude futures settle earlier in the afternoon.

Pre-registered: trade sign(rest of day) over the last half hour, 3 bps round trip. Discovery 2017-2021,
validation 2022-2026. PASS if discovery net > 0 and validation net > 0 with t > 3.0. Also the HAC slope.

    python -m research.replications.intraday_momentum_cross_asset
"""
import os
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import statsmodels.api as sm
from dotenv import load_dotenv

from research.common import NYSE, T_CRIT, tstat, verdict

SYMBOLS = ["TLT", "IEF", "GLD", "USO", "UUP", "SPY"]
CACHE = Path("research/.cache/alpaca_30min.parquet")
COST = 3e-4
VALID_START = pd.Timestamp("2022-01-01")


def fetch():
    if CACHE.exists():
        return pd.read_parquet(CACHE)
    load_dotenv()
    headers = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]}
    params = {"symbols": ",".join(SYMBOLS), "timeframe": "30Min", "start": "2016-12-01", "end": "2026-11-01",
              "feed": "sip", "adjustment": "all", "limit": 10000}
    rows = []
    while True:
        js = requests.get("https://data.alpaca.markets/v2/stocks/bars", headers=headers, params=params,
                          timeout=60).json()
        for s, bars in js.get("bars", {}).items():
            rows += [(s, b["t"], b["o"], b["c"]) for b in bars]
        if not js.get("next_page_token"):
            break
        params["page_token"] = js["next_page_token"]
    df = pd.DataFrame(rows, columns=["sym", "t", "o", "c"])
    df["t"] = pd.to_datetime(df["t"]).dt.tz_convert("America/New_York").dt.tz_localize(None)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(CACHE)
    return df


def days(df, sym):
    """Per full regular session: open 9:30, close 16:00, close at 15:30, open of the 15:30 bar."""
    d = df[df["sym"] == sym].copy()
    d["date"], d["hm"] = d["t"].dt.normalize(), d["t"].dt.hour * 60 + d["t"].dt.minute
    d = d[(d["hm"] >= 570) & (d["hm"] < 960)]
    d = d[d.groupby("date")["hm"].transform("size") == 13]
    o = d.pivot(index="date", columns="hm", values="o")
    c = d.pivot(index="date", columns="hm", values="c")
    valid = NYSE.valid_days(o.index.min(), o.index.max()).tz_localize(None)
    consecutive = np.r_[False, np.diff(valid.get_indexer(o.index)) == 1]
    out = pd.DataFrame({"rod": c[900] / c[930].shift(1) - 1, "lh": c[930] / o[930] - 1}, index=o.index)
    return out[consecutive].dropna()


def main():
    df = fetch()
    results = {}
    for sym in SYMBOLS:
        d = days(df, sym)
        d["pnl"] = np.sign(d["rod"]) * d["lh"] - COST
        print(f"\n{sym}: {len(d)} days, {d.index.min().date()} to {d.index.max().date()}")
        res = {}
        for label, g in [("discovery", d[d.index < VALID_START]), ("validation", d[d.index >= VALID_START])]:
            m = sm.OLS(g["lh"], sm.add_constant(g["rod"])).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
            res[label] = (g["pnl"].mean(), tstat(g["pnl"]))
            print(f"  {label:10s} n={len(g):5d}  slope x100 {m.params['rod'] * 100:+6.2f} (HAC t {m.tvalues['rod']:+5.2f})"
                  f"  gross {(g['pnl'] + COST).mean() * 1e4:+6.2f} bps  net {g['pnl'].mean() * 1e4:+6.2f} bps"
                  f"  t(net) {res[label][1]:+5.2f}")
        ok = res["discovery"][0] > 0 and res["validation"][0] > 0 and res["validation"][1] > T_CRIT
        results[sym] = ok
        print(f"  VERDICT: {verdict(ok)}")
    print("\nSUMMARY: " + "  ".join(f"{s} {verdict(v)}" for s, v in results.items()))


if __name__ == "__main__":
    main()
