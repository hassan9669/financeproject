"""Non-price feature families for the earnings model (PREREG_earnings.md, build order step 3).

Every feature is as of ASOF = pre_date - 10 calendar days, on or before the start of the 5-session run-up, so one
table serves all three targets (move size, run-up, reaction) with nothing from after the decision. Each source row
carries the date it became public, and only rows public on or before ASOF are used:

  fund     SEC companyfacts (XBRL), by each value's `filed` date; first-filed values only, so restatements never leak.
           rev_yoy (log revenue growth, latest quarter vs a year earlier), rev_accel (change in rev_yoy from the
           quarter before), margin_chg (operating margin vs a year earlier), sue_last and sue_mean4 (seasonal SUE, as
           in surprise.py), eps_unc (sd of seasonal EPS changes / price), accruals ((net income - operating cash flow)
           / assets, latest 10-K)
  short    FINRA consolidated short interest (twice a month, free history from December 2017). Public about 8
           business days after settlement; taken as settlement + 14 calendar days. si_pct (short interest / shares
           outstanding from companyfacts), l_dtc (log days to cover), si_chg (log change over two reports)
  insider  SEC Form 3/4/5 quarterly data sets, by filing date. Open-market purchases (code P) and sales (code S) by
           officers, directors and 10% owners over 90 and 180 days: net value / 252-day dollar volume, buyer count

    python -m research.earnings.features                 # all families
    python -m research.earnings.features --only fund     # one family (each is cached separately)
"""

import argparse
import io
import json
import os
import re
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from research.earnings import events as E
from research.earnings.surprise import facts, quarterly_eps, sue

ASOF_DAYS = 10
FORMS = ["10-Q", "10-K", "10-Q/A", "10-K/A"]
CACHE = Path("research/.cache")
FINRA_URL = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"
SI_LAG_DAYS = 14
FORM345_INDEX = "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets"

REVENUE = ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
           "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet"]  # fmt: skip


def out_path(family: str) -> Path:
    return CACHE / f"earnings_feat_{family}_top{E.TOP}.parquet"


def load_events() -> pd.DataFrame:
    ev = pd.read_parquet(E.events_path())
    ev = ev[ev["timing"].isin(["before open", "after close"])].sort_values("react_date").reset_index(drop=True)
    ev["asof"] = ev["pre_date"] - pd.Timedelta(days=ASOF_DAYS)
    return ev


def last_known(known: np.ndarray, asof: np.ndarray) -> np.ndarray:
    """Index of the last row public on or before each asof (known sorted ascending); -1 if none."""
    return np.searchsorted(known, asof, side="right") - 1


def prices(ev: pd.DataFrame) -> pd.DataFrame:
    """Close and 252-day dollar volume at each event's asof (last trading day on or before it)."""
    px = pd.read_parquet("stock_daily.parquet", columns=["t", "c", "dv252", "instrument"],
                         filters=[("instrument", "in", list(ev["instrument"].unique()))])  # fmt: skip
    px["t"] = pd.to_datetime(px["t"]).dt.normalize()
    px = px.drop_duplicates(["instrument", "t"]).sort_values("t")
    left = ev[["instrument", "asof"]].reset_index().sort_values("asof")
    m = pd.merge_asof(left, px, left_on="asof", right_on="t", by="instrument")
    return m.set_index("index").sort_index()[["c", "dv252"]]


# ---------------- fundamentals ----------------
def quarterly(js: dict, concepts: list[str], unit: str = "USD") -> pd.DataFrame:
    """Quarterly flow values (end, val, filed), first filed, Q4 derived from the annual figure minus three quarters."""
    gaap = js.get("facts", {}).get("us-gaap", {})
    rows = [pd.DataFrame(gaap[c]["units"][unit]) for c in concepts if unit in gaap.get(c, {}).get("units", {})]
    if not rows:
        return pd.DataFrame(columns=["end", "val", "filed"])
    df = pd.concat(rows, ignore_index=True)
    df = df[df["form"].isin(FORMS) & df["start"].notna()].copy()
    for c in ["start", "end", "filed"]:
        df[c] = pd.to_datetime(df[c])
    df["days"] = (df["end"] - df["start"]).dt.days
    first = df.sort_values("filed").drop_duplicates(["start", "end"])
    qs = first[first["days"].between(80, 100)].drop_duplicates("end")
    out = {r.end: (r.val, r.filed) for r in qs.itertuples()}
    for a in first[first["days"].between(350, 380)].itertuples():
        inside = qs[(qs["start"] >= a.start) & (qs["end"] < a.end)]
        if len(inside) == 3 and a.end not in out:
            out[a.end] = (a.val - inside["val"].sum(), max(a.filed, inside["filed"].max()))
    return pd.DataFrame([(e, v, f) for e, (v, f) in out.items()], columns=["end", "val", "filed"]).sort_values("end")


def annual(js: dict, concept: str, unit: str = "USD") -> pd.DataFrame:
    u = js.get("facts", {}).get("us-gaap", {}).get(concept, {}).get("units", {}).get(unit)
    if not u:
        return pd.DataFrame(columns=["end", "val", "filed"])
    df = pd.DataFrame(u)
    df = df[df["form"].isin(FORMS)].copy()
    for c in ["end", "filed"]:
        df[c] = pd.to_datetime(df[c])
    if "start" in df:  # flows: full fiscal years only
        df = df[df["start"].notna()]
        df = df[(df["end"] - pd.to_datetime(df["start"])).dt.days.between(350, 380)]
    return df.sort_values("filed").drop_duplicates("end")[["end", "val", "filed"]].sort_values("end")


def shares_out(js: dict) -> pd.DataFrame:
    """Shares outstanding (cover page, else balance sheet) with filing dates."""
    for tax, concept in [("dei", "EntityCommonStockSharesOutstanding"), ("us-gaap", "CommonStockSharesOutstanding")]:
        u = js.get("facts", {}).get(tax, {}).get(concept, {}).get("units", {}).get("shares")
        if u:
            df = pd.DataFrame(u)
            df["filed"] = pd.to_datetime(df["filed"])
            return df.groupby("filed", as_index=False)["val"].sum().sort_values("filed")  # share classes summed
    return pd.DataFrame(columns=["filed", "val"])


def yoy(q: pd.DataFrame, i: int) -> float:
    """Log change of quarter i against the quarter 350-380 days earlier; NaN if missing or not positive."""
    if i < 0:
        return np.nan
    e, v = q["end"].iloc[i], q["val"].iloc[i]
    lag = (e - q["end"].iloc[:i]).dt.days.to_numpy()
    j = np.where((lag >= 350) & (lag <= 380))[0]
    if len(j) == 0 or v <= 0 or q["val"].iloc[j[-1]] <= 0:
        return np.nan
    return float(np.log(v / q["val"].iloc[j[-1]]))


def seasonal_diffs(eps: pd.Series) -> pd.Series:
    """EPS minus the same quarter a year earlier (350-380 days back), indexed by quarter end, as in sue()."""
    ends, d = eps.index, {}
    for i, end in enumerate(ends):
        prior = [j for j in range(i) if 350 <= (end - ends[j]).days <= 380]
        if prior:
            d[end] = eps.iloc[i] - eps.iloc[prior[-1]]
    return pd.Series(d, dtype=float).sort_index()


def fundamentals(ev: pd.DataFrame, px: pd.DataFrame) -> pd.DataFrame:
    cols = ["rev_yoy", "rev_accel", "margin_chg", "sue_last", "sue_mean4", "eps_unc", "accruals", "shares"]
    out = pd.DataFrame(np.nan, index=ev.index, columns=cols)
    for k, (cik, g) in enumerate(ev.groupby("cik")):
        js = facts(int(cik))
        if js is None:
            continue
        rev, oi = quarterly(js, REVENUE), quarterly(js, ["OperatingIncomeLoss"])
        eps = quarterly_eps(js)
        eps_filed = quarterly(js, ["EarningsPerShareDiluted", "EarningsPerShareBasic"], "USD/shares")
        s = sue(eps).dropna()
        seas = seasonal_diffs(eps)
        ni, cfo = annual(js, "NetIncomeLoss"), annual(js, "NetCashProvidedByUsedInOperatingActivities")
        assets = annual(js, "Assets")
        sh = shares_out(js)
        rev = rev.sort_values("filed").drop_duplicates("end").sort_values("end").reset_index(drop=True)
        for i, asof in zip(g.index, g["asof"], strict=True):
            r = rev[rev["filed"] <= asof].reset_index(drop=True)
            n = len(r) - 1
            out.at[i, "rev_yoy"] = yoy(r, n)
            out.at[i, "rev_accel"] = yoy(r, n) - yoy(r, n - 1)
            o = oi[oi["filed"] <= asof]
            if n >= 0 and len(o):
                mg = pd.merge(r, o, on="end", suffixes=("_r", "_o"))
                mg = mg[mg["val_r"] > 0]
                if len(mg) >= 2:
                    lag = (mg["end"].iloc[-1] - mg["end"].iloc[:-1]).dt.days.to_numpy()
                    j = np.where((lag >= 350) & (lag <= 380))[0]
                    if len(j):
                        m = mg["val_o"] / mg["val_r"]
                        out.at[i, "margin_chg"] = m.iloc[-1] - m.iloc[j[-1]]
            known_q = set(eps_filed.loc[eps_filed["filed"] <= asof, "end"])
            sk = s[s.index.isin(known_q)]
            if len(sk):
                out.at[i, "sue_last"] = sk.iloc[-1]
                out.at[i, "sue_mean4"] = sk.iloc[-4:].mean()
            sd = seas[seas.index.isin(known_q)].dropna().iloc[-8:]
            if len(sd) >= 4 and px.at[i, "c"] > 0:
                out.at[i, "eps_unc"] = sd.std() / px.at[i, "c"]
            a_ni, a_cfo = ni[ni["filed"] <= asof], cfo[cfo["filed"] <= asof]
            if len(a_ni) and len(a_cfo):
                e = a_ni["end"].iloc[-1]
                c_row, a_row = a_cfo[a_cfo["end"] == e], assets[(assets["end"] == e) & (assets["filed"] <= asof)]
                if len(c_row) and len(a_row) and a_row["val"].iloc[0] > 0:
                    out.at[i, "accruals"] = (a_ni["val"].iloc[-1] - c_row["val"].iloc[0]) / a_row["val"].iloc[0]
            j = last_known(sh["filed"].to_numpy(), np.array([asof], dtype="datetime64[ns]"))[0]
            if j >= 0:
                out.at[i, "shares"] = sh["val"].iloc[j]
        if (k + 1) % 50 == 0:
            print(f"  fund: {k + 1} companies")
    return out


# ---------------- short interest ----------------
def finra_history(symbol: str) -> pd.DataFrame:
    path = CACHE / "finra" / f"{symbol}.json"
    if path.exists():
        rows = json.loads(path.read_text())
    else:
        body = {"limit": 5000,
                "compareFilters": [{"compareType": "EQUAL", "fieldName": "symbolCode",
                                    "fieldValue": symbol.upper().replace("-", "").replace(".", "")}],
                "dateRangeFilters": [{"fieldName": "settlementDate", "startDate": "2017-06-01",
                                      "endDate": pd.Timestamp.today().strftime("%Y-%m-%d")}]}  # fmt: skip
        for attempt in range(5):
            try:
                r = requests.post(FINRA_URL, json=body, timeout=60,
                                  headers={"User-Agent": "earnings research client", "Accept": "application/json"})
                if r.status_code in (200, 204):
                    break
            except requests.RequestException:
                pass
            time.sleep(2**attempt * 3)
        else:
            raise RuntimeError(f"FINRA failed for {symbol}")
        rows = r.json() if r.status_code == 200 else []
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rows))
        time.sleep(0.3)
    if not rows:
        return pd.DataFrame(columns=["known", "si", "dtc"])
    df = pd.DataFrame(rows)
    df["settle"] = pd.to_datetime(df["settlementDate"])
    df = df.sort_values("settle").drop_duplicates("settle")
    return pd.DataFrame({"settle": df["settle"], "known": df["settle"] + pd.Timedelta(days=SI_LAG_DAYS),
                         "si": df["currentShortPositionQuantity"].astype(float),
                         "dtc": df["daysToCoverQuantity"].astype(float)}).reset_index(drop=True)  # fmt: skip


def short_interest(ev: pd.DataFrame, shares: pd.Series, span: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(np.nan, index=ev.index, columns=["si_pct", "l_dtc", "si_chg"])
    for k, (inst, g) in enumerate(ev.groupby("instrument")):
        h = finra_history(g["symbol"].iloc[0])
        lo, hi = span.loc[inst]
        h = h[(h["settle"] >= lo) & (h["settle"] <= hi)].reset_index(drop=True)  # a reused ticker's other company
        if h.empty:
            continue
        j = last_known(h["known"].to_numpy(), g["asof"].to_numpy())
        for i, jj in zip(g.index, j, strict=True):
            if jj < 0 or (g.at[i, "asof"] - h.at[jj, "known"]).days > 45:  # stale: a skipped cycle or no coverage
                continue
            si = h.at[jj, "si"]
            if shares.get(i, np.nan) > 0:
                out.at[i, "si_pct"] = si / shares[i]
            out.at[i, "l_dtc"] = np.log(max(h.at[jj, "dtc"], 0.01))
            if jj >= 2 and h.at[jj - 2, "si"] > 0 and si > 0:
                out.at[i, "si_chg"] = np.log(si / h.at[jj - 2, "si"])
        if (k + 1) % 100 == 0:
            print(f"  short: {k + 1} instruments")
    return out


# ---------------- insiders ----------------
def form345_links(hdr: dict) -> dict:
    """Quarter -> zip URL, read off the SEC's index page (the folder moved in 2026, so URLs are not guessed)."""
    r = requests.get(FORM345_INDEX, headers=hdr, timeout=60)
    r.raise_for_status()
    links = re.findall(r'href="([^"]+/(\d{4}q\d)_form345\.zip)"', r.text)
    return {q: "https://www.sec.gov" + u for u, q in links if q >= "2016q1"}


def form345(ciks: set[int]) -> pd.DataFrame:
    """Open-market P/S transactions by insiders of our issuers, from every quarterly data set (cached filtered)."""
    path = CACHE / "form345_trades.parquet"
    if path.exists():
        return pd.read_parquet(path)
    E.load_dotenv()
    hdr = {"User-Agent": os.environ.get("SEC_USER_AGENT") or "earnings-research research@example.com"}
    parts = []
    for q, url in sorted(form345_links(hdr).items()):
        zpath = CACHE / "form345" / f"{q}.zip"
        if not zpath.exists():
            zpath.parent.mkdir(parents=True, exist_ok=True)
            r = requests.get(url, headers=hdr, timeout=300)
            r.raise_for_status()
            zpath.write_bytes(r.content)
            time.sleep(1)
        with zipfile.ZipFile(zpath) as z:
            read = lambda n, c: pd.read_csv(io.BytesIO(z.read(n)), sep="\t", usecols=c, dtype=str)  # noqa: E731
            sub = read("SUBMISSION.tsv", ["ACCESSION_NUMBER", "FILING_DATE", "ISSUERCIK", "DOCUMENT_TYPE"])
            tr = read("NONDERIV_TRANS.tsv", ["ACCESSION_NUMBER", "TRANS_CODE", "TRANS_SHARES", "TRANS_PRICEPERSHARE",
                                             "TRANS_ACQUIRED_DISP_CD"])  # fmt: skip
            own = read("REPORTINGOWNER.tsv", ["ACCESSION_NUMBER", "RPTOWNERCIK"])
        sub = sub[pd.to_numeric(sub["ISSUERCIK"], errors="coerce").isin(ciks) & sub["DOCUMENT_TYPE"].isin(["4", "4/A"])]
        tr = tr[tr["TRANS_CODE"].isin(["P", "S"])].merge(sub, on="ACCESSION_NUMBER")
        tr = tr.merge(own.drop_duplicates("ACCESSION_NUMBER"), on="ACCESSION_NUMBER", how="left")
        val = pd.to_numeric(tr["TRANS_SHARES"], errors="coerce") * pd.to_numeric(tr["TRANS_PRICEPERSHARE"], errors="coerce")
        parts.append(pd.DataFrame({"cik": pd.to_numeric(tr["ISSUERCIK"]).astype(int),
                                   "filed": pd.to_datetime(tr["FILING_DATE"], format="%d-%b-%Y", errors="coerce"),
                                   "code": tr["TRANS_CODE"], "value": val, "owner": tr["RPTOWNERCIK"]}))  # fmt: skip
        print(f"  form345: {q} {len(tr):,} trades")
    df = pd.concat(parts, ignore_index=True).dropna(subset=["filed", "value"])
    df = df.drop_duplicates()  # an amendment repeating its original's rows
    df.to_parquet(path, index=False)
    return df


def insiders(ev: pd.DataFrame, px: pd.DataFrame) -> pd.DataFrame:
    tr = form345(set(ev["cik"].astype(int)))
    cols = ["ins_net90", "ins_net180", "ins_buy90", "ins_buyers180", "ins_sell90"]
    out = pd.DataFrame(np.nan, index=ev.index, columns=cols)
    by = dict(tuple(tr.groupby("cik")))
    for i, cik, asof in zip(ev.index, ev["cik"].astype(int), ev["asof"], strict=True):
        dv = px.at[i, "dv252"]
        t = by.get(cik)
        if not dv or not np.isfinite(dv) or dv <= 0:
            continue
        if t is None:
            out.loc[i, cols] = 0.0
            continue
        w180 = t[(t["filed"] <= asof) & (t["filed"] > asof - pd.Timedelta(days=180))]
        w90 = w180[w180["filed"] > asof - pd.Timedelta(days=90)]
        signed = lambda w: (w["value"] * np.where(w["code"] == "P", 1, -1)).sum()  # noqa: E731
        out.at[i, "ins_net90"] = signed(w90) / dv
        out.at[i, "ins_net180"] = signed(w180) / dv
        out.at[i, "ins_buy90"] = w90.loc[w90["code"] == "P", "value"].sum() / dv
        out.at[i, "ins_sell90"] = w90.loc[w90["code"] == "S", "value"].sum() / dv
        out.at[i, "ins_buyers180"] = w180.loc[w180["code"] == "P", "owner"].nunique()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["fund", "short", "insider"], default=None)
    only = ap.parse_args().only
    E.load_dotenv()
    ev = load_events()
    px = prices(ev)
    key = ev[["instrument", "accession", "react_date"]]
    print(f"{len(ev):,} events, {ev['instrument'].nunique()} instruments, asof = pre_date - {ASOF_DAYS} days")
    fund = None
    if only in (None, "fund", "short"):
        if only != "short" or not out_path("fund").exists():
            fund = fundamentals(ev, px)
            pd.concat([key, fund], axis=1).to_parquet(out_path("fund"), index=False)
        else:
            fund = pd.read_parquet(out_path("fund")).set_index(ev.index)
    if only in (None, "short"):
        uni = E.universe().drop_duplicates("instrument").set_index("instrument")
        span = pd.DataFrame({"lo": pd.to_datetime(uni["first"]), "hi": pd.to_datetime(uni["last"])})
        si = short_interest(ev, fund["shares"], span)
        pd.concat([key, si], axis=1).to_parquet(out_path("short"), index=False)
    if only in (None, "insider"):
        ins = insiders(ev, px)
        pd.concat([key, ins], axis=1).to_parquet(out_path("insider"), index=False)
    for fam in ["fund", "short", "insider"]:
        if out_path(fam).exists():
            f = pd.read_parquet(out_path(fam)).drop(columns=["instrument", "accession", "react_date"])
            yr = ev["react_date"].dt.year
            cover = f.notna().groupby(yr.to_numpy()).mean().round(2)
            print(f"\n{fam}: share of events with each feature, by year\n{cover.T.to_string()}")


if __name__ == "__main__":
    main()
