"""P5 of PREREG_public.md: the site's earnings-day band with past moves measured on SEC closes. Nothing is fitted.

    python -m research.public.earnings_band              # discovery
    python -m research.public.earnings_band --validate   # plus validation, once
"""

import numpy as np
import pandas as pd

from backend.fundamentals import EARN_K68, EARN_K95
from research.earnings.events import events_path
from research.public import ftd
from research.public.score import DISC, VAL, validate_flag


def main():
    ev = pd.read_parquet(events_path())
    ev = ev[ev["timing"].isin(["before open", "after close"])].sort_values("react_date").reset_index(drop=True)
    ev["key"] = ev["symbol"].str.replace(r"[.\-]", "", regex=True)
    px = pd.read_parquet(ftd.OUT, columns=["date", "symbol", "price"], filters=[("symbol", "in", list(ev["key"].unique()))])
    px = px.drop_duplicates(["symbol", "date"]).set_index(["symbol", "date"])["price"]
    at = lambda col: px.reindex(pd.MultiIndex.from_arrays([ev["key"], ev[col]])).to_numpy()  # noqa: E731
    ev["sec_ret"] = np.log(at("react_date") / at("pre_date"))
    ev.loc[ev["sec_ret"].abs() > 1, "sec_ret"] = np.nan  # a split inside the window
    both = ev["sec_ret"].notna()
    print(f"{len(ev):,} earnings days, SEC closes on both sides for {both.mean():.0%}; "
          f"largest gap to the stored move, 99th percentile {(ev['sec_ret'] - ev['ret'])[both].abs().quantile(0.99):.4f}")
    known = ev[both].copy()
    known["ms"] = (known["sec_ret"] ** 2).groupby(known["instrument"]).transform(
        lambda s: s.rolling(8, min_periods=4).mean())  # fmt: skip
    # each event is judged against the moves on file before it, whether or not its own closes are on file
    left = ev.sort_values("react_date")
    right = known[["instrument", "react_date", "ms"]].dropna().sort_values("react_date")
    m = pd.merge_asof(left, right, on="react_date", by="instrument", allow_exact_matches=False).dropna(subset=["ms"])
    z = m["ret"].abs() / np.sqrt(m["ms"])
    periods = [("discovery", *DISC)] + ([("validation", *VAL), ("described", VAL[1] + pd.Timedelta(days=1),
                                                               pd.Timestamp("2026-12-31"))] if validate_flag() else [])  # fmt: skip
    for name, lo, hi in periods:
        k = m["react_date"].between(lo, hi)
        c68, c95 = (z[k] <= EARN_K68).mean(), (z[k] <= EARN_K95).mean()
        ok = 0.65 <= c68 <= 0.71 and 0.93 <= c95 <= 0.97
        print(f"  {name:10s} n={k.sum():,}  covers {c68:.1%} / {c95:.1%}  median 68% half-width "
              f"{(EARN_K68 * np.sqrt(m['ms'][k])).median():.2%}" + (f"  {'PASS' if ok else 'FAIL'}" if name == "validation" else ""))


if __name__ == "__main__":
    main()
