"""How far can a stock still move before the close, given the time and today's move so far? TV5, and the constants and
calibration check behind the stock page's odds during market hours.

z is the move since the last close and y the move from now to the close, both in the site's 68% half-widths. The rest of
the day's variance is a(t) + b(t) * z^2 of a whole day's.

python -m research.program.live_odds          # TV5
python -m research.program.live_odds check    # constants fitted on discovery, calibration in both periods
python -m research.program.live_odds funds    # the same constants on SPY and QQQ
"""

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from backend.vol.record import replay
from research.common import NYSE
from research.program import data, ledger
from research.program.stocks import EVENTS
from research.program.vol_forecast import evaluate

TIMES = [5, 30, 60, 120, 180, 240, 300, 360, 380]  # minutes after the open
BACK, CAP_Z, CAP_Y = 250, 9.0, 16.0
SITE = ([0.5804, 0.4351, 0.3525, 0.2533, 0.1893, 0.1387, 0.0885, 0.0390, 0.0183],  # a and b, in web/src/stock/normality.js
        [0.1512, 0.1006, 0.0784, 0.0515, 0.0321, 0.0297, 0.0220, 0.0116, 0.0060])  # fmt: skip
FAR = np.array([0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0])
BINS = [0.0, 0.02, 0.05, 0.10, 0.20, 0.30, 0.40, 0.50]


def one(job):
    """Every scored day of one stock: z and y at each time, the whole day's move, and its share of past days further out."""
    name, files, early = job
    parts = []
    for f in files:
        df = data.read_parquet([f], "t", columns=["t", "o", "h", "l", "c"]).drop_duplicates("t").sort_values("t")
        if len(df):
            data.assert_clean(df["t"])
            t = pd.DatetimeIndex(df["t"])
            m = np.asarray(t.hour * 60 + t.minute) - 570
            parts.append(df.assign(d=np.asarray(t.normalize().tz_localize(None)), m=m)[(m >= 0) & (m < 390)])
    if not parts:
        return None
    x = pd.concat(parts)
    g = x.groupby("d")
    px = pd.DataFrame({"Open": g["o"].first(), "High": g["h"].max(), "Low": g["l"].min(), "Close": g["c"].last()})
    try:
        rec = pd.DataFrame(replay(px, window=len(px)))
    except ValueError:
        return None
    rec.index = pd.DatetimeIndex(rec["d"])
    full = g["m"].max().reindex(rec.index) == 385
    now = pd.DataFrame({k: x[x["m"] < k].groupby("d")["c"].last() for k in TIMES}).reindex(rec.index)
    prev, close = px["Close"].shift(1).reindex(rec.index), px["Close"].reindex(rec.index)
    h = rec["h68"].to_numpy()[:, None]
    z = np.log(now.to_numpy() / prev.to_numpy()[:, None]) / h
    y = np.log(close.to_numpy()[:, None] / now.to_numpy()) / h
    keep = full.to_numpy() & ~rec.index.isin(early) & np.isfinite(z).all(1) & np.isfinite(y).all(1)
    return name, rec.index, z, y, (rec["r"] / rec["h68"]).to_numpy(), keep


def fund(sym):
    """SPY or QQQ in the same shape as one stock, from full 1-minute sessions."""
    m = data.load_minutes(sym)
    px = pd.DataFrame({"Open": m.o[:, 0], "High": m.h.max(1), "Low": m.l.min(1), "Close": m.c[:, -1]}, m.dates)
    rec = pd.DataFrame(replay(px, window=len(px)))
    at = m.dates.get_indexer(pd.DatetimeIndex(rec["d"]))
    h, now = rec["h68"].to_numpy()[:, None], m.c[at][:, [t - 1 for t in TIMES]]
    z, y = np.log(now / m.c[at - 1, -1][:, None]) / h, np.log(m.c[at, -1][:, None] / now) / h
    return sym, m.dates[at], z, y, (rec["r"] / rec["h68"]).to_numpy(), m.consecutive[at]


def load():
    files = {}
    for p in sorted(Path("stock_5min").glob("*/*.parquet")):
        if int(p.parent.name) <= data.check_end().year:
            files.setdefault(p.stem, []).append(p)
    early = NYSE.early_closes(NYSE.schedule("2017-01-01", data.check_end())).index
    with ProcessPoolExecutor(4) as pool:
        got = [r for r in pool.map(one, [(k, v, early) for k, v in files.items()], chunksize=4) if r]
    ev = data.read_parquet([EVENTS], "react_date", columns=["instrument", "react_date"])
    hits, out = 0, []
    for name, d, z, y, u, keep in got:
        react = d.isin(pd.DatetimeIndex(ev.loc[ev["instrument"] == name, "react_date"]).normalize())
        hits += react.any()
        out.append((name, d, z, y, u, keep & ~react))
    print(f"{len(out)} stocks, {hits} with earnings dates, {sum(o[5].sum() for o in out)} stock-days")
    return out


def fit(z, y):
    """a(t), b(t) by least squares, and the plain average a0(t)."""
    Z, Y = np.minimum(z**2, CAP_Z), np.minimum(y**2, CAP_Y)
    zm, ym = Z.mean(0), Y.mean(0)
    b = ((Z - zm) * (Y - ym)).mean(0) / ((Z - zm) ** 2).mean(0)
    return ym - b * zm, b, ym


def tv5(stocks):
    d = np.concatenate([s[1][s[5]] for s in stocks])
    z, y = (np.concatenate([s[i][s[5]] for s in stocks]) for i in (2, 3))
    year, base, test = pd.DatetimeIndex(d).year, np.full(z.shape, np.nan), np.full(z.shape, np.nan)
    for n in range(2019, year.max() + 1):
        past, now = year < n, year == n
        a, b, a0 = fit(z[past], y[past])
        base[now], test[now] = a0, np.maximum(a + b * np.minimum(z[now] ** 2, CAP_Z), 0.05 * a0)
    Y = np.minimum(y**2, CAP_Y)
    loss = lambda v: (np.log(v) + Y / v).mean(1)  # noqa: E731
    ok = year >= 2019
    by = pd.DataFrame({"d": d[ok], "gain": (loss(base) - loss(test))[ok], "base": loss(base)[ok]}).groupby("d").mean()
    return by["gain"], by["base"]


def said_and_happened(stocks, a, b):
    """Three ways to state the odds during the day, against what the close then did."""
    out = []
    for _, d, z, y, u, keep in stocks:
        size = np.abs(u)
        for i in np.where(keep)[0]:
            if i < BACK:
                continue
            past = np.sort(size[i - BACK : i])
            p = (BACK - np.searchsorted(past, FAR)) / BACK / 2
            wide = np.sqrt(np.maximum(a + b * np.minimum(z[i] ** 2, CAP_Z), 0.02 * a))
            for k in range(len(TIMES)):
                up, dn = y[i, k] >= FAR * wide[k], y[i, k] <= -FAR * wide[k]
                out.append((d[i], TIMES[k], abs(z[i, k]), *p, *((up + 0.0 + dn) / 2)))
    n = len(FAR)
    return pd.DataFrame(out, columns=["d", "time", "z", *(f"p{j}" for j in range(n)), *(f"h{j}" for j in range(n))])


def constants(stocks):
    """a, b and the average, as shares of a whole day's variance, fitted on discovery."""
    end = data.PERIODS["disc"][1]
    z, y = (np.concatenate([s[i][s[5] & (s[1] <= end)] for s in stocks]) for i in (2, 3))
    whole = float(np.minimum(np.concatenate([s[4][s[5] & (s[1] <= end)] for s in stocks]) ** 2, CAP_Y).mean())
    return tuple(v / whole for v in fit(z, y))


def check(stocks, a, b):
    df = said_and_happened(stocks, a, b)
    n = len(FAR)
    for name, (s, e) in data.PERIODS.items():
        x = df[(df["d"] >= s) & (df["d"] <= e)]
        for label, part in {"all": x, "first hour": x[x["time"] <= 60], "last hour": x[x["time"] >= 360],
                            "already moved 1.5x+": x[x["z"] >= 1.5]}.items():  # fmt: skip
            p, h = (part[[f"{c}{j}" for j in range(n)]].to_numpy().ravel() for c in "ph")
            t = pd.DataFrame({"p": p, "h": h}).groupby(pd.cut(p, BINS, include_lowest=True), observed=True).mean() * 100
            print(f"{name} {label:20s} said/happened  " + "  ".join(f"{q:.1f}/{w:.1f}" for q, w in t.to_numpy()))


def main():
    if sys.argv[1:] == ["check"]:
        stocks = load()
        a, b, avg = constants(stocks)
        print(pd.DataFrame({"time": TIMES, "a": a, "b": b, "avg": avg}).round(4).to_string(index=False))
        return check(stocks, a, b)
    if sys.argv[1:] == ["funds"]:
        return check([fund("SPY"), fund("QQQ")], *(np.array(v) for v in SITE))
    ledger.require(["TV5"])
    stocks = load()
    g, base = tv5(stocks)
    data.assert_clean(g.index)
    res = evaluate(g, base)
    print("TV5:", res[2])
    ledger.record({"TV5": res})


if __name__ == "__main__":
    main()
