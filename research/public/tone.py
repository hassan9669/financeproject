"""P6 of PREREG_public.md: the 8-K tone model refitted on reactions measured with SEC closes only.

    python -m research.public.tone      # fits on 2017-2021, scores 2022-01 to 2025-06 once, saves the model
"""

from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from backend.data_sources.sec_prices import adjust_splits
from research.common import tstat
from research.public import ftd
from research.public.score import DISC, VAL, log_trial, passed
from research.sentiment import eightk_model as M

ALPHA = 3.0
OUT = Path("tone_public.joblib")
LABELS = Path("research/.cache/public/tone_labels.parquet")


def labelled() -> pd.DataFrame:
    if not LABELS.exists():
        M.label(M.load_docs()).to_parquet(LABELS, index=False)
    return pd.read_parquet(LABELS)


def sec_reactions(df: pd.DataFrame) -> pd.Series:
    """Each filing's reaction from SEC closes on the same two sessions, NaN unless all four closes exist."""
    from backend.providers.calendar import sessions

    uni = pd.read_csv("universe.csv").drop_duplicates("instrument").set_index("instrument")["symbol"]
    key = df["instrument"].map(uni).str.replace(r"[.\-]", "", regex=True)
    names = [*key.dropna().unique(), "SPY"]
    f = pd.read_parquet(ftd.OUT, columns=["date", "symbol", "cusip", "price"], filters=[("symbol", "in", names)])
    f = f.drop_duplicates(["symbol", "date"]).sort_values(["symbol", "date"]).astype({"price": float})
    f["symbol"] = f["symbol"].astype(str)
    parts = [np.log(adjust_splits(g["price"], g["cusip"])).set_axis(pd.MultiIndex.from_arrays([g["symbol"], g["date"]]))
             for _, g in f.groupby("symbol")]  # fmt: skip
    lc = pd.concat(parts)
    days = sessions(pd.Timestamp("2016-01-01"), pd.Timestamp("2026-12-31"))
    react = pd.DatetimeIndex(df["react_date"])
    pre = days[np.maximum(days.searchsorted(react) - 1, 0)]
    at = lambda sym, d: lc.reindex(pd.MultiIndex.from_arrays([sym, d])).to_numpy()  # noqa: E731
    spy = np.full(len(df), "SPY")
    return pd.Series(at(key, react) - at(key, pre) - at(spy, react) + at(spy, pre), index=df.index)


def main():
    df = labelled()
    df["sec_ret"] = sec_reactions(df)
    train = df[df["react_date"].between(*DISC) & df["sec_ret"].notna()]
    both = df["sec_ret"].notna()
    gap = (df["sec_ret"] - df["x_ret"])[both].abs()
    print(f"{len(df):,} filings, {both.mean():.0%} with SEC closes; median gap to the stored reaction {gap.median():.4f}, "
          f"{(gap > 0.02).mean():.1%} off by more than 2 points; training on {len(train):,}", flush=True)
    vec, keep, model = M.fit(train.assign(x_ret=train["sec_ret"]), ALPHA, 1.0)
    df["score"] = M.score((vec, keep, model), df["text"])
    sd = float(df.loc[train.index, "score"].std())
    for name, lo, hi in (("validation", *VAL), ("described", VAL[1] + pd.Timedelta(days=1), pd.Timestamp("2026-12-31"))):
        for kind, m in (("other 8-Ks", ~df["earnings"]), ("earnings releases", df["earnings"])):
            d = df[m & df["react_date"].between(lo, hi)]
            ic = M.monthly_ic(d, "score", "x_ret")
            t = tstat(ic)
            decides = name == "validation" and kind == "other 8-Ks"
            print(f"  {name:10s} {kind:18s} {len(d):,} filings, monthly rank correlation {ic.mean():+.3f}, t {t:+.2f}"
                  + (f"  {passed(t)}" if decides else ""), flush=True)
            log_trial("P6 tone", kind, name, {"n": len(d), "periods": len(ic), "gain": float(ic.mean()), "t": float(t)})
    joblib.dump({"vec": vec, "keep": keep, "model": model, "train_sd": sd}, OUT, compress=3)
    print(f"saved {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
