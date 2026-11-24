"""Our own sentiment model, trained on 8-K text labelled by the market's reaction (no hand labels, no FinBERT).

Data: sec_8k/ (data_tools/download_8k.py): every 8-K of the universe since mid-2016, the press release (EX-99) when
there is one, with the SEC acceptance time. Label: the stock's log return over the reaction window minus SPY's,
using the same timing rule as the earnings event table (research/earnings/events.py): before the open -> previous
close to that day's close; after the close -> that close to the next; during the session -> previous close to close.

Model: TF-IDF on words and word pairs (digits folded to 0) into a ridge regression on the clipped excess return.
It trains in minutes on a CPU and can be read: its heaviest words are printed.

Company words are dropped: a term is removed when more than CONC of the training filings using it come from one
company. The first run (no filter) put names like "venaxis", "whiting" and "enphase" among its heaviest words, i.e.
it learned which companies rose in 2017-2021, not tone. The filter share and the ridge strength are tuned inside
discovery only (fit before 2020, judged on 2020-2021), then the chosen model is refit on all of discovery.

Pre-registered (written before the data was downloaded): train 2017-2021, test 2022-2026, frozen after training.
  A. Reads news correctly: Spearman correlation between score and the reaction it was trained to explain, on the test
     years. PASS if > 0 with t > 3 (t from the monthly mean of correlations, so news clusters don't inflate it).
  B. Predicts: the same score against the next 5 sessions' excess return after the reaction window. PASS if t > 3.
     B is what trading needs; A is what the website's gauge needs. Both are reported for earnings releases (item
     2.02) and for all other 8-Ks separately.
  Run 1 (2026-11-24, no company filter, alpha 3): all/A PASS t 4.23, other/A PASS t 3.40, earnings/A FAIL t 1.92,
  every B FAIL. Run 2 tuned the filter inside discovery: no filter won (2020-2021 t 4.26 vs 4.16 at conc 0.25, a
  tie), so the frozen model and its test numbers are run 1's. Company names carry little weight in practice.

The frozen model (vectoriser, kept columns, ridge) is saved to MODEL_PATH for the website.

    python -m research.sentiment.eightk_model
"""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.stats import spearmanr
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge

from backend.data_sources.filing_tone import MAX_CHARS, clean  # one copy: the site scores with it
from research.common import T_CRIT, alpaca_daily_closes, tstat, verdict
from research.earnings.events import cik_map, windows

DOCS = Path("sec_8k")
TRAIN_END = pd.Timestamp("2022-01-01")
CLIP = 0.20          # winsorise reactions at +-20% so a handful of takeovers do not drive the fit
DRIFT = 5
TUNE_END = pd.Timestamp("2020-01-01")  # inside discovery: fit before, judge on 2020-2021
ALPHAS = [1.0, 3.0, 10.0, 30.0]
CONCS = [1.0, 0.5, 0.25]  # 1.0 = no filter
MODEL_PATH = Path("sentiment_8k.joblib")


def load_docs() -> pd.DataFrame:
    files = sorted(DOCS.glob("*.parquet"))
    if not files:
        raise SystemExit("no files in sec_8k/ (run python -m data_tools.download_8k)")
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    df = df[df["text"].str.len() > 200].copy()
    df["accepted_et"] = df["accepted"].dt.tz_convert("America/New_York").dt.tz_localize(None)
    return df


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


def vectoriser() -> TfidfVectorizer:
    return TfidfVectorizer(ngram_range=(1, 2), min_df=5, max_df=0.5, max_features=300_000, sublinear_tf=True,
                           lowercase=True, token_pattern=r"(?u)\b[a-z][a-z0-9'-]+\b")


def spread_columns(X, ciks: pd.Series, conc: float) -> np.ndarray:
    """Columns whose filings are not concentrated in one company: top company's share of docs using the term <= conc."""
    if conc >= 1.0:
        return np.arange(X.shape[1])
    codes, _ = pd.factorize(ciks)
    onehot = sparse.csr_matrix((np.ones(len(codes)), (codes, np.arange(len(codes)))))
    per_company = (onehot @ (X > 0).astype(np.float32)).tocsc()  # companies x terms: doc counts
    total = np.asarray(per_company.sum(axis=0)).ravel()
    top = per_company.max(axis=0).toarray().ravel()
    return np.flatnonzero(top / np.maximum(total, 1) <= conc)


def fit(train: pd.DataFrame, alpha: float, conc: float):
    vec = vectoriser()
    X = vec.fit_transform(train["text"])
    keep = spread_columns(X, train["cik"], conc)
    model = Ridge(alpha=alpha).fit(X[:, keep], train["x_ret"].clip(-CLIP, CLIP))
    return vec, keep, model


def score(frozen, texts: pd.Series) -> np.ndarray:
    vec, keep, model = frozen
    return model.predict(vec.transform(texts)[:, keep])


def tune(disc: pd.DataFrame) -> tuple[float, float]:
    """Pick (alpha, conc) on 2020-2021 with models fit before 2020; criterion: monthly-IC t of score vs reaction."""
    a, b = disc[disc["react_date"] < TUNE_END], disc[disc["react_date"] >= TUNE_END].copy()
    print(f"tuning: fit {len(a):,} (to 2019), judge {len(b):,} (2020-2021)")
    best, best_t = None, -np.inf
    for conc in CONCS:
        vec = vectoriser()
        X = vec.fit_transform(a["text"])
        keep = spread_columns(X, a["cik"], conc)
        Xb = vec.transform(b["text"])[:, keep]
        for alpha in ALPHAS:
            b["score"] = Ridge(alpha=alpha).fit(X[:, keep], a["x_ret"].clip(-CLIP, CLIP)).predict(Xb)
            ic = monthly_ic(b, "score", "x_ret")
            t = tstat(ic)
            print(f"  conc {conc:.2f} ({len(keep):,} terms) alpha {alpha:>4}: IC {ic.mean():+.3f} t {t:+.2f}")
            if t > best_t:
                best, best_t = (alpha, conc), t
    print(f"chosen: alpha {best[0]}, conc {best[1]}")
    return best


def main():
    df = label(load_docs())
    print(f"{len(df):,} labelled 8-Ks, {df['instrument'].nunique()} companies, "
          f"{df['react_date'].min().date()} to {df['react_date'].max().date()}; "
          f"{df['earnings'].mean():.0%} earnings releases")
    tr, te = df[df["react_date"] < TRAIN_END], df[df["react_date"] >= TRAIN_END].copy()
    print(f"train {len(tr):,} (to 2021), test {len(te):,} (2022 on)\n")

    alpha, conc = tune(tr)
    frozen = fit(tr, alpha, conc)
    vec, keep, model = frozen
    te["score"] = score(frozen, te["text"])
    joblib.dump({"vec": vec, "keep": keep, "model": model, "alpha": alpha, "conc": conc,
                 "train_sd": float(np.std(score(frozen, tr["text"]))),
                 "max_chars": MAX_CHARS}, MODEL_PATH)  # fmt: skip

    words = np.array(vec.get_feature_names_out())[keep]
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
