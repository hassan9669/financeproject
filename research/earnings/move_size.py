"""Target 1 of PREREG_earnings.md: the size of the earnings move, against the website's earnings band.

y = squared market-adjusted reaction (x_ret^2). Baseline = the website's band: RMS of the stock's last 8 earnings
moves (at least 4), here on market-adjusted moves. Models predict the variance h with a log link (Gamma deviance,
which ranks forecasts like QLIKE). Only "before open" and "after close" events, only events where the baseline exists.

Protocol: variants are chosen on discovery (2017-2021, walk-forward by year), the best is refit on all of discovery,
frozen and scored once on validation (2022-2026). Pass: Diebold-Mariano on QLIKE, losses averaged by week, HAC t > 3.

Events: the top-500 table (research/earnings/events.py). Validation is printed only with --validate, so a rerun
for discovery never looks at 2022-2026 by accident.

    python -m research.earnings.move_size              # discovery walk-forward only
    python -m research.earnings.move_size --validate   # plus the frozen model's single validation score
"""
import argparse
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import GammaRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from research.common import DISCOVERY, T_CRIT, VALIDATION, alpaca_daily_closes, hac_tstat, verdict
from research.earnings.events import events_path

EVENTS = events_path()
TRIALS = Path("research/earnings_trials.csv")
FLOOR = 1e-6                     # squared moves below 0.1% are floored, so the log loss stays finite

FEATURES = {
    "recalibrated baseline": ["l_base8"],
    "baseline + volatility": ["l_base8", "l_rv20", "l_rv60", "l_spy20"],
    "baseline + volatility + history": ["l_base8", "l_base4", "l_last", "l_rv20", "l_rv60", "l_spy20", "after_close",
                                        "l_n"],
}


def realised(lc: np.ndarray, pos: np.ndarray, n: int) -> np.ndarray:
    """Mean squared daily log return over the n days ending at close index pos (inclusive)."""
    r2 = np.r_[np.nan, np.diff(lc) ** 2]
    cs = np.r_[0.0, np.nancumsum(r2)]
    lo = np.maximum(pos - n + 1, 1)
    return (cs[pos + 1] - cs[lo]) / (pos + 1 - lo)


def features() -> pd.DataFrame:
    ev = pd.read_parquet(EVENTS)
    ev = ev[ev["timing"].isin(["before open", "after close"])].sort_values("react_date").reset_index(drop=True)
    px = pd.read_parquet("stock_daily.parquet", columns=["t", "c", "instrument"],
                         filters=[("instrument", "in", list(ev["instrument"].unique()))])
    px["t"] = pd.to_datetime(px["t"]).dt.normalize()
    yesterday = (pd.Timestamp.today() - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    spy = np.log(alpaca_daily_closes(["SPY"], "2016-01-01", yesterday)["SPY"])
    spy_rv = pd.Series(realised(spy.to_numpy(), np.arange(len(spy)), 20), index=spy.index)

    parts = []
    for inst, g in ev.groupby("instrument", sort=False):
        p = px[px["instrument"] == inst].drop_duplicates("t").set_index("t")["c"].sort_index()
        lc = np.log(p.to_numpy())
        g = g.sort_values("react_date").copy()
        pos = p.index.searchsorted(g["pre_date"].to_numpy())
        g["rv20"], g["rv60"] = realised(lc, pos, 20), realised(lc, pos, 60)
        sq = g["x_ret"] ** 2
        past = sq.shift(1)                                    # only events before this one
        g["base8"] = np.sqrt(past.rolling(8, min_periods=4).mean())
        g["base4"] = np.sqrt(past.rolling(4, min_periods=4).mean())
        g["last"] = past.abs() ** 0.5
        g["n"] = np.arange(len(g))
        parts.append(g)
    df = pd.concat(parts).sort_values("react_date").reset_index(drop=True)
    df["spy20"] = spy_rv.reindex(df["pre_date"]).to_numpy()
    df = df.dropna(subset=["base8", "rv20", "rv60", "spy20"]).reset_index(drop=True)
    for c in ["base8", "base4", "last", "rv20", "rv60", "spy20"]:
        df[f"l_{c}"] = np.log(np.maximum(df[c] if c.startswith(("base", "last")) else np.sqrt(df[c]), 1e-4))
    df["after_close"] = (df["timing"] == "after close").astype(float)
    df["l_n"] = np.log1p(df["n"])
    df["y"] = np.maximum(df["x_ret"] ** 2, FLOOR)
    df["year"] = df["react_date"].dt.year
    df["week"] = df["react_date"].dt.to_period("W").dt.start_time
    return df


def qlike(y: np.ndarray, h: np.ndarray) -> np.ndarray:
    return y / h - np.log(y / h) - 1


def fit_predict(kind: str, cols: list[str], tr: pd.DataFrame, te: pd.DataFrame) -> np.ndarray:
    if kind == "linear":
        m = make_pipeline(StandardScaler(), GammaRegressor(alpha=1e-3, max_iter=1000))
    else:
        m = HistGradientBoostingRegressor(loss="gamma", max_iter=300, learning_rate=0.03, max_leaf_nodes=8,
                                          min_samples_leaf=100, l2_regularization=1.0, random_state=0)
    m.fit(tr[cols], tr["y"])
    return m.predict(te[cols])


def score(te: pd.DataFrame, h: np.ndarray) -> dict:
    y, hb = te["y"].to_numpy(), te["base8"].to_numpy() ** 2
    d = pd.Series(qlike(y, hb) - qlike(y, h)).groupby(te["week"].to_numpy()).mean()   # > 0: model beats baseline
    ax = te["x_ret"].abs().to_numpy()
    return dict(n=len(te), qlike_base=qlike(y, hb).mean(), qlike_model=qlike(y, h).mean(), gain=d.mean(),
                t=hac_tstat(d.to_numpy(), 4),
                cov68_base=(ax <= np.sqrt(hb)).mean(), cov95_base=(ax <= 1.96 * np.sqrt(hb)).mean(),
                cov68_model=(ax <= np.sqrt(h)).mean(), cov95_model=(ax <= 1.96 * np.sqrt(h)).mean())


def log_trial(target: str, name: str, kind: str, cols: list[str], s: dict) -> None:
    row = pd.DataFrame([dict(date=date.today().isoformat(), target=target, variant=name, model=kind,
                             features="|".join(cols), discovery_qlike=round(s["qlike_model"], 5),
                             discovery_gain=round(s["gain"], 5), discovery_t=round(s["t"], 2))])
    row.to_csv(TRIALS, mode="a", header=not TRIALS.exists(), index=False)


def validate_flag() -> bool:
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate", action="store_true", help="score the frozen choice once on validation 2022-2026")
    return ap.parse_known_args()[0].validate


def main():
    show_val = validate_flag()
    df = features()
    disc = df[df["year"].between(*DISCOVERY)]
    val = df[df["year"].between(*VALIDATION)]
    print(f"{len(df):,} events with a baseline: discovery {len(disc):,}, validation {len(val):,}")
    test_years = sorted(y for y in disc["year"].unique() if (disc["year"] < y).sum() >= 500)
    print(f"walk-forward test years: {test_years}\n")

    results = []
    for name, cols in FEATURES.items():
        for kind in ["linear", "boosting"]:
            if kind == "boosting" and len(cols) < 4:
                continue
            preds, tests = [], []
            for y in test_years:
                tr, te = disc[disc["year"] < y], disc[disc["year"] == y]
                preds.append(fit_predict(kind, cols, tr, te))
                tests.append(te)
            te = pd.concat(tests)
            s = score(te, np.concatenate(preds))
            log_trial("move size", name, kind, cols, s)
            results.append((name, kind, cols, s))
            print(f"{name:34s} {kind:8s}  QLIKE {s['qlike_model']:.4f} vs baseline {s['qlike_base']:.4f}  "
                  f"t {s['t']:5.2f}  95% band covers {s['cov95_model']:.1%} (baseline {s['cov95_base']:.1%})")

    name, kind, cols, _ = min(results, key=lambda r: r[3]["qlike_model"])
    if not show_val:
        print(f"\nbest on discovery: {name} ({kind}). Validation not run (--validate).")
        return
    print(f"\nfrozen: {name} ({kind}), refit on all of discovery, scored once on validation")
    s = score(val, fit_predict(kind, cols, disc, val))
    print(f"validation n={s['n']:,}: QLIKE {s['qlike_model']:.4f} vs baseline {s['qlike_base']:.4f}, "
          f"weekly DM t = {s['t']:.2f}")
    print(f"  68% band covers {s['cov68_model']:.1%} (baseline {s['cov68_base']:.1%}); "
          f"95% band covers {s['cov95_model']:.1%} (baseline {s['cov95_base']:.1%})")
    print(verdict(s["t"] > T_CRIT))


if __name__ == "__main__":
    main()
