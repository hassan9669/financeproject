"""Where does the CNN experiment fail? Diagnostics on the saved predictions of research/test_cnn_discovery.py.

No retraining of the CNN or GBM: everything here reads research/.cache/cnn_preds.parquet. Same rows, outcomes and
decile trade as the discovery script, so the numbers line up with its report.

Sections
1. All models side by side: IC, gross and net decile spread, break-even cost, quintile and rank-weighted spreads.
   Baselines on the same rows: 5-min, 30-min and 60-min reversal (minus past return), a ridge on the hand features
   (expanding walk-forward by year, like the CNN), and random scores.
2. By decision moment: IC, long leg and short leg vs the universe mean, net spread, volatility tilt of each leg.
3. By year: IC and net P&L.
4. Decile curves: mean excess return by score decile (is the information monotonic, one-tailed, humped?).
5. Cost grid: net P&L per day at several per-side costs.
6. Inference: HAC t over a few lag lengths, drop-one-year range, share of P&L from the best 1% of days, paired tests.
7. The yearly objective choices (classification vs regression) and their tail ICs.

Anything picked from these tables (a moment, a leg, a portfolio rule) is a choice made after seeing the validation
years: it needs fresh data, not another pass over 2022-2026.

    python -m research.cnn_diagnostics                 # validation 2022+
    python -m research.cnn_diagnostics --period wf     # walk-forward 2020-2021
    python -m research.cnn_diagnostics --path research/.cache/cnn_preds_synthetic.parquet --period all
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from research.common import hac_tstat
from research.test_cnn_discovery import COST_SIDE_BPS, FIRST_TEST, HAND, VAL_START

SIDE_COSTS = (0.0, 0.5, 1.0, 1.5, 2.5, 5.0)  # bps per side per leg; 4 sides per round trip
FOCUS = ("cnn", "gbm", "rev6", "ridge")


# ---------------- baselines ----------------
def ridge_scores(d: pd.DataFrame, lam: float = 10.0) -> np.ndarray:
    """Ridge on the standardized hand features (moment one-hot) for the scaled excess z, trained on all earlier years."""
    feats = [c for c in (f"h_{h}" for h in HAND) if c != "h_moment"]
    X = np.column_stack([d[feats].to_numpy(np.float64), *((d["moment"] == m).to_numpy(float) for m in range(3))])
    y, yr = d["z"].to_numpy(np.float64), d["year"].to_numpy()
    out = np.full(len(d), np.nan)
    for t in sorted(u for u in np.unique(yr) if u >= FIRST_TEST):
        tr, te = yr < t, yr == t
        mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
        Z = np.clip((X[tr] - mu) / sd, -5, 5)
        w = np.linalg.solve(Z.T @ Z + lam * np.eye(Z.shape[1]), Z.T @ (y[tr] - y[tr].mean()))
        out[te] = np.clip((X[te] - mu) / sd, -5, 5) @ w
    return out


def add_baselines(d: pd.DataFrame) -> dict:
    test = d["year"].to_numpy() >= FIRST_TEST
    only = lambda v: np.where(test, v, np.nan)  # noqa: E731
    return {"rev1": only(-d["h_r1"].to_numpy()), "rev6": only(-d["h_r6"].to_numpy()),
            "rev12": only(-d["h_r12"].to_numpy()), "ridge": ridge_scores(d),
            "random": only(np.random.default_rng(7).random(len(d)))}  # fmt: skip


# ---------------- per cross-section ----------------
def cross(d: pd.DataFrame, s: np.ndarray):
    """Per (date, moment): IC and gross spreads in bps; plus the decile curve of mean excess return."""
    x = d.assign(s=s)
    x = x[np.isfinite(x["s"])].sort_values(["gid", "s", "tie"])
    g = x.groupby("gid", sort=False)
    n, pos = g["s"].transform("size").to_numpy(), g.cumcount().to_numpy()
    k, k5 = np.maximum(n // 10, 1), np.maximum(n // 5, 1)
    r = x["r"].to_numpy()
    gid = x["gid"].to_numpy()

    def gmean(v):
        return pd.Series(v).groupby(gid).transform("mean").to_numpy()

    rs, rx = g["s"].rank(method="average").to_numpy(), g["excess"].rank(method="average").to_numpy()
    cs, cx = rs - gmean(rs), rx - gmean(rx)
    tot = pd.Series(np.abs(cs)).groupby(gid).transform("sum").to_numpy() / 2
    w = np.divide(cs, tot, out=np.zeros_like(cs), where=tot > 0)  # $1 long, $1 short; all-tied scores -> no position
    top, bot, top5, bot5 = pos >= n - k, pos < k, pos >= n - k5, pos < k5
    vol = x["h_vol60"].to_numpy()
    f = pd.DataFrame({"gid": gid, "r": r, "cs_cx": cs * cx, "cs2": cs**2, "cx2": cx**2, "wr": w * r,
                      "rt": np.where(top, r, np.nan), "rb": np.where(bot, r, np.nan),
                      "rt5": np.where(top5, r, np.nan), "rb5": np.where(bot5, r, np.nan),
                      "vt": np.where(top, vol, np.nan), "vb": np.where(bot, vol, np.nan), "v": vol})  # fmt: skip
    a = f.groupby("gid").agg(mu=("r", "mean"), cxy=("cs_cx", "sum"), cs2=("cs2", "sum"), cx2=("cx2", "sum"),
                             rankw=("wr", "sum"), rt=("rt", "mean"), rb=("rb", "mean"), rt5=("rt5", "mean"),
                             rb5=("rb5", "mean"), vt=("vt", "mean"), vb=("vb", "mean"), v=("v", "mean"))  # fmt: skip
    meta = x.groupby("gid")[["date", "moment", "year"]].first()
    per = pd.DataFrame({"date": meta["date"], "moment": meta["moment"], "year": meta["year"],
                        "ic": (a["cxy"] / np.sqrt(a["cs2"] * a["cx2"])).fillna(0.0),
                        "long": a["rt"] - a["mu"], "short": a["mu"] - a["rb"], "d10": a["rt"] - a["rb"],
                        "q5": a["rt5"] - a["rb5"], "rankw": a["rankw"],
                        "vtilt_long": a["vt"] / a["v"], "vtilt_short": a["vb"] / a["v"]})  # fmt: skip
    dec = pd.DataFrame({"gid": gid, "b": pos * 10 // n, "ex": x["excess"].to_numpy() * 1e4})
    curve = dec.groupby(["gid", "b"])["ex"].mean().groupby("b").mean()
    return per, curve


def daily(per: pd.DataFrame, col: str, side: float = COST_SIDE_BPS) -> pd.Series:
    v = per[col] - (4 * side if col != "ic" else 0.0)
    return v.groupby(per["date"]).mean() if col == "ic" else v.groupby(per["date"]).sum()


def fmt_t(series: pd.Series, lags: int = 5) -> float:
    return hac_tstat(series.to_numpy(), lags) if len(series) > lags + 2 else np.nan


# ---------------- report ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", default="research/.cache/cnn_preds.parquet")
    ap.add_argument("--period", choices=["val", "wf", "all"], default="val")
    args = ap.parse_args()
    path = Path(args.path)
    d = pd.read_parquet(path)
    d["tie"] = np.random.default_rng(12345).random(len(d))
    d["r"] = np.expm1(d["fwd"]) * 1e4
    scores = {c[2:]: d[c].to_numpy() for c in d.columns if c.startswith("s_")}
    scores.update(add_baselines(d))

    yr = d["year"].to_numpy()
    lo, hi = {"val": (VAL_START, 9999), "wf": (FIRST_TEST, VAL_START - 1), "all": (FIRST_TEST, 9999)}[args.period]
    m = (yr >= lo) & (yr <= hi)
    d = d[m].reset_index(drop=True)
    scores = {k: v[m] for k, v in scores.items()}
    res = {k: cross(d, v) for k, v in scores.items()}
    per = {k: p for k, (p, _) in res.items()}
    span = f"{d['date'].min().date()} to {d['date'].max().date()}, {d['date'].nunique()} days"
    print(f"{path.name}: {span}, {len(d):,} rows, {d['gid'].nunique():,} cross-sections, "
          f"median {d.groupby('gid').size().median():.0f} stocks each")
    print("All spreads in bps per $1 long + $1 short; daily = sum of the 3 trades. Net = decile spread minus "
          f"{4 * COST_SIDE_BPS:.0f} bps per trade.")

    print("\n1. MODELS")
    print(f"{'model':8s}{'IC':>8s}{'IC t':>7s}{'gross/tr':>10s}{'net/day':>9s}{'net t':>7s}{'b-e side':>10s}"
          f"{'q5 gr/tr':>10s}{'rankw/tr':>10s}")
    for k, p in per.items():
        ic, net = daily(p, "ic"), daily(p, "d10")
        print(f"{k:8s}{ic.mean():+8.4f}{fmt_t(ic):+7.2f}{p['d10'].mean():+10.2f}{net.mean():+9.2f}{fmt_t(net):+7.2f}"
              f"{p['d10'].mean() / 4:+10.2f}{p['q5'].mean():+10.2f}{p['rankw'].mean():+10.2f}")
    print("b-e side: break-even cost per side per leg (the script assumes 1.5). rankw: rank-weighted, whole universe.")

    print("\n2. BY DECISION MOMENT (per trade; HAC t over days; vol tilt = leg's mean vol60 / universe's)")
    print(f"{'model':8s}{'time':>7s}{'IC':>8s}{'IC t':>7s}{'long':>8s}{'short':>8s}{'gross':>8s}{'net':>8s}{'net t':>7s}"
          f"{'vtilt L':>9s}{'vtilt S':>9s}")
    for k in FOCUS:
        p = per[k]
        for mo, lab in enumerate(["11:05", "12:35", "14:05"]):
            q = p[p["moment"] == mo]
            ic = q.set_index("date")["ic"]
            net = q.set_index("date")["d10"] - 4 * COST_SIDE_BPS
            print(f"{k:8s}{lab:>7s}{ic.mean():+8.4f}{fmt_t(ic):+7.2f}{q['long'].mean():+8.2f}{q['short'].mean():+8.2f}"
                  f"{q['d10'].mean():+8.2f}{net.mean():+8.2f}{fmt_t(net):+7.2f}{q['vtilt_long'].mean():9.2f}"
                  f"{q['vtilt_short'].mean():9.2f}")

    print("\n3. BY YEAR (IC / net bps per day)")
    years = sorted(d["year"].unique())
    print(f"{'model':8s}" + "".join(f"{y:>16d}" for y in years))
    for k in (*FOCUS, "rev1", "rev12"):
        p = per[k]
        cells = []
        for y in years:
            q = p[p["year"] == y]
            cells.append(f"{daily(q, 'ic').mean():+.4f}/{daily(q, 'd10').mean():+6.1f}")
        print(f"{k:8s}" + "".join(f"{c:>16s}" for c in cells))

    print("\n4. DECILE CURVES (mean excess return, bps over the holding hour; decile 10 = highest score)")
    curves = pd.DataFrame({k: res[k][1] for k in (*FOCUS, "rev1", "random")})
    curves.index = curves.index + 1
    print(curves.round(2).to_string())

    print("\n5. COST GRID (net bps per day, t in brackets; cost per side per leg)")
    print(f"{'model':8s}" + "".join(f"{c:>14.1f}" for c in SIDE_COSTS))
    for k in FOCUS:
        cells = []
        for c in SIDE_COSTS:
            v = daily(per[k], "d10", c)
            cells.append(f"{v.mean():+7.2f} ({fmt_t(v):+.1f})")
        print(f"{k:8s}" + "".join(f"{c:>14s}" for c in cells))

    print("\n6. INFERENCE")
    print(f"{'model':8s}{'IC t L1':>9s}{'L5':>7s}{'L20':>7s}{'drop-1-yr IC t':>18s}{'net t L20':>11s}{'top1% days':>12s}")
    for k in FOCUS:
        ic, net = daily(per[k], "ic"), daily(per[k], "d10")
        yrs = pd.to_datetime(ic.index).year
        drop = [fmt_t(ic[yrs != y]) for y in np.unique(yrs)] if len(np.unique(yrs)) > 1 else [np.nan]
        top = net.sort_values(ascending=False)
        share = top.iloc[: max(1, len(top) // 100)].sum() / net.sum() if net.sum() != 0 else np.nan
        print(f"{k:8s}{fmt_t(ic, 1):+9.2f}{fmt_t(ic, 5):+7.2f}{fmt_t(ic, 20):+7.2f}"
              f"{f'{min(drop):+.2f} to {max(drop):+.2f}':>18s}{fmt_t(net, 20):+11.2f}{share:12.2f}")
    print("top1% days: share of total net P&L from the best 1% of days (above 1 means the rest of the days lose).")
    for a_, b_ in [("cnn", "gbm"), ("cnn", "rev6"), ("cnn", "ridge"), ("gbm", "ridge")]:
        di = (daily(per[a_], "ic") - daily(per[b_], "ic")).dropna()
        dp = (daily(per[a_], "d10") - daily(per[b_], "d10")).dropna()
        print(f"  paired {a_} - {b_}: IC {di.mean():+.4f} (t {fmt_t(di):+.2f}), net {dp.mean():+.2f} bps/day "
              f"(t {fmt_t(dp):+.2f})")

    ch = path.with_suffix(".choice.csv")
    if ch.exists():
        print("\n7. OBJECTIVE CHOICES (tail IC on the last 10% of training dates)")
        print(pd.read_csv(ch).round(4).to_string(index=False))


if __name__ == "__main__":
    main()
