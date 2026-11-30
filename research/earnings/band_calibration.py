"""Calibrate the website's earnings-day band multipliers (backend/fundamentals.py earnings()).

The site's band is sd = RMS of the stock's last 8 raw earnings moves (at least 4), shown at 1x (68%) and 1.96x (95%).
Earnings moves are fat-tailed, so the normal multipliers undercover. Here the multipliers are the 68th and 95th
percentiles of |move| / sd on discovery (2017-2021), then checked once on validation (2022-2026).

    python -m research.earnings.band_calibration
"""

import numpy as np
import pandas as pd

from research.common import DISCOVERY, VALIDATION
from research.earnings.events import events_path

EVENTS = events_path(150)  # the site's multipliers were calibrated and validated on the top-150 events


def main():
    ev = pd.read_parquet(EVENTS)
    ev = ev[ev["timing"].isin(["before open", "after close"])].sort_values("react_date").reset_index(drop=True)
    sq = ev["ret"] ** 2  # raw close-to-close log move, as the site shows it
    ev["sd"] = np.sqrt(sq.groupby(ev["instrument"]).transform(lambda s: s.shift(1).rolling(8, min_periods=4).mean()))
    ev = ev.dropna(subset=["sd"])
    ev["z"] = ev["ret"].abs() / ev["sd"]
    yr = ev["react_date"].dt.year
    disc, val = ev[yr.between(*DISCOVERY)], ev[yr.between(*VALIDATION)]
    k68, k95 = disc["z"].quantile(0.68), disc["z"].quantile(0.95)
    print(f"discovery n={len(disc):,}: multipliers 68% {k68:.3f}, 95% {k95:.3f} (site uses 1.00, 1.96)")
    for label, part in [("discovery", disc), ("validation", val)]:
        z = part["z"]
        print(
            f"{label:10s} n={len(part):5,}: site band covers {(z <= 1).mean():.1%} / {(z <= 1.96).mean():.1%}, "
            f"calibrated {(z <= k68).mean():.1%} / {(z <= k95).mean():.1%}  (targets 68% / 95%)"
        )
    for y, g in val.groupby(val["react_date"].dt.year):
        print(f"  {y}: n={len(g):4d}  calibrated 95% covers {(g['z'] <= k95).mean():.1%}")


if __name__ == "__main__":
    main()
