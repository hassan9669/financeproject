"""Stock tests on every US stock in stock_daily.parquet, mostly those too small for the earlier tests: T21 to T24, T28 to T31.

A signal is known at the close of session t, bought or sold at the open of t+1 and held `hold` sessions. Each day is one
observation: the mean open-to-open return of all open longs minus all open shorts.

python -m research.program.stocks
"""

import json
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

from research.program import data, ledger, panel

SEC = Path("research/.cache/sec")
EVENTS = "research/.cache/earnings_events_top500.parquet"
# id: (hold in sessions, cost in bps per side, minimum stocks per side)
SPEC = {"T21": (6, 15, 3), "T22": (20, 15, 10), "T23": (20, 15, 10), "T24a": (5, 10, 10), "T24b": (5, 20, 10),
        "T28": (20, 15, 10), "T29": (5, 3, 3), "T30": (20, 3, 3), "T31": (5, 3, 3)}  # fmt: skip


def lag(x, n=1):
    return np.vstack([np.full((n, x.shape[1]), np.nan), x[:-n]])


def roll(x, n, need):
    return pd.DataFrame(x).rolling(n, min_periods=need)


@cache
def load():
    """Sessions, instruments and a dict of days x stocks arrays: open, close, dollar volume, its 252-day average."""
    px = data.read_parquet(["stock_daily.parquet"], "t", columns=["t", "o", "c", "dv", "dv252", "instrument"],
                           start="2016-01-01")  # fmt: skip
    data.assert_clean(px["t"])
    days = pd.DatetimeIndex(np.sort(px["t"].dt.normalize().unique())).as_unit("ns")
    names = np.sort(px["instrument"].unique())
    i = days.get_indexer(pd.DatetimeIndex(px["t"]).normalize().as_unit("ns"))
    j = pd.Index(names).get_indexer(px["instrument"])
    out = {}
    for k in ("o", "c", "dv", "dv252"):
        out[k] = np.full((len(days), len(names)), np.nan)
        out[k][i, j] = px[k].to_numpy()
    return days, names, out


def prepare(P):
    """Returns and everything known at each close that several tests share."""
    C = P["c"]
    ret = C / lag(C) - 1
    q = {"ret": ret, "vol": roll(ret, 21, 15).std().to_numpy(), "adv": roll(P["dv"], 21, 15).mean().to_numpy()}
    ok = (C >= 5) & np.isfinite(q["vol"]) & np.isfinite(P["dv252"])
    q["rank"] = pd.DataFrame(np.where(ok, -P["dv252"], np.nan)).rank(axis=1, method="first").to_numpy()
    # row d: from the open of d to the open of d+1. +100% cap guards against bad prints
    q["fwd"] = np.minimum(np.vstack([P["o"][1:] / P["o"][:-1] - 1, np.full((1, C.shape[1]), np.nan)]), 1.0)
    return q


def between(q, lo, hi):
    return (q["rank"] >= lo) & (q["rank"] <= hi)


def fifths(sig, use):
    """+1 for the top fifth of `sig` among `use`, -1 for the bottom fifth, by row."""
    r = pd.DataFrame(np.where(use, sig, np.nan)).rank(axis=1, pct=True).to_numpy()
    return np.where(r > 0.8, 1, np.where(r <= 0.2, -1, 0))


def volume_shock(P, q):
    use, r = between(q, 501, 2000), roll(P["dv"], 50, 50).rank(pct=True).to_numpy()
    return np.where(use & (r > 0.9), 1, np.where(use & (r <= 0.1), -1, 0)), use


def lottery(P, q):
    use = between(q, 501, 2000)
    return -fifths(roll(q["ret"], 21, 15).max().to_numpy(), use), use


def weekly_reversal(P, q, lo, hi):
    use = between(q, lo, hi)
    return -fifths(P["c"] / lag(P["c"], 5) - 1, use), use


def news_jump(P, q):
    use = between(q, 501, 2000)
    x = q["ret"] - np.nanmean(np.where(use, q["ret"], np.nan), axis=1, keepdims=True)
    loud = use & (P["dv"] > 3 * lag(q["adv"]))
    return np.where(loud & (x > 0.05), 1, np.where(loud & (x < -0.05), -1, 0)), use


def lockup(P, q, days):
    """Short from the open 5 sessions before day 180 after a stock's first price, held 6 sessions."""
    seen = np.isfinite(P["c"])
    first = seen.argmax(0)
    old = np.arange(len(days))[:, None] - first[None] > 252
    liquid = (P["c"] >= 5) & (q["adv"] >= 5e6) & (q["vol"] > 0.015)
    sig = np.zeros(seen.shape, int)
    for k in np.where(days[first] >= pd.Timestamp("2016-07-01"))[0]:
        expiry = days.searchsorted(days[first[k]] + pd.Timedelta(days=180))
        t = expiry - 6  # signal row: enter at the open of expiry - 5, leave at the open of expiry + 1
        if expiry < len(days) and liquid[t, k]:
            sig[t, k] = -1
    return sig, liquid & old


# ---------------- SEC filings, 894 companies cached by research/earnings/events.py ----------------
@cache
def filings():
    """Forms 8-K, 10-Q and 10-K with New York acceptance times, one row per (instrument, filing), plus industry codes."""
    ev = data.read_parquet([EVENTS], "react_date", columns=["instrument", "cik", "react_date"])
    pairs = ev[["instrument", "cik"]].drop_duplicates()
    rows, sic = [], {}
    for cik in pairs["cik"].astype(int).unique():
        path = SEC / f"subm_{cik}.json"
        if not path.exists():
            continue
        js = json.loads(path.read_text())
        sic[cik] = str(js.get("sic") or "")[:3]
        for part in [js["filings"]["recent"], *(json.loads((SEC / f["name"]).read_text())
                                                for f in js["filings"].get("files", []) if (SEC / f["name"]).exists())]:  # fmt: skip
            f = pd.DataFrame({k: part[k] for k in ("form", "items", "acceptanceDateTime", "reportDate")})
            rows.append(f[f["form"].isin(["8-K", "10-Q", "10-K"])].assign(cik=cik))
    f = pd.concat(rows, ignore_index=True)
    t = pd.to_datetime(f["acceptanceDateTime"].str[:19]).dt.tz_localize("UTC").dt.tz_convert("America/New_York")
    f["accepted"] = t.dt.tz_localize(None)
    f = f[(f["accepted"] < data.HOLDOUT_START) & (f["accepted"] >= "2015-06-01")]
    return pairs.merge(f, on="cik"), {r.instrument: sic.get(int(r.cik), "") for r in pairs.itertuples()}


def signal_row(accepted, days):
    """Last session before the first 9:30 open that comes after the filing."""
    return days.searchsorted((pd.DatetimeIndex(accepted) - pd.Timedelta(minutes=570)).normalize(), side="right") - 1


def place(days, names, f, side):
    sig, t = np.zeros((len(days), len(names)), int), signal_row(f["accepted"], days)
    k = pd.Index(names).get_indexer(f["instrument"])
    ok = (t >= 0) & (k >= 0) & (t < len(days))
    sig[t[ok], k[ok]] = np.asarray(side)[ok]
    return sig


def covered(names, q, f):
    """Companies whose filings are cached, top 1500 by dollar volume."""
    return between(q, 1, 1500) & np.isin(names, f["instrument"].unique())[None]


def friday_night(f):
    a = f["accepted"]
    return f[
        (f["form"] == "8-K") & (a.dt.day_of_week == 4) & (a.dt.hour >= 16) & ~f["items"].fillna("").str.contains("2.02")
    ]


def timeliness(f):
    """Days from quarter end to filing, minus the same form's figure a year earlier; +1 early, -1 late by 4 days or more."""
    f = f[f["form"].isin(["10-Q", "10-K"]) & (f["reportDate"].fillna("") != "")].copy()
    f["end"] = pd.to_datetime(f["reportDate"])
    f["lag"] = (f["accepted"].dt.normalize() - f["end"]).dt.days
    f = f[f["lag"].between(5, 150)].sort_values("accepted").drop_duplicates(["instrument", "end"])
    prev = f[["instrument", "form", "end", "lag"]].rename(columns={"lag": "lag0"})
    f = f.sort_values("end").assign(want=lambda x: x["end"] - pd.Timedelta(days=365))
    f = pd.merge_asof(f.sort_values("want"), prev.sort_values("end").rename(columns={"end": "end0"}), left_on="want",
                      right_on="end0", by=["instrument", "form"], direction="nearest",
                      tolerance=pd.Timedelta(days=10)).dropna(subset=["lag0"])  # fmt: skip
    d = f["lag"] - f["lag0"]
    return f.assign(side=np.where(d <= -4, 1, np.where(d >= 4, -1, 0))).query("side != 0")


def peers(days, names, sic):
    """Mean earnings-day reaction (minus SPY) of same-industry companies, for companies not reacting that day."""
    ev = data.read_parquet([EVENTS], "react_date", columns=["instrument", "react_date", "x_ret"]).dropna()
    code = np.array([sic.get(n, "") for n in names])
    d = days.get_indexer(pd.DatetimeIndex(ev["react_date"]).as_unit("ns"))
    k = pd.Index(names).get_indexer(ev["instrument"])
    sig = np.zeros((len(days), len(names)), int)
    ev = pd.DataFrame({"d": d, "k": k, "x": ev["x_ret"].to_numpy(), "sic": code[k]})
    own = ev.groupby("d")["k"].agg(set)
    for (day, s), g in ev[(ev["d"] >= 0) & (ev["k"] >= 0) & (ev["sic"] != "")].groupby(["d", "sic"]):
        x = g["x"].mean()
        if abs(x) >= 0.03:
            members = np.setdiff1d(np.where(code == s)[0], list(own[day]))
            sig[day, members] = int(np.sign(x))
    return sig


# ---------------- scoring ----------------
def portfolio(sig, use, q, hold, least, one_sided=False):
    """Daily gross spread and the same after removing each day's mean return of the stock's volatility tenth, in bps."""
    n, k = sig.shape
    held = np.zeros((n, k))
    for h in range(1, hold + 1):
        held[h:] += sig[:-h]
    held = np.sign(held)
    known = np.vstack([np.zeros((1, k), bool), use[:-1]])  # universe as of the previous close
    vol, fwd = lag(q["vol"]), q["fwd"]
    out, adj = np.full((2, n), np.nan)
    for d in range(n):
        ok = np.isfinite(fwd[d])
        base = np.where(ok & known[d] & np.isfinite(vol[d]))[0]
        L, S = np.where(ok & (held[d] > 0))[0], np.where(ok & (held[d] < 0))[0]
        if len(base) < 50 or (min(len(L), len(S)) if not one_sided else max(len(L), len(S))) < least:
            continue
        cuts = np.quantile(vol[d, base], np.linspace(0.1, 0.9, 9))
        b = np.searchsorted(cuts, vol[d, base])
        means = np.array([fwd[d, base[b == i]].mean() if (b == i).any() else 0.0 for i in range(10)])
        x = fwd[d] - means[np.searchsorted(cuts, np.nan_to_num(vol[d]))]
        if one_sided:  # hedged with the whole universe
            side, sgn = (L, 1) if len(L) else (S, -1)
            out[d], adj[d] = sgn * (fwd[d, side].mean() - fwd[d, base].mean()) * 1e4, sgn * x[side].mean() * 1e4
        else:
            out[d], adj[d] = (fwd[d, L].mean() - fwd[d, S].mean()) * 1e4, (x[L].mean() - x[S].mean()) * 1e4
    return out, adj


def signals():
    days, names, P = load()
    q = prepare(P)
    f, sic = filings()
    firms = covered(names, q, f)
    late, night = timeliness(f), friday_night(f)
    return days, q, {
        "T21": lockup(P, q, days), "T22": volume_shock(P, q), "T23": lottery(P, q),
        "T24a": weekly_reversal(P, q, 501, 1000), "T24b": weekly_reversal(P, q, 1001, 2000), "T28": news_jump(P, q),
        "T29": (place(days, names, night, -np.ones(len(night), int)), firms),
        "T30": (place(days, names, late, late["side"]), firms), "T31": (peers(days, names, sic), firms),
    }  # fmt: skip


def main():
    ledger.require(SPEC)
    days, q, sigs = signals()
    # a return that starts at the open of d ends at the open of d+1, so date it d+1 (drops anything past the last session)
    dated = days[1:].append(days[-1:])
    res = {}
    for t, (hold, side, least) in SPEC.items():
        sig, use = sigs[t]
        g, x = portfolio(np.where(use | (t == "T21"), sig, 0), use, q, hold, least, one_sided=t in ("T21", "T29"))
        live = days >= data.PERIODS["disc"][0]
        g, x = pd.Series(g, dated)[live], pd.Series(x, dated)[live]
        cost = 4 * side / hold
        res[t] = panel.evaluate(g, x, cost)
        print(f"{t}: {int((sig != 0).sum())} signals; {res[t][2]}; break-even {g.mean() * hold / 4:.2f} bps per side")
    ledger.record(res)


if __name__ == "__main__":
    main()
