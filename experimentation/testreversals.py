import pandas as pd
import numpy as np
from pathlib import Path
import pandas_market_calendars as mcal

COST_BPS = 3.0
Z = 1.5
LOOKBACK = 20
SPLIT_YEAR = 2022       # discover on years < 2022, validate on years >= 2022
MIN_CELL_N = 100
DISC_T = 3.2            # discovery bar, roughly Bonferroni for 24 cells
VAL_T = 2.24            # validation bar, Bonferroni for 2 symbols
SLOTS = {m: f"{9 + (30 + m) // 60:02d}:{(30 + m) % 60:02d}" for m in range(30, 361, 30)}
nyse = mcal.get_calendar("NYSE")

def tstat(x):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 3 or x.std(ddof=1) == 0:
        return np.nan
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))

def trail_std(a):
    return pd.Series(a).rolling(LOOKBACK).std().shift(1).to_numpy()

def trail_mean(a):
    return pd.Series(a).rolling(LOOKBACK).mean().shift(1).to_numpy()

def load_days(sym):
    df = pd.concat(
        [pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
        ignore_index=True,
    ).sort_values("t")
    sizes = df.groupby("date")["t"].transform("size")
    df = df[sizes == 390]
    o, h, l, c, v, vw = (df[k].to_numpy().reshape(-1, 390) for k in ["o", "h", "l", "c", "v", "vw"])
    dates = pd.to_datetime(df["date"].to_numpy()[::390])
    valid = nyse.valid_days(dates.min(), dates.max()).tz_localize(None)
    pos = valid.get_indexer(dates)
    ok = np.r_[False, np.diff(pos) == 1]     # previous kept day is the previous NYSE session
    return o, h, l, c, v, vw, dates, ok

def part_a(D):
    o, h, l, c, v, vw, dates, ok = D
    years = np.asarray(dates.year)
    prev_close = np.roll(c[:, 389], 1)
    day_ret = c[:, 389] / prev_close - 1
    prior_ret = np.roll(day_ret, 1)
    gap = o[:, 0] / prev_close - 1
    ok2 = ok & np.roll(ok, 1)
    cum_pv, cum_v = np.cumsum(vw * v, axis=1), np.cumsum(v, axis=1)
    parts = []
    for e, label in SLOTS.items():
        move = c[:, e - 1] / o[:, e - 30] - 1            # the 30 minutes before entry
        z = move / trail_std(move)
        fwd = (c[:, e + 29] / o[:, e] - 1) * 1e4         # the 30 minutes after entry, bps
        vol = v[:, e - 30:e].sum(axis=1)
        vwap = cum_pv[:, e - 1] / cum_v[:, e - 1]
        mv = np.sign(move)
        parts.append(pd.DataFrame({
            "slot": label, "year": years,
            "event": np.abs(z) >= Z, "absz": np.abs(z),
            "relvol": vol / trail_mean(vol),
            "vwap_conf": np.sign(c[:, e - 1] - vwap) == mv,
            "prior_aligned": np.sign(prior_ret) == mv,
            "gap_aligned": np.sign(gap) == mv,
            "rev": np.sign(fwd) == -mv,
            "fade": -mv * fwd,
        })[ok2])
    d = pd.concat(parts, ignore_index=True).dropna(subset=["absz", "relvol"])

    print("\nA1. Base rates (all slots): does a strong move make reversal more likely?")
    g = d.groupby("event").agg(n=("rev", "size"), p_reversal=("rev", "mean"), fade_bps=("fade", "mean"))
    g["t_fade"] = d.groupby("event")["fade"].apply(tstat)
    print(g.round(3).to_string())

    ev = d[d["event"]].copy()
    print("\nA2. Strong-move events by slot")
    s = ev.groupby("slot").agg(n=("rev", "size"), p_reversal=("rev", "mean"), fade_bps=("fade", "mean"))
    s["t"] = ev.groupby("slot")["fade"].apply(tstat)
    print(s.round(3).to_string())

    cells = {}
    for lab in SLOTS.values():
        cells[f"slot {lab}"] = lambda x, lab=lab: x["slot"] == lab
    cells["|z| 1.5-2"] = lambda x: x["absz"] < 2
    cells["|z| 2-3"] = lambda x: (x["absz"] >= 2) & (x["absz"] < 3)
    cells["|z| 3+"] = lambda x: x["absz"] >= 3
    cells["rel vol < 1"] = lambda x: x["relvol"] < 1
    cells["rel vol 1-1.5"] = lambda x: (x["relvol"] >= 1) & (x["relvol"] < 1.5)
    cells["rel vol 1.5+"] = lambda x: x["relvol"] >= 1.5
    for k in ["vwap_conf", "prior_aligned", "gap_aligned"]:
        cells[f"{k} yes"] = lambda x, k=k: x[k]
        cells[f"{k} no"] = lambda x, k=k: ~x[k]

    disc = ev[ev["year"] < SPLIT_YEAR]
    rows = []
    for name, f in cells.items():
        sub = disc[f(disc)]
        if len(sub) >= MIN_CELL_N:
            rows.append(dict(cell=name, n=len(sub), fade_bps=sub["fade"].mean(), t=tstat(sub["fade"])))
    tab = pd.DataFrame(rows)
    if tab.empty:
        print("\nA3. No cell has enough trades.")
        return
    tab["abs_t"] = tab["t"].abs()
    tab = tab.sort_values("abs_t", ascending=False)
    print(f"\nA3. Discovery (years < {SPLIT_YEAR}), top cells by |t|, {len(cells)} cells examined")
    print(tab.head(6).drop(columns="abs_t").round(3).to_string(index=False))

    best = tab.iloc[0]
    if best["abs_t"] < DISC_T:
        print(f"A RESULT: no cell reaches |t| >= {DISC_T} in discovery. NO POCKET.")
        return
    sign = np.sign(best["fade_bps"])
    way = "fade" if sign > 0 else "follow"
    allsub = ev[cells[best["cell"]](ev)]
    print(f"\nA4. Pocket '{best['cell']}' ({way}), gross bps by year in the direction found:")
    print((sign * allsub.groupby("year")["fade"].mean()).round(2).to_string())
    val = ev[ev["year"] >= SPLIT_YEAR]
    sub = val[cells[best["cell"]](val)]
    net = sign * sub["fade"] - COST_BPS
    print(f"Validation (years >= {SPLIT_YEAR}): n={len(sub)}, gross {(net + COST_BPS).mean():.2f} bps, "
          f"net {net.mean():.2f} bps, t(net)={tstat(net):.2f}")
    print(f"A RESULT (pocket validates: net > 0 and t > {VAL_T}): "
          f"{'PASS' if net.mean() > 0 and tstat(net) > VAL_T else 'FAIL'}")

def part_b(D):
    o, h, l, c, v, vw, dates, ok = D
    years = np.asarray(dates.year)
    prev_close = np.roll(c[:, 389], 1)
    day_ret = c[:, 389] / prev_close - 1
    z = day_ret / trail_std(day_ret)
    ok_next = ok & np.roll(ok, -1)                    # valid prior session and a next session follows
    d = pd.DataFrame({
        "year": years, "z": z, "event": np.abs(z) >= Z, "sgn": np.sign(day_ret),
        "cc": np.roll(day_ret, -1),
        "ovn": np.roll(o[:, 0], -1) / c[:, 389] - 1,
        "intra": np.roll(c[:, 389], -1) / np.roll(o[:, 0], -1) - 1,
    })[ok_next].dropna(subset=["z"])
    for k in ["cc", "ovn", "intra"]:
        d[f"fade_{k}"] = -d["sgn"] * d[k] * 1e4
    d["rev"] = d["fade_cc"] > 0
    print("\nB1. Daily horizon: after a strong day, does the next day reverse? (fade = bet against the strong day)")
    g = d.groupby("event").agg(n=("rev", "size"), p_reversal=("rev", "mean"), fade_cc=("fade_cc", "mean"),
                               fade_overnight=("fade_ovn", "mean"), fade_intraday=("fade_intra", "mean"))
    print(g.round(3).to_string())
    ev = d[d["event"]]
    print("\nB2. Event days by year, fade next-day close-to-close, bps")
    by = ev.groupby("year")["fade_cc"].agg(["size", "mean"])
    by.columns = ["n", "fade_bps"]
    print(by.round(2).to_string())
    net = ev["fade_cc"] - COST_BPS
    print(f"B RESULT (net > 0 and t > {VAL_T}): gross {ev['fade_cc'].mean():.2f}, net {net.mean():.2f}, "
          f"t(net)={tstat(net):.2f} -> {'PASS' if net.mean() > 0 and tstat(net) > VAL_T else 'FAIL'}")

def part_c(D):
    o, h, l, c, v, vw, dates, ok = D
    years = np.asarray(dates.year)
    prev_close = np.roll(c[:, 389], 1)
    gap = o[:, 0] / prev_close - 1
    z = gap / trail_std(gap)
    oc = (c[:, 389] / o[:, 0] - 1) * 1e4
    filled = np.where(gap > 0, l.min(axis=1) <= prev_close, h.max(axis=1) >= prev_close)
    d = pd.DataFrame({"year": years, "z": z, "event": np.abs(z) >= Z, "up": gap > 0,
                      "fade": -np.sign(gap) * oc, "filled": filled})[ok].dropna(subset=["z"])
    print("\nC1. Opening gap: fill rate and open-to-close fade return")
    g = d.groupby("event").agg(n=("fade", "size"), fill_rate=("filled", "mean"), fade_bps=("fade", "mean"))
    g["t"] = d.groupby("event")["fade"].apply(tstat)
    print(g.round(3).to_string())
    ev = d[d["event"]]
    print("\nC2. Big gaps by direction")
    g2 = ev.groupby("up").agg(n=("fade", "size"), fill_rate=("filled", "mean"), fade_bps=("fade", "mean"))
    print(g2.round(3).to_string())
    net = ev["fade"] - COST_BPS
    print(f"C RESULT (net > 0 and t > {VAL_T}): gross {ev['fade'].mean():.2f}, net {net.mean():.2f}, "
          f"t(net)={tstat(net):.2f} -> {'PASS' if net.mean() > 0 and tstat(net) > VAL_T else 'FAIL'}")

for sym in ["SPY", "QQQ"]:
    D = load_days(sym)
    print(f"\n{'=' * 16} {sym} {'=' * 16}")
    part_a(D)
    part_b(D)
    part_c(D)