"""Three short-term crypto strategies from the literature, on Binance's public data archive (data.binance.vision).

Pre-registered (parameters taken from the papers, nothing tuned): discovery up to 2021, validation 2022-2026.
A strategy passes if its validation return net of costs is > 0 with t > 3.0 and its discovery return is > 0.

A. Intraday momentum (Shen, Urquhart & Wang 2022): BTC and ETH spot, 30-minute bars, UTC day. The sign of the
   first half hour (and of the rest of the day, 00:00-23:30, the Gao et al. version) sets the direction of the
   last half hour. Cost 10 bps round trip (perp taker 5 bps a side).
B. Funding carry: long spot, short the USDT-M perpetual, BTC and ETH. Daily P&L = spot return - perp return +
   funding received, per $1 of notional. Always on, plus a timed version that holds only when the previous
   3 days' funding averaged > 1 bp per 8 hours, paying 15 bps per switch (spot ~10 bps + perp 5 bps).
C. Cross-sectional weekly reversal (Dobrynskaya 2023 and others): each Monday 00:00 UTC, among the 30 perps
   with the highest trailing 30-day dollar volume, long the 6 worst and short the 6 best past-week performers,
   equal weight. Funding is charged to longs and paid to shorts. Cost 7 bps per side on turnover.

    python -m research.crypto.short_term_tests
"""
import io
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from research.common import T_CRIT, hac_tstat, tstat, verdict

BASE = "https://data.binance.vision/data"
CACHE = Path("research/.cache/binance")
LAST_MONTH = (2026, 10)
VALID_START = pd.Timestamp("2022-01-01")
SPLITS = [("discovery", None, VALID_START), ("validation", VALID_START, None)]

UNIVERSE = ["BTC", "ETH", "BNB", "XRP", "ADA", "DOGE", "SOL", "DOT", "LTC", "BCH", "LINK", "TRX", "ETC", "XLM", "EOS", "XMR", "AVAX", "MATIC", "UNI", "ATOM", "FIL", "AAVE", "SUSHI", "NEAR", "ALGO", "VET", "THETA", "ICP", "AXS", "SAND", "MANA", "APE", "GALA", "FTM", "LUNA", "FTT", "SRM", "CHZ", "CRV", "COMP", "SNX", "YFI", "1INCH", "EGLD", "XTZ", "ZEC", "DASH", "NEO", "IOTA", "ONT", "OP", "ARB", "APT", "SUI", "SEI", "INJ", "TIA", "WLD", "1000PEPE", "1000SHIB", "WIF", "ORDI", "KAVA", "RUNE", "LDO", "GMT"]


# ---------------- data ----------------
def months(start):
    y, m = start
    while (y, m) <= LAST_MONTH:
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def fetch_month(market, kind, sym, interval, y, m):
    """One monthly archive file as a numeric DataFrame (no header), cached; None if Binance has no such file."""
    tag = interval or kind
    path = CACHE / f"{market.replace('/', '_')}_{kind}_{sym}_{tag}_{y}-{m:02d}.parquet"
    if path.exists():
        df = pd.read_parquet(path)
        return df if len(df) else None
    sub = f"{interval}/" if interval else ""
    url = f"{BASE}/{market}/monthly/{kind}/{sym}/{sub}{sym}-{tag}-{y}-{m:02d}.zip"
    for _ in range(3):
        try:
            r = requests.get(url, timeout=60)
            break
        except requests.RequestException:
            continue
    else:
        raise RuntimeError(url)
    if r.status_code == 404:
        pd.DataFrame().to_parquet(path)
        return None
    r.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        raw = pd.read_csv(z.open(z.namelist()[0]), header=None, dtype=str)
    df = raw.apply(pd.to_numeric, errors="coerce").dropna(subset=[0]).reset_index(drop=True)
    df.columns = [str(c) for c in df.columns]
    df.to_parquet(path)
    return df


def load(market, kind, sym, interval=None, start=(2017, 8)):
    """All months of one series. Klines -> [t, o, h, l, c, qv]; funding -> [t, rate]. t is UTC."""
    with ThreadPoolExecutor(8) as ex:
        parts = [p for p in ex.map(lambda ym: fetch_month(market, kind, sym, interval, *ym), months(start))
                 if p is not None]
    if not parts:
        return None
    df = pd.concat(parts, ignore_index=True)
    ts = df["0"].to_numpy(np.int64)
    ts = np.where(ts > 1e14, ts // 1000, ts)                      # spot files switched to microseconds in 2025
    t = pd.to_datetime(ts, unit="ms")
    if kind == "fundingRate":
        out = pd.DataFrame({"t": t, "rate": df["2"].to_numpy(float)})
    else:
        out = pd.DataFrame({"t": t, "o": df["1"], "h": df["2"], "l": df["3"], "c": df["4"], "qv": df["7"]})
    return out.drop_duplicates("t").sort_values("t").reset_index(drop=True)


def daily_funding(sym):
    f = load("futures/um", "fundingRate", f"{sym}USDT", start=(2019, 9))
    if f is None:
        return pd.Series(dtype=float)
    return f.set_index("t")["rate"].groupby(lambda t: t.normalize()).sum()


# ---------------- reporting ----------------
def report(name, pnl, cost_note, per_year=365, hac=False):
    """pnl: Series of net returns (fractions) indexed by date. Prints per split, returns validation pass."""
    print(f"\n{name}  ({cost_note})")
    res = {}
    for label, lo, hi in SPLITS:
        x = pnl[(pnl.index >= lo) if lo is not None else slice(None)]
        x = x[x.index < hi] if hi is not None else x
        x = x.dropna()
        if len(x) < 10:
            print(f"  {label:10s} n={len(x)} (too few)")
            res[label] = (np.nan, np.nan)
            continue
        t = hac_tstat(x.to_numpy()) if hac else tstat(x)
        ann, sr = x.mean() * per_year, x.mean() / x.std() * np.sqrt(per_year)
        print(f"  {label:10s} n={len(x):5d}  mean {x.mean() * 1e4:+8.2f} bps  t {t:+6.2f}  "
              f"ann {ann * 100:+7.1f}%  Sharpe {sr:+5.2f}  worst {x.min() * 100:+6.1f}%")
        res[label] = (x.mean(), t)
    by_year = pnl.dropna().groupby(pnl.dropna().index.year).agg(lambda s: s.mean() * per_year * 100)
    print("  by year, annualised %: " + "  ".join(f"{y} {v:+.1f}" for y, v in by_year.items()))
    (dm, _), (vm, vt) = res["discovery"], res["validation"]
    ok = bool(dm > 0 and vm > 0 and vt > T_CRIT)
    print(f"  VERDICT: {verdict(ok)}")
    return ok


# ---------------- A. intraday momentum ----------------
def test_intraday_momentum(cost=10e-4):
    out = {}
    for sym in ["BTC", "ETH"]:
        k = load("spot", "klines", f"{sym}USDT", "30m")
        k["date"], k["i"] = k["t"].dt.normalize(), (k["t"].dt.hour * 2 + k["t"].dt.minute // 30)
        k = k[k.groupby("date")["i"].transform("size") == 48]
        o = k.pivot(index="date", columns="i", values="o")
        c = k.pivot(index="date", columns="i", values="c")
        lh = c[47] / o[47] - 1
        for sig_name, sig in [("first 30m", c[0] / o[0] - 1), ("rest of day", c[46] / o[0] - 1)]:
            pnl = np.sign(sig) * lh - cost
            out[(sym, sig_name)] = report(f"A. {sym} intraday momentum, signal = {sig_name}", pnl,
                                          f"10 bps round trip; gross mean {(pnl + cost).mean() * 1e4:+.2f} bps")
    return out


# ---------------- B. funding carry ----------------
def test_funding_carry(switch_cost=15e-4):
    out = {}
    for sym in ["BTC", "ETH"]:
        spot = load("spot", "klines", f"{sym}USDT", "1d").set_index("t")["c"]
        perp = load("futures/um", "klines", f"{sym}USDT", "1d", start=(2019, 9)).set_index("t")["c"]
        fund = daily_funding(sym)
        d = pd.concat({"spot": spot, "perp": perp, "fund": fund}, axis=1).dropna()
        d = d[d.index.to_series().diff().dt.days.fillna(1) == 1]
        carry = d["spot"].pct_change() - d["perp"].pct_change() + d["fund"]
        print(f"\n{sym}: funding negative on {(d['fund'] < 0).mean() * 100:.0f}% of days, "
              f"basis-move std {(d['spot'].pct_change() - d['perp'].pct_change()).std() * 1e4:.1f} bps/day")
        out[(sym, "always")] = report(f"B. {sym} funding carry, always on", carry.iloc[1:],
                                      "per $1 notional, entry cost ignored", hac=True)
        on = (d["fund"].rolling(3).mean().shift(1) > 3e-4).astype(float)     # 3 payments x 1 bp = 3 bps/day
        timed = on * carry - on.diff().abs().fillna(0) * switch_cost
        print(f"  timed: in the trade {on.mean() * 100:.0f}% of days, {int(on.diff().abs().sum())} switches")
        out[(sym, "timed")] = report(f"B. {sym} funding carry, timed", timed.iloc[4:],
                                     "15 bps per switch", hac=True)
    return out


# ---------------- C. cross-sectional weekly reversal ----------------
def test_weekly_reversal(n_univ=30, n_leg=6, cost_side=7e-4):
    closes, vols, funds = {}, {}, {}
    for s in UNIVERSE:
        k = load("futures/um", "klines", f"{s}USDT", "1d", start=(2019, 9))
        if k is None or len(k) < 60:
            continue
        k = k.set_index("t")
        closes[s], vols[s], funds[s] = k["c"], k["qv"], daily_funding(s)
    C = pd.DataFrame(closes).asfreq("D")
    V = pd.DataFrame(vols).asfreq("D")
    Fd = pd.DataFrame(funds).reindex(C.index).fillna(0.0)
    print(f"\nC. universe: {C.shape[1]} perps with data, {C.index[0].date()} to {C.index[-1].date()}")
    # Weekly close = close of Sunday's daily bar (Monday 00:00 UTC). Need all 8 closes to form a weekly return.
    full = C.notna().rolling(8).sum() == 8
    wk_ret = (C / C.shift(7) - 1).where(full)
    mondays_close = C.index[C.index.day_of_week == 6]                   # Sunday bar closes at Monday 00:00
    # Next week's return must not decide who is in the universe: a coin delisted mid-week (LUNA, FTT) is held
    # to its last traded close, so the eligibility test only uses data known at t0.
    last_px = C.ffill()
    vol30 = V.rolling(30, min_periods=30).sum()
    rows, prev_w = [], pd.Series(dtype=float)
    for t0, t1 in zip(mondays_close[:-1], mondays_close[1:], strict=True):
        past, nxt = wk_ret.loc[t0], last_px.loc[t1] / C.loc[t0] - 1
        elig = past.dropna().index.intersection(vol30.loc[t0].dropna().index)
        if len(elig) < n_univ:
            continue
        univ = vol30.loc[t0, elig].nlargest(n_univ).index
        rk = past[univ].sort_values()
        w = pd.Series(0.0, index=univ)
        w[rk.index[:n_leg]], w[rk.index[-n_leg:]] = 1 / n_leg, -1 / n_leg
        fund_wk = Fd.loc[t0 + pd.Timedelta(days=1):t1, univ].sum()
        gross = float((w * nxt[univ]).sum() - (w * fund_wk).sum())
        turn = float(w.sub(prev_w, fill_value=0).abs().sum())
        rows.append((t1, gross, gross - turn * cost_side, float((w * fund_wk).sum())))
        prev_w = w
    r = pd.DataFrame(rows, columns=["t", "gross", "net", "funding_paid"]).set_index("t")
    print(f"  {len(r)} weeks; mean gross {r['gross'].mean() * 1e4:+.1f} bps/wk, net {r['net'].mean() * 1e4:+.1f}, "
          f"funding drag {r['funding_paid'].mean() * 1e4:+.1f} bps/wk")
    return {"reversal": report("C. weekly reversal, long losers / short winners (sum of both legs)", r["net"],
                               "7 bps a side on turnover, funding included", per_year=52)}


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    res = {}
    res |= {("A",) + k: v for k, v in test_intraday_momentum().items()}
    res |= {("B",) + k: v for k, v in test_funding_carry().items()}
    res |= {("C", k): v for k, v in test_weekly_reversal().items()}
    print("\nSUMMARY")
    for k, v in res.items():
        print(f"  {' / '.join(k):40s} {verdict(v)}")


if __name__ == "__main__":
    main()
