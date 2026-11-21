"""Our own sentiment model, trained on 8-K text labelled by the market's reaction (no hand labels, no FinBERT).

Data: sec_8k/ (data_tools/download_8k.py): every 8-K of the universe since mid-2016, the press release (EX-99) when
there is one, with the SEC acceptance time. Label: the stock's log return over the reaction window minus SPY's,
using the same timing rule as the earnings event table (research/earnings/events.py): before the open -> previous
close to that day's close; after the close -> that close to the next; during the session -> previous close to close.

Model: TF-IDF on words and word pairs (digits folded to 0) into a ridge regression on the clipped excess return.
It trains in minutes on a CPU and can be read: its heaviest words are printed.

Pre-registered (written before the data was downloaded): train 2017-2021, test 2022-2026, frozen after training.
  A. Reads news correctly: Spearman correlation between score and the reaction it was trained to explain, on the test
     years. PASS if > 0 with t > 3 (t from the monthly mean of correlations, so news clusters don't inflate it).
  B. Predicts: the same score against the next 5 sessions' excess return after the reaction window. PASS if t > 3.
     B is what trading needs; A is what the website's gauge needs. Both are reported for earnings releases (item
     2.02) and for all other 8-Ks separately.

    python -m research.sentiment.eightk_model
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge

from research.common import T_CRIT, alpaca_daily_closes, tstat, verdict
from research.earnings.events import cik_map, windows

DOCS = Path("sec_8k")
TRAIN_END = pd.Timestamp("2022-01-01")
CLIP = 0.20          # winsorise reactions at +-20% so a handful of takeovers do not drive the fit
MAX_CHARS = 8_000    # the lead of a release carries its tone; the tables further down mostly do not
DRIFT = 5


def load_docs() -> pd.DataFrame:
    files = sorted(DOCS.glob("*.parquet"))
    if not files:
        raise SystemExit("no files in sec_8k/ (run python -m data_tools.download_8k)")
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    df = df[df["text"].str.len() > 200].copy()
    df["accepted_et"] = df["accepted"].dt.tz_convert("America/New_York").dt.tz_localize(None)
    return df


def clean(text: str, document: str) -> str:
    if document == "8-K":  # drop the cover page: start at the first item heading
        m = re.search(r"Item\s+\d\.\d\d", text)
        text = text[m.start():] if m else text
    text = re.sub(r"\d", "0", text[:MAX_CHARS])
    return re.sub(r"\s+", " ", text)


def label(docs: pd.DataFrame) -> pd.DataFrame:
    """Reaction and next-5-session drift, each minus SPY, for every 8-K of a company with prices."""
    uni = pd.read_csv("universe.csv").drop_duplicates("instrument").sort_values("instrument")
    ciks = cik_map(uni["symbol"])
    inst_of = {}
    for r in uni.itertuples():  # one instrument per company (GOOG and GOOGL share a CIK)
        c = ciks.get(r.symbol)
        if c and int(c) not in inst_of:
            inst_of[int(c)] = r.instrument
    px = pd.read_parquet("stock_daily.parquet", columns=["t", "c", "instrument"],
                         filters=[("instrument", "in", list(inst_of.values()))])
    px["t"] = pd.to_datetime(px["t"]).dt.normalize()
    yesterday = (pd.Timestamp.today() - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    spy = np.log(alpaca_daily_closes(["SPY"], "2016-01-01", yesterday)["SPY"])

    out = []
    for cik, g in docs.groupby("cik"):
        inst = inst_of.get(int(cik))
        if inst is None:
            continue
        p = px[px["instrument"] == inst].drop_duplicates("t").set_index("t")["c"].sort_index()
        days, lc = p.index, np.log(p.to_numpy())
        w = windows(g["accepted_et"].reset_index(drop=True), days)
        ok = ((w["pre"] >= 0) & (w["react"] + DRIFT < len(days))).to_numpy()
        g, w = g[ok], w[ok]
        for (_, d), (timing, pre, react) in zip(g.iterrows(), w.itertuples(index=False), strict=True):
            d_pre, d_re, d_dr = days[pre], days[react], days[react + DRIFT]
            if d_pre not in spy.index or d_re not in spy.index or d_dr not in spy.index:
                continue
            out.append({
                "cik": cik, "instrument": inst, "accepted": d["accepted_et"], "items": d["items"],
                "earnings": "2.02" in d["items"], "timing": timing, "react_date": d_re,
                "x_ret": (lc[react] - lc[pre]) - (spy[d_re] - spy[d_pre]),
                "x_drift": (lc[react + DRIFT] - lc[react]) - (spy[d_dr] - spy[d_re]),
                "text": clean(d["text"], d["document"]),
            })  # fmt: skip
    df = pd.DataFrame(out)
    # two filings on one reaction day share one label: keep the first, so the test cannot count a move twice
    return df.sort_values("accepted").drop_duplicates(["instrument", "react_date"]).reset_index(drop=True)


def monthly_ic(df: pd.DataFrame, score: str, target: str) -> pd.Series:
    """Spearman correlation per calendar month (months with at least 20 filings)."""
    g = df.groupby(df["react_date"].dt.to_period("M"))
    return g.apply(lambda x: spearmanr(x[score], x[target])[0] if len(x) >= 20 else np.nan, include_groups=False).dropna()


def main():
    df = label(load_docs())
    print(f"{len(df):,} labelled 8-Ks, {df['instrument'].nunique()} companies, "
          f"{df['react_date'].min().date()} to {df['react_date'].max().date()}; "
          f"{df['earnings'].mean():.0%} earnings releases")
    tr, te = df[df["react_date"] < TRAIN_END], df[df["react_date"] >= TRAIN_END].copy()
    print(f"train {len(tr):,} (to 2021), test {len(te):,} (2022 on)")

    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=5, max_df=0.5, max_features=300_000, sublinear_tf=True,
                          lowercase=True, token_pattern=r"(?u)\b[a-z][a-z0-9'-]+\b")
    Xtr = vec.fit_transform(tr["text"])
    model = Ridge(alpha=3.0).fit(Xtr, tr["x_ret"].clip(-CLIP, CLIP))
    te["score"] = model.predict(vec.transform(te["text"]))

    words = np.array(vec.get_feature_names_out())
    order = np.argsort(model.coef_)
    print("\nmost negative words:", ", ".join(words[order[:25]]))
    print("most positive words:", ", ".join(words[order[-25:][::-1]]))

    results = {}
    for name, part in [("earnings releases", te[te["earnings"]]), ("other 8-Ks", te[~te["earnings"]]), ("all", te)]:
        if len(part) < 200:
            print(f"\n{name}: too few ({len(part)})")
            continue
        print(f"\n{name}, test 2022-2026, n={len(part):,}")
        for target, tag in [("x_ret", "A reads the news (score vs reaction)"), ("x_drift", "B predicts (score vs next 5 days)")]:
            ic = monthly_ic(part, "score", target)
            t = tstat(ic)
            q = pd.qcut(part["score"], 5, labels=False, duplicates="drop")
            spread = (part.loc[q == q.max(), target].mean() - part.loc[q == q.min(), target].mean()) * 1e4
            ok = ic.mean() > 0 and t > T_CRIT
            results[(name, tag[0])] = ok
            print(f"  {tag:40s} IC {ic.mean():+.3f} (t {t:+.2f}, {len(ic)} months)  top-bottom quintile "
                  f"{spread:+.0f} bps  {verdict(ok)}")
    print("\nSUMMARY: " + "  ".join(f"{n}/{k} {verdict(v)}" for (n, k), v in results.items()))


if __name__ == "__main__":
    main()
