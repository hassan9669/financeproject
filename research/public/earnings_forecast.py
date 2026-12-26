"""P2 of PREREG_public.md: next quarter's revenue and net income from SEC XBRL, against seasonal rules of thumb.

    python -m research.public.earnings_forecast              # discovery, walk-forward 2017-2021
    python -m research.public.earnings_forecast --validate   # plus the frozen choice on 2022-01 to 2025-06, once
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from research.public import xbrl
from research.public.score import DISC, VAL, log_trial, paired, passed, validate_flag

CLIP = {"revenue": 1.0, "net_income": 0.5}
PANEL = xbrl.CACHE / "earnings_panel.parquet"
FEATURES = ["g1", "g2", "g3", "g4", "d1", "d2", "d3", "d4", "margin1", "margin4", "ind_g", "ind_d", "size"]


def near(ends: np.ndarray, target: np.datetime64, lo: int, hi: int) -> int:
    """Index of the quarter ending lo to hi days before target, or -1."""
    lag = (target - ends) / np.timedelta64(1, "D")
    i = np.where((lag >= lo) & (lag <= hi))[0]
    return int(i[-1]) if len(i) else -1


def changes(q: pd.DataFrame, scale: pd.Series | None) -> dict:
    """Quarter end -> (year-on-year change, day it became public). Log change, or change over `scale`."""
    ends, val, filed, out = q["end"].to_numpy(), q["val"].to_numpy(), q["filed"].to_numpy(), {}
    for i, e in enumerate(ends):
        j = near(ends, e, 350, 380)
        if j < 0:
            continue
        if scale is None:
            if val[i] <= 0 or val[j] <= 0:
                continue
            out[e] = (np.log(val[i] / val[j]), max(filed[i], filed[j]), val[j], val[i])
        else:
            s = scale.get(pd.Timestamp(e), np.nan)
            if not s > 0:
                continue
            out[e] = ((val[i] - val[j]) / s, max(filed[i], filed[j]), val[j], val[i])
    return out


def pick(df: pd.DataFrame, item: str) -> pd.DataFrame:
    """The company's main concept for an item: the preferred one, continued by others only where it has no value."""
    d = df[df["item"] == item]
    order = {c: i for i, c in enumerate(xbrl.FLOWS[item])}
    counts = d.groupby("concept")["end"].nunique()
    if counts.empty:
        return d
    best = min(counts.index, key=lambda c: (-counts[c], order[c]))
    return d[d["concept"] == best].sort_values("end").drop_duplicates("end")


def panel() -> pd.DataFrame:
    if PANEL.exists():
        return pd.read_parquet(PANEL)
    x = pd.read_parquet(xbrl.OUT)
    x = x[x["item"].isin(["revenue", "net_income"])]
    rows = []
    for cik, df in x.groupby("cik"):
        path = Path(f"research/.cache/sec/subm_{cik}.json")
        sic = json.loads(path.read_text()).get("sic") if path.exists() else None
        rev, ni = pick(df, "revenue"), pick(df, "net_income")
        if len(rev) < 9 or len(ni) < 9:
            continue
        r = rev.set_index("end")["val"]
        # average revenue of the four quarters before each quarter: the scale for income changes
        scale = r.shift(1).rolling(4, min_periods=3).mean()
        g, d = changes(rev, None), changes(ni, scale)
        margin = (ni.set_index("end")["val"] / r.where(r > 0)).to_dict()
        filed = {"r": rev.set_index("end")["filed"].to_dict(), "n": ni.set_index("end")["filed"].to_dict()}
        ends = np.array(sorted(set(g) | set(d)))
        for e in ends:
            row = {"cik": cik, "sic2": (sic or "")[:2], "end": e, "g0": np.nan, "d0": np.nan}
            if e in g:
                row |= {"g0": g[e][0], "rev_ago": g[e][2], "rev": g[e][3], "rev_filed": filed["r"][pd.Timestamp(e)]}
            if e in d:
                row |= {"d0": d[e][0], "ni_ago": d[e][2], "ni": d[e][3], "ni_filed": filed["n"][pd.Timestamp(e)]}
            row["scale"] = scale.get(pd.Timestamp(e), np.nan)
            for k in range(1, 5):
                i = near(ends, e, 91 * k - 12, 91 * k + 12)
                p = ends[i] if i >= 0 else None
                for name, src in (("g", g), ("d", d)):  # only what was filed by the quarter's last day
                    row[f"{name}{k}"] = src[p][0] if p in src and src[p][1] <= e else np.nan
                if k in (1, 4):
                    row[f"margin{k}"] = margin.get(pd.Timestamp(p), np.nan) if p is not None else np.nan
            row["size"] = np.log(row["scale"]) if row["scale"] > 0 else np.nan
            rows.append(row)
    df = pd.DataFrame(rows)
    # what the rest of the industry has already reported: each company's latest change public in the last 100 days
    for name, filed in (("g", "rev_filed"), ("d", "ni_filed")):
        out = np.full(len(df), np.nan)
        for _, grp in df.groupby("sic2"):
            known = grp.dropna(subset=[f"{name}0", filed])
            kf, kv, kc = known[filed].to_numpy(), known[f"{name}0"].clip(-1, 1).to_numpy(), known["cik"].to_numpy()
            for i, e, c in zip(grp.index, grp["end"].to_numpy(), grp["cik"].to_numpy(), strict=True):
                m = (kf <= e) & (kf > e - np.timedelta64(100, "D")) & (kc != c)
                if m.sum() >= 3:
                    out[i] = np.median(kv[m])
        df[f"ind_{name}"] = out
    df.to_parquet(PANEL, index=False)
    return df


def models(kind: str):
    if kind == "ridge":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), RidgeCV(np.logspace(0, 4, 9)))
    return HistGradientBoostingRegressor(loss="absolute_error", max_iter=300, learning_rate=0.04, max_leaf_nodes=12,
                                         min_samples_leaf=80, l2_regularization=1.0, random_state=0)  # fmt: skip


def predictions(df: pd.DataFrame, y: str, lag1: str, filed: str, clip: float, years: range) -> pd.DataFrame:
    """Every rule's forecast for each year, models fitted on quarters filed before that year began."""
    d = df.dropna(subset=[y, lag1, filed]).copy()
    d["target"] = d[y].clip(-clip, clip)
    parts = []
    for yr in years:
        start = pd.Timestamp(yr, 1, 1)
        tr, te = d[d[filed] < start], d[d[filed].dt.year == yr].copy()
        if te.empty:
            continue
        te["same as last year"] = 0.0
        te["last year plus last change"] = te[lag1]
        for kind in ("ridge", "boosting"):
            te[kind] = models(kind).fit(tr[FEATURES].clip(-3, 30), tr["target"]).predict(te[FEATURES].clip(-3, 30))
        parts.append(te)
    return pd.concat(parts)


RULES = ["same as last year", "last year plus last change"]


def run(show_val: bool) -> None:
    df = panel()
    print(f"{len(df):,} company-quarters, {df['cik'].nunique()} companies")
    for item, y, lag1, filed in (("revenue", "g0", "g1", "rev_filed"), ("net_income", "d0", "d1", "ni_filed")):
        clip = CLIP[item]
        p = predictions(df, y, lag1, filed, clip, range(2017, 2027 if show_val else 2022))
        loss = {k: (p[y] - p[k]).abs().clip(upper=clip) for k in (*RULES, "ridge", "boosting")}
        disc = p[filed].between(*DISC)
        base = min(RULES, key=lambda k: loss[k][disc].mean())
        print(f"\n{item}: discovery n={disc.sum():,}, best simple rule: {base}")
        for k in loss:
            s = paired(loss[base][disc], loss[k][disc], p[filed][disc])
            print(f"  {k:28s} loss {s['model']:.4f}  gain {s['gain']:+.4f}  t {s['t']:+.2f}")
            log_trial(f"P2 {item}", k, "discovery", s)
        best = min(("ridge", "boosting"), key=lambda k: loss[k][disc].mean())
        if not show_val:
            print(f"  frozen: {best}. Validation not opened.")
            continue
        for name, m in (("validation", p[filed].between(*VAL)), ("after 2025-06, described only", p[filed] > VAL[1])):
            s = paired(loss[base][m], loss[best][m], p[filed][m])
            med = [(p[y] - p[k])[m].abs().median() for k in (base, best)]
            within = (p[y] - p[best])[m].abs()
            print(f"  {name}: {best} n={s['n']:,} loss {s['model']:.4f} vs {s['base']:.4f}, t {s['t']:+.2f}, "
                  f"median miss {med[1]:.3f} vs {med[0]:.3f}, 80% of misses under {within.quantile(0.8):.3f}"
                  + (f"  {passed(s['t'])}" if name == "validation" else ""))  # fmt: skip
            log_trial(f"P2 {item}", best, name.split(",")[0], s)


if __name__ == "__main__":
    run(validate_flag())
