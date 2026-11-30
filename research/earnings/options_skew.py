"""Does the option market's skew before earnings predict the direction of the reaction? (PREREG_earnings.md, family 3)

Alpaca option history starts February 2024, so there are no discovery years: two signals were fixed in advance and
the whole 2024-2026 sample is scored once. Measured at the pre-event close, on the first expiry on or after the
reaction day, from daily option closes (Alpaca bars, trade-based), Black-Scholes implied volatility with r = 4%:
  skew  IV(OTM put nearest K/S 0.95, within 0.90-0.975) - mean IV(call and put nearest the money, 0.975-1.025).
        Xing, Zhang & Zhao (2010): higher skew, lower returns.
  cpiv  mean over strikes in 0.95-1.05 that have both a call and a put of IV(call) - IV(put).
        Cremers & Weinbaum (2010): higher cpiv, higher returns.
Spot is the stock's unadjusted close that day. Contract lists include expired contracts (status=inactive).
Every API answer is cached per event in research/.cache/options/, so the download resumes.

    python -m research.earnings.options_skew --download   # about an hour
    python -m research.earnings.options_skew
"""

import argparse
import json
import math
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from dotenv import load_dotenv
from scipy.optimize import brentq
from scipy.stats import norm

from research.common import T_CRIT, verdict
from research.earnings import events as E
from research.earnings.families import spread_t

CACHE = Path("research/.cache/options")
START = pd.Timestamp("2024-02-15")
R = 0.04
GAP = 0.32  # Alpaca allows 200 requests a minute
_last = 0.0


def get(url: str, params: dict) -> dict:
    global _last
    h = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]}
    for attempt in range(6):
        wait = _last + GAP - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last = time.monotonic()
        try:
            r = requests.get(url, headers=h, params=params, timeout=60)
        except requests.RequestException:
            time.sleep(2 ** attempt)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code == 400:  # a symbol Alpaca does not know: no data, not a reason to stop
            return {}
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"gave up on {url}")


def events() -> pd.DataFrame:
    ev = pd.read_parquet(E.events_path())
    ev = ev[ev["timing"].isin(["before open", "after close"]) & (ev["pre_date"] >= START)]
    ev["x_ret"] = ev["ret"] - ev["spy"]
    return ev.sort_values("react_date").reset_index(drop=True)


def spots(ev: pd.DataFrame) -> pd.Series:
    """Unadjusted close on each event's pre_date, batched by date."""
    path = CACHE / "spots.parquet"
    if path.exists():
        return pd.read_parquet(path).set_index("accession")["spot"].reindex(ev["accession"]).set_axis(ev.index)
    out = {}
    for d, g in ev.groupby("pre_date"):
        day = d.strftime("%Y-%m-%d")
        js = get("https://data.alpaca.markets/v2/stocks/bars", dict(
            symbols=",".join(g["symbol"].unique()), timeframe="1Day", start=day, end=day, adjustment="raw",
            feed="sip", limit=10000))  # fmt: skip
        bars = js.get("bars") or {}
        for acc, sym in zip(g["accession"], g["symbol"], strict=True):
            b = bars.get(sym)
            out[acc] = b[0]["c"] if b else np.nan
    s = pd.Series(out, name="spot")
    s.rename_axis("accession").reset_index().to_parquet(path, index=False)
    return s.reindex(ev["accession"]).set_axis(ev.index)


def chain(sym: str, pre: pd.Timestamp, react: pd.Timestamp, spot: float) -> dict:
    """Contracts of the first expiry on or after the reaction day (0.85-1.15 of spot) and their closes on pre."""
    base = "https://paper-api.alpaca.markets/v2/options/contracts"
    q = dict(underlying_symbols=sym, expiration_date_gte=react.strftime("%Y-%m-%d"),
             expiration_date_lte=(react + pd.Timedelta(days=10)).strftime("%Y-%m-%d"),
             strike_price_gte=round(spot * 0.85, 2), strike_price_lte=round(spot * 1.15, 2), limit=1000)  # fmt: skip
    cs = []
    for status in ["inactive", "active"]:
        cs += get(base, dict(q, status=status)).get("option_contracts") or []
    if not cs:
        return {"expiry": None, "contracts": [], "bars": {}}
    expiry = min(c["expiration_date"] for c in cs)
    root = sym.replace(".", "")  # adjusted contracts after splits and mergers trade under variant roots (1SBAC)
    cs = [dict(symbol=c["symbol"], type=c["type"], strike=float(c["strike_price"])) for c in cs
          if c["expiration_date"] == expiry and c["symbol"][:len(root)] == root
          and c["symbol"][len(root)].isdigit()]  # fmt: skip
    bars, day = {}, pre.strftime("%Y-%m-%d")
    syms = [c["symbol"] for c in cs]
    for i in range(0, len(syms), 100):
        js = get("https://data.alpaca.markets/v1beta1/options/bars",
                 dict(symbols=",".join(syms[i:i + 100]), timeframe="1Day", start=day, end=day, limit=10000))
        bars.update({k: v[0] for k, v in (js.get("bars") or {}).items() if v})
    return {"expiry": expiry, "contracts": cs, "bars": bars}


def bs_iv(price: float, s: float, k: float, t: float, call: bool) -> float:
    intrinsic = max(0.0, s - k * math.exp(-R * t)) if call else max(0.0, k * math.exp(-R * t) - s)
    if price <= intrinsic + 1e-4 or t <= 0:
        return np.nan

    def f(v):
        d1 = (math.log(s / k) + (R + v * v / 2) * t) / (v * math.sqrt(t))
        d2 = d1 - v * math.sqrt(t)
        if call:
            return s * norm.cdf(d1) - k * math.exp(-R * t) * norm.cdf(d2) - price
        return k * math.exp(-R * t) * norm.cdf(-d2) - s * norm.cdf(-d1) - price

    try:
        return brentq(f, 1e-3, 10.0)
    except ValueError:
        return np.nan


def signals(js: dict, spot: float, pre: pd.Timestamp) -> tuple[float, float]:
    if not js["expiry"] or not js["bars"]:
        return np.nan, np.nan
    t = max((pd.Timestamp(js["expiry"]) - pre).days, 1) / 365
    rows = []
    for c in js["contracts"]:
        b = js["bars"].get(c["symbol"])
        if b and b["c"] > 0:
            rows.append(dict(k=c["strike"], call=c["type"] == "call", m=c["strike"] / spot,
                             iv=bs_iv(b["c"], spot, c["strike"], t, c["type"] == "call")))
    d = pd.DataFrame(rows).dropna() if rows else pd.DataFrame(columns=["k", "call", "m", "iv"])
    if d.empty:
        return np.nan, np.nan
    atm = d[d["m"].between(0.975, 1.025)]
    atm_iv = np.nan
    if len(atm):
        k0 = atm.loc[(atm["m"] - 1).abs().idxmin(), "k"]
        atm_iv = atm.loc[atm["k"] == k0, "iv"].mean()
    puts = d[~d["call"] & d["m"].between(0.90, 0.975)]
    skew = puts.loc[(puts["m"] - 0.95).abs().idxmin(), "iv"] - atm_iv if len(puts) else np.nan
    near = d[d["m"].between(0.95, 1.05)].pivot_table(index="k", columns="call", values="iv")
    cpiv = (near[True] - near[False]).dropna().mean() if {True, False} <= set(near.columns) else np.nan
    return skew, cpiv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true")
    args = ap.parse_args()
    load_dotenv(".env")
    CACHE.mkdir(parents=True, exist_ok=True)
    ev = events()
    ev["spot"] = spots(ev)
    print(f"{len(ev):,} events from {ev['pre_date'].min().date()}, spot found for {ev['spot'].notna().mean():.0%}",
          flush=True)
    sk, cp = [], []
    for i, r in enumerate(ev.itertuples()):
        path = CACHE / f"{r.accession}.json"
        if path.exists():
            js = json.loads(path.read_text())
        elif args.download and np.isfinite(r.spot):
            js = chain(r.symbol, r.pre_date, r.react_date, r.spot)
            path.write_text(json.dumps(js))
        else:
            js = {"expiry": None, "contracts": [], "bars": {}}
        if args.download:
            if (i + 1) % 250 == 0:
                print(f"  {i + 1}/{len(ev)}", flush=True)
            continue
        s, c = signals(js, r.spot, r.pre_date) if np.isfinite(r.spot) else (np.nan, np.nan)
        sk.append(s)
        cp.append(c)
    if args.download:
        print("done")
        return
    ev["skew"], ev["cpiv"] = sk, cp
    ev["week"] = ev["react_date"].dt.to_period("W").dt.start_time
    print(f"skew available for {ev['skew'].notna().mean():.0%}, cpiv for {ev['cpiv'].notna().mean():.0%}")
    print(ev[["skew", "cpiv"]].describe().round(4).to_string())
    results = []
    for col, sign in [("skew", -1), ("cpiv", 1)]:
        ic, ict, sp, spt = spread_t(ev, sign * ev[col], "x_ret", "week")
        ok = ict > T_CRIT and sp > 0
        results.append(ok)
        print(f"\n{col} (sign {sign:+d}): weekly IC {ic:+.4f} (t {ict:+.2f}), net quintile spread "
              f"{sp * 1e4:+.1f} bps per event-week (t {spt:+.2f}) -> {verdict(ok)}")
        for yr, g in ev.groupby(ev["react_date"].dt.year):
            d = g[[col, "x_ret"]].dropna()
            print(f"  {yr}: n={len(d):,}  pooled rank corr {sign * d[col].corr(d['x_ret'], method='spearman'):+.4f}")


if __name__ == "__main__":
    main()
