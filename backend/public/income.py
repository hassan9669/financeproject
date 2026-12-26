"""Next quarter's revenue and net income from SEC XBRL (research/public/earnings_forecast.py, PREREG_public.md P2).

Net income: gradient boosting on the company's last four year-on-year changes, margins, what its industry has already
reported, and size. It beat the best simple rule in 2022 to mid-2025 (t 7.4, median miss 4.0% of a quarter's revenue
against 5.4%). Revenue: the model stopped beating the simple rule after mid-2025, so the simple rule is what is used:
last year's quarter grown at the latest year-on-year rate.
"""

from pathlib import Path

import numpy as np
import pandas as pd

MODEL = Path(__file__).with_name("income_model.joblib")
FORMS = {"10-Q", "10-K", "10-Q/A", "10-K/A", "10-KT", "10-QT"}
FLOWS = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet",
                "RevenuesNetOfInterestExpense"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "gross": ["GrossProfit"],
    "operating": ["OperatingIncomeLoss"],
}  # fmt: skip
FEATURES = ["g1", "g2", "g3", "g4", "d1", "d2", "d3", "d4", "margin1", "margin4", "ind_g", "ind_d", "size"]
CLIP = {"revenue": 1.0, "net_income": 0.5}
INDUSTRY_DAYS = 100  # how recently a peer must have reported to count
STALE_DAYS = 200  # a company this long past its last quarter end gets no forecast


# ---- quarters out of XBRL facts --------------------------------------------------------------------------


def frame(units: list[dict]) -> pd.DataFrame:
    """One concept's reported values, first filing of each period only."""
    df = pd.DataFrame([u for u in units if u.get("form") in FORMS])
    if df.empty:
        return df
    for c in ("start", "end", "filed"):
        df[c] = pd.to_datetime(df[c]) if c in df else pd.NaT
    return df.sort_values("filed").drop_duplicates(["start", "end"])


def quarters(df: pd.DataFrame) -> pd.DataFrame:
    """Discrete quarters (start, end, val, filed) of one concept, with Q4 derived from the annual figure."""
    df = df[df["start"].notna()]
    days = (df["end"] - df["start"]).dt.days
    q = df[days.between(80, 100)].drop_duplicates("end")
    rows = list(q[["start", "end", "val", "filed"]].itertuples(index=False, name=None))
    ends = set(q["end"])
    for a in df[days.between(350, 380)].itertuples():
        inside = q[(q["start"] >= a.start - pd.Timedelta(days=7)) & (q["end"] < a.end - pd.Timedelta(days=60))]
        if len(inside) == 3 and not any(abs((a.end - e).days) <= 7 for e in ends):
            rows.append((inside["end"].max(), a.end, a.val - inside["val"].sum(), max(a.filed, inside["filed"].max())))
    return pd.DataFrame(rows, columns=["start", "end", "val", "filed"])


def pick(df: pd.DataFrame, item: str) -> pd.DataFrame:
    """The company's main concept for an item: the one with the most quarters, ties to the preferred name."""
    d = df[df["item"] == item]
    order = {c: i for i, c in enumerate(FLOWS[item])}
    counts = d.groupby("concept")["end"].nunique()
    if counts.empty:
        return d
    best = min(counts.index, key=lambda c: (-counts[c], order[c]))
    return d[d["concept"] == best].sort_values("end").drop_duplicates("end")


def company_quarters(facts: dict) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """(revenue, net income) quarters of one company, or None with under nine of either."""
    gaap, parts = facts.get("facts", {}).get("us-gaap", {}), []
    for item in ("revenue", "net_income"):
        for c in FLOWS[item]:
            df = frame(gaap.get(c, {}).get("units", {}).get("USD", []))
            q = quarters(df) if not df.empty else df
            if not q.empty:
                parts.append(q.assign(item=item, concept=c, val=q["val"].astype(float)))
    if not parts:
        return None
    df = pd.concat(parts, ignore_index=True)
    rev, ni = pick(in_use(df, "revenue"), "revenue"), pick(in_use(df, "net_income"), "net_income")
    return (rev, ni) if len(rev) >= 9 and len(ni) >= 9 else None


def in_use(df: pd.DataFrame, item: str) -> pd.DataFrame:
    """Only the concepts the company still reports: most moved revenue to a new tag in 2018 and left the old one behind.
    The P2 test ran without this step, so it covered fewer companies than get a forecast here."""
    d = df[df["item"] == item]
    return d[d.groupby("concept")["end"].transform("max") >= d["end"].max() - pd.Timedelta(days=100)]


# ---- features --------------------------------------------------------------------------------------------


def near(ends: np.ndarray, target: np.datetime64, lo: int, hi: int) -> int:
    """Index of the quarter ending lo to hi days before target, or -1."""
    lag = (target - ends) / np.timedelta64(1, "D")
    i = np.where((lag >= lo) & (lag <= hi))[0]
    return int(i[-1]) if len(i) else -1


def changes(q: pd.DataFrame, scale: pd.Series | None) -> dict:
    """Quarter end -> (year-on-year change, day public, year-ago value, value). Log change, or change over `scale`."""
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


def company_rows(rev: pd.DataFrame, ni: pd.DataFrame, upcoming: np.datetime64 | None = None) -> list[dict]:
    """One row per quarter: its own outcome and what was known on its last day. `upcoming` adds a quarter that has
    not been reported and returns that row alone."""
    r = rev.set_index("end")["val"]
    if upcoming is not None:
        r = r.reindex(r.index.union([pd.Timestamp(upcoming)]))
    # average revenue of the four quarters before each quarter: the scale for income changes
    scale = r.shift(1).rolling(4, min_periods=3).mean()
    g, d = changes(rev, None), changes(ni, scale)
    margin = (ni.set_index("end")["val"] / r.where(r > 0)).to_dict()
    filed = {"r": rev.set_index("end")["filed"].to_dict(), "n": ni.set_index("end")["filed"].to_dict()}
    known = sorted(set(g) | set(d))
    ends = np.array([*known, upcoming] if upcoming is not None else known)
    rows = []
    for e in ends if upcoming is None else ends[-1:]:
        row = {"end": e, "g0": np.nan, "d0": np.nan}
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
    return rows


def recent_changes(rev: pd.DataFrame, ni: pd.DataFrame, n: int = 3) -> list[dict]:
    """The last few year-on-year changes with their filing days, stored so peers can use them."""
    return [
        {
            "g": _num(r["g0"]), "g_filed": _day(r.get("rev_filed")),
            "d": _num(r["d0"]), "d_filed": _day(r.get("ni_filed")),
        }
        for r in company_rows(rev, ni)[-n:]
    ]  # fmt: skip


def industry(peers: list[list[dict]], end: pd.Timestamp) -> dict:
    """Median change among peers that reported in the 100 days before `end`, by at least three of them."""
    out = {}
    for name in ("g", "d"):
        vals = [
            c[name] for changes_ in peers for c in changes_
            if c[name] is not None and c[f"{name}_filed"]
            and end - pd.Timedelta(days=INDUSTRY_DAYS) < pd.Timestamp(c[f"{name}_filed"]) <= end
        ]  # fmt: skip
        out[f"ind_{name}"] = float(np.median(np.clip(vals, -1, 1))) if len(vals) >= 3 else np.nan
    return out


def next_quarter(rev: pd.DataFrame, ni: pd.DataFrame, today: pd.Timestamp) -> np.datetime64 | None:
    """The end of the first quarter not reported yet: a year after the quarter that followed the year-ago one."""
    ends = ni["end"].to_numpy()
    last = ends[-1]
    if (today - pd.Timestamp(last)).days > STALE_DAYS or rev["end"].iloc[-1] != ni["end"].iloc[-1]:
        return None
    j = near(ends, last, 350, 380)
    if j < 0 or j + 1 >= len(ends) or not 80 <= (ends[j + 1] - ends[j]) / np.timedelta64(1, "D") <= 105:
        return None
    ago = pd.Timestamp(ends[j + 1])
    # quarters that end on a weekday rather than a month's last day run in whole weeks
    return (ago + (pd.DateOffset(years=1) if ago.is_month_end else pd.Timedelta(days=364))).to_datetime64()


def outlook(rev: pd.DataFrame, ni: pd.DataFrame, peers: list[list[dict]], model, today: pd.Timestamp) -> dict | None:
    """The forecast for the next unreported quarter, in dollars."""
    end = next_quarter(rev, ni, today)
    if end is None:
        return None
    row = company_rows(rev, ni, end)[0] | industry(peers, pd.Timestamp(end))
    ago = {}
    for name, q in (("revenue", rev), ("net_income", ni)):
        j = near(q["end"].to_numpy(), end, 350, 380)
        ago[name] = float(q["val"].iloc[j]) if j >= 0 else None
    if ago["net_income"] is None or not row["scale"] > 0:
        return None
    x = pd.DataFrame([row])[FEATURES].astype(float).clip(-3, 30)
    change = float(np.clip(model.predict(x)[0], -CLIP["net_income"], CLIP["net_income"]))
    grown = (
        ago["revenue"] * float(np.exp(np.clip(row["g1"], -1, 1))) if ago["revenue"] and np.isfinite(row["g1"]) else None
    )
    return {
        "end": pd.Timestamp(end).date().isoformat(),
        "net_income": ago["net_income"] + change * float(row["scale"]),
        "net_income_ago": ago["net_income"],
        "revenue": grown,
        "revenue_ago": ago["revenue"],
        "scale": float(row["scale"]),
    }


def _num(v) -> float | None:
    return None if v is None or not np.isfinite(v) else round(float(v), 5)


def _day(v) -> str | None:
    return None if v is None or pd.isna(v) else pd.Timestamp(v).date().isoformat()
