"""Quarterly and point-in-time company figures from cached SEC XBRL facts, each with the day it was first filed.

One long table, research/.cache/public/xbrl.parquet: cik, item, concept, start, end, val, filed. First-filed values only,
so later restatements never leak. A missing Q4 is the year minus its three quarters, public when the 10-K is.

    python -m research.public.xbrl
"""

import json
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

SEC_CACHE = Path("research/.cache/sec")
CACHE = Path("research/.cache/public")
OUT = CACHE / "xbrl.parquet"
FORMS = {"10-Q", "10-K", "10-Q/A", "10-K/A", "10-KT", "10-QT"}
FLOWS = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet",
                "RevenuesNetOfInterestExpense"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "gross": ["GrossProfit"],
    "operating": ["OperatingIncomeLoss"],
}  # fmt: skip
YEARLY = {"cfo": ["NetCashProvidedByUsedInOperatingActivities"], "ni_year": ["NetIncomeLoss"]}
POINTS = {"assets": ["Assets"], "equity": ["StockholdersEquity"]}
COLS = ["item", "concept", "start", "end", "val", "filed"]


def _frame(units: list[dict]) -> pd.DataFrame:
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


def company(path: Path) -> pd.DataFrame:
    facts = json.loads(path.read_text()).get("facts", {})
    gaap, parts = facts.get("us-gaap", {}), []

    def add(item, concept, df):
        if not df.empty:
            parts.append(df.assign(item=item, concept=concept)[COLS])

    usd = lambda c: _frame(gaap.get(c, {}).get("units", {}).get("USD", []))  # noqa: E731
    for item, concepts in FLOWS.items():
        for c in concepts:
            df = usd(c)
            if not df.empty:
                add(item, c, quarters(df))
    for item, concepts in YEARLY.items():
        for c in concepts:
            df = usd(c)
            if not df.empty:
                add(item, c, df[(df["end"] - df["start"]).dt.days.between(350, 380)])
    for item, concepts in POINTS.items():
        for c in concepts:
            add(item, c, usd(c))
    for tax, c in (("dei", "EntityCommonStockSharesOutstanding"), ("us-gaap", "CommonStockSharesOutstanding")):
        units = facts.get(tax, {}).get(c, {}).get("units", {}).get("shares")
        if units:
            df = pd.DataFrame(units)
            df["end"], df["filed"] = pd.to_datetime(df["end"]), pd.to_datetime(df["filed"])
            df = df.drop_duplicates(["end", "filed", "val"]).groupby(["filed", "end"], as_index=False)["val"].sum()
            add("shares", c, df.sort_values("end").drop_duplicates("filed", keep="last").assign(start=pd.NaT))
            break
    if not parts:
        return pd.DataFrame()
    return pd.concat(parts, ignore_index=True).assign(cik=int(re.findall(r"\d+", path.stem)[0]))


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    paths = sorted(SEC_CACHE.glob("facts_*.json"))
    with ProcessPoolExecutor(3) as ex:
        parts = [p for p in ex.map(company, paths, chunksize=10) if not p.empty]
    df = pd.concat(parts, ignore_index=True)
    df["val"] = df["val"].astype(float)
    df.to_parquet(OUT, index=False)
    print(f"{len(df):,} rows, {df['cik'].nunique()} companies of {len(paths)}")
    print(df.groupby("item").agg(rows=("val", "size"), companies=("cik", "nunique"), first=("filed", "min")).to_string())


if __name__ == "__main__":
    main()
