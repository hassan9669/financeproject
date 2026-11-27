"""Can the 5-day bands be calibrated per stock, the way the 1-day bands are?

As served (backend/vol/precompute.py): 5-day HAR from 300 prices, 5 x the 22-day average below that, fixed 0.87 / 1.91
multipliers, no level correction (universe_model showed it hurts). universe_model found these bands loose: the 68%
band holds ~72% of 5-day closes and only ~43% of stock-years are calibrated. Candidates, all on the same base variance:
  A  served       fixed 0.87 / 1.91
  D  recal        fixed multipliers re-fit on discovery 2018-2021 (one pair for every stock, as the site uses)
  B  borrow 1d    each stock's 5-day multiplier = D x (its 1-day ACI multiplier / the 1-day start), so a stock whose
                  1-day bands have widened gets wider 5-day bands too. No new state on the site
  C  own aci      per-stock ACI on 5-day outcomes; a forecast's hit or miss is only known 5 sessions later, so each
                  update lands 5 sessions late. Step chosen on discovery. Needs two new columns on the site

Pre-registered: a candidate replaces A only if its 68% interval score beats A in validation 2022-2026 with paired
t < -3 (daily cross-sectional mean difference, HAC 10 lags for the overlapping windows). Coverage and per-stock
calibration are reported alongside. Constants (D's multipliers, C's step) come from discovery only.

    python -m research.volatility.five_day_bands [sample_symbols]
"""

import sys
from collections import deque

import numpy as np

from research.common import T_CRIT
from research.volatility.universe_model import (
    ACI_STEPS,
    DISC,
    SERVED_ALPHA,
    SERVED_STEP,
    SITE_MIN,
    SITE_MULT,
    SITE_MULT5,
    VALID,
    aci,
    dm,
    features,
    interval_score,
    level_correct,
    log,
    score,
    site_model,
    table,
)  # fmt: skip


def aci_lagged(f, var, r, mult, level, step, lag=5):
    """Per-stock ACI where the outcome of the forecast made on market day t is applied on day t + lag, judged against
    the stock's multiplier on that day (what the nightly job holds; it keeps no history of served multipliers)."""
    dates = f["date"].to_numpy()
    order = np.lexsort((f["g"].to_numpy(), dates))
    d_sorted = dates[order]
    starts = np.r_[0, np.flatnonzero(d_sorted[1:] != d_sorted[:-1]) + 1, len(order)]
    z = np.abs(r) / np.sqrt(var)
    gs = f["g"].to_numpy()
    lm = np.full(gs.max() + 1, np.log(mult))
    out = np.full(len(f), np.nan, dtype=np.float32)
    pending = deque()
    for a, b in zip(starts[:-1], starts[1:], strict=False):
        if len(pending) == lag:
            gi, zi = pending.popleft()
            lm[gi] += step * ((zi > np.exp(lm[gi])) - (1 - level))
        idx = order[a:b]
        idx = idx[np.isfinite(z[idx])]
        gi = gs[idx]
        out[idx] = np.exp(lm[gi])
        pending.append((gi, z[idx]))
    return out


def is_loss(var, mult, level, r):
    h = mult * np.sqrt(var)
    return (2 * h + (2 / (1 - level)) * np.maximum(np.abs(r) - h, 0)) * 100


def main():
    log("building features from daily_prices")
    f = features(int(sys.argv[1]) if len(sys.argv) > 1 else None)
    yr = f["year"].to_numpy()
    disc, valid = np.isin(yr, list(DISC)), np.isin(yr, list(VALID))
    n_prices = np.expm1(f["age"].to_numpy()) + 2
    est, yng = n_prices >= SITE_MIN, n_prices < SITE_MIN
    naive = f["naive"].to_numpy()

    log("per-stock HAR, 1 and 5 days")
    _, har1 = site_model(f)
    _, har5 = site_model(f, horizon=5)
    base5 = np.where(est, har5, 5 * naive).astype(np.float32)
    r5 = np.where(np.isfinite(f["gk5"].to_numpy()), f["r5"].to_numpy(), np.nan)
    ok = np.isfinite(base5) & np.isfinite(r5)

    # the 1-day multiplier each stock is served that day (as shipped), for B
    m1 = np.full(len(f), np.nan, dtype=np.float32)
    for base1, seg in ((har1, est), (naive, yng)):
        v1 = level_correct(f, base1, SERVED_ALPHA)
        m1 = np.where(seg, aci(f, v1, SITE_MULT[0], 0.68, SERVED_STEP), m1)
    rel1 = m1 / SITE_MULT[0]

    z = np.abs(r5[disc & ok]) / np.sqrt(base5[disc & ok])
    d68, d95 = float(np.quantile(z, 0.68)), float(np.quantile(z, 0.95))
    log(f"D: discovery multipliers {d68:.2f} / {d95:.2f} (served {SITE_MULT5[0]} / {SITE_MULT5[1]})")
    zb = np.abs(r5[disc & ok]) / (np.sqrt(base5[disc & ok]) * rel1[disc & ok])
    b68, b95 = float(np.nanquantile(zb, 0.68)), float(np.nanquantile(zb, 0.95))
    log(f"B: discovery multipliers before the 1-day ratio {b68:.2f} / {b95:.2f}")

    best = None
    for step in ACI_STEPS:
        c68 = aci_lagged(f, base5, r5, d68, 0.68, step)
        s = interval_score(f, base5, c68, 0.68, disc & ok, r5)
        log(f"  C step {step}: discovery IS68 {s:.3f}")
        if best is None or s < best[0]:
            best = (s, step, c68)
    step = best[1]
    log(f"C: step {step}")

    cands = {
        "A served": (np.float32(SITE_MULT5[0]), np.float32(SITE_MULT5[1])),
        "D recal": (np.float32(d68), np.float32(d95)),
        "B borrow 1d": (b68 * rel1, b95 * rel1),
        "C own aci": (best[2], aci_lagged(f, base5, r5, d95, 0.95, step)),
    }
    for label, seg in (("all", est | yng), ("300+ prices", est), ("under 300 prices", yng)):
        for period, rows in (("DISCOVERY", disc), ("VALIDATION", valid)):
            table(f"{period}, 5-day bands, {label}",
                  [(k, score(f, base5, m68, m95, rows & seg & ok, horizon=5)) for k, (m68, m95) in cands.items()])

    log(f"paired 68% interval score vs A served, validation (t < -{T_CRIT} passes)")
    la = is_loss(base5, cands["A served"][0], 0.68, r5)
    for k in ("D recal", "B borrow 1d", "C own aci"):
        lk = is_loss(base5, cands[k][0], 0.68, r5)
        for label, seg in (("all", est | yng), ("300+", est), ("<300", yng)):
            d, t = dm(f, lk, la, valid & seg & ok, maxlags=10)
            print(f"  {k:12} {label:5} mean diff {d:+.4f}  t = {t:+.1f}")
    for a, b in (("B borrow 1d", "D recal"), ("C own aci", "D recal"), ("C own aci", "B borrow 1d")):
        d, t = dm(f, is_loss(base5, cands[a][0], 0.68, r5), is_loss(base5, cands[b][0], 0.68, r5),
                  valid & ok, maxlags=10)  # fmt: skip
        print(f"  {a} vs {b}: mean diff {d:+.4f}  t = {t:+.1f}")


if __name__ == "__main__":
    main()
