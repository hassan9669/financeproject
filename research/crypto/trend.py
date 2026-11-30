"""Crypto trend following (swing horizon), Binance public data.

Pre-registered: discovery to 2021, validation 2022-2026; PASS if discovery net > 0 and validation net > 0 with
HAC t > 3.0. Lookbacks fixed in advance at 20 and 60 days. Costs 10 bps per unit of position change (perp taker
5 bps a side plus slippage); funding on perps is charged to longs and paid to shorts (from Sep 2019).

1. BTC and ETH: position = sign of the past L-day return, known at the 00:00 UTC close, held for the next day.
   Long/short (tests whether the signal predicts direction) and long/flat (the practical version, vs buy and hold).
2. Cross-coin trend: each Monday, the 30 perps with the highest 30-day dollar volume; each long or short by the
   sign of its past L-day return, equal weight, gross exposure 1.

    python -m research.crypto.trend
"""
import numpy as np
import pandas as pd

from research.common import T_CRIT, hac_tstat, verdict
from research.crypto.short_term_tests import UNIVERSE, daily_funding, load

COST = 10e-4
LOOKBACKS = (20, 60)
VALID_START = pd.Timestamp("2022-01-01")


def stats(net, per_year):
    out = {}
    for label, g in [("discovery", net[net.index < VALID_START]), ("validation", net[net.index >= VALID_START])]:
        g = g.dropna()
        out[label] = (g.mean(), hac_tstat(g.to_numpy(), 5), g.mean() / g.std() * np.sqrt(per_year),
                      g.mean() * per_year)
    return out


def line(tag, s):
    return "  ".join(f"{k[:4]} ann {v[3] * 100:+6.1f}% SR {v[2]:+5.2f} t {v[1]:+5.2f}" for k, v in s.items()) + f"  [{tag}]"


def passed(s):
    return s["discovery"][0] > 0 and s["validation"][0] > 0 and s["validation"][1] > T_CRIT


def single_coin():
    res = {}
    for sym in ["BTC", "ETH"]:
        c = load("spot", "klines", f"{sym}USDT", "1d").set_index("t")["c"].asfreq("D")
        perp = load("futures/um", "klines", f"{sym}USDT", "1d", start=(2019, 9)).set_index("t")["c"].reindex(c.index)
        f = daily_funding(sym).reindex(c.index).fillna(0.0)
        r = c.pct_change(fill_method=None)
        rp = perp.pct_change(fill_method=None)
        bh = stats(r.dropna(), 365)
        print(f"\n{sym}: {line('buy and hold', bh)}")
        for L in LOOKBACKS:
            sig = np.sign(c / c.shift(L) - 1)
            for name, pos in [("long/short", sig), ("long/flat", sig.clip(lower=0))]:
                p = pos.shift(1)                                   # decided at yesterday's close
                # one instrument per strategy: long/flat holds spot, long/short holds the perp and pays its funding
                gross = p.clip(lower=0) * r if name == "long/flat" else p * (rp - f)
                net = (gross - p.diff().abs() * COST).dropna()
                s = stats(net, 365)
                print(f"  L={L:2d} {name:10s} {line('', s)}  time long {(p > 0).mean():.0%}")
                if name == "long/short":
                    res[f"{sym} {L}d L/S"] = passed(s)
    return res


def cross_coin():
    closes, vols, funds = {}, {}, {}
    for s in UNIVERSE:
        k = load("futures/um", "klines", f"{s}USDT", "1d", start=(2019, 9))
        if k is None or len(k) < 90:
            continue
        k = k.set_index("t")
        closes[s], vols[s], funds[s] = k["c"], k["qv"], daily_funding(s)
    C = pd.DataFrame(closes).asfreq("D")
    V = pd.DataFrame(vols).reindex(C.index)
    F = pd.DataFrame(funds).reindex(C.index).fillna(0.0)
    vol30 = V.rolling(30, min_periods=30).sum()
    sundays = C.index[C.index.day_of_week == 6]
    last_px = C.ffill()
    res = {}
    print(f"\nCross-coin trend, top 30 of {C.shape[1]} perps by volume, weekly")
    for L in LOOKBACKS:
        full = C.notna().rolling(L + 1).sum() == L + 1
        past = (C / C.shift(L) - 1).where(full)
        rows, prev = [], pd.Series(dtype=float)
        for t0, t1 in zip(sundays[:-1], sundays[1:], strict=True):
            nxt = last_px.loc[t1] / C.loc[t0] - 1      # delisted mid-week: held to its last close, not dropped
            elig = past.loc[t0].dropna().index.intersection(vol30.loc[t0].dropna().index)
            if len(elig) < 30:
                continue
            univ = vol30.loc[t0, elig].nlargest(30).index
            w = np.sign(past.loc[t0, univ]) / 30
            fund = F.loc[t0 + pd.Timedelta(days=1):t1, univ].sum()
            gross = float((w * (nxt[univ] - fund)).sum())
            turn = float(w.sub(prev, fill_value=0).abs().sum())
            rows.append((t1, gross - turn * COST))
            prev = w
        net = pd.Series(dict(rows))
        s = stats(net, 52)
        print(f"  L={L:2d} {line('', s)}  weeks {len(net)}")
        res[f"cross-coin {L}d"] = passed(s)
    return res


def main():
    res = single_coin() | cross_coin()
    print("\nSUMMARY: " + "  ".join(f"{k} {verdict(v)}" for k, v in res.items()))


if __name__ == "__main__":
    main()
