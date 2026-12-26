"""Fit the frozen P2 net income model on every quarter filed so far and save it for the public site, with each company's
walk-forward forecasts since 2022 (every one made by a model that had not seen that year).

    python -m research.public.income_model
"""

import joblib
import numpy as np

from backend.public.income import CLIP, FEATURES, MODEL
from research.public.earnings_forecast import models, panel, predictions

ITEM, TARGET = "net_income", "d0"


def main():
    df = panel()
    d = df.dropna(subset=[TARGET, "d1", "ni_filed"])
    clip = CLIP[ITEM]
    model = models("boosting").fit(d[FEATURES].clip(-3, 30), d[TARGET].clip(-clip, clip))
    p = predictions(df, TARGET, "d1", "ni_filed", clip, range(2022, 2027))
    p["forecast"] = p["ni_ago"] + p["boosting"] * p["scale"]
    track = {
        int(cik): [
            {"end": r.end.date().isoformat(), "forecast": float(r.forecast), "actual": float(r.ni), "year_ago": float(r.ni_ago)}
            for r in g.sort_values("end").tail(12).itertuples()
        ]
        for cik, g in p.groupby("cik")
    }  # fmt: skip
    joblib.dump({"model": model, "track": track, "through": d["ni_filed"].max().date().isoformat()}, MODEL, compress=3)
    miss = (p[TARGET] - p["boosting"]).abs()
    print(f"fitted on {len(d):,} quarters filed to {d['ni_filed'].max().date()}, track for {len(track)} companies, "
          f"median miss since 2022 {miss.median():.3f} of a quarter's revenue, {MODEL.stat().st_size / 1e3:.0f} kB")
    better = (p["ni"] - p["forecast"]).abs() < (p["ni"] - p["ni_ago"]).abs()
    print(f"closer than last year's figure in {better.mean():.1%} of {len(p):,} quarters")
    assert np.isfinite(p["forecast"]).all()


if __name__ == "__main__":
    main()
