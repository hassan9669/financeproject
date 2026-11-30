"""Target 2 of PREREG_earnings.md: pre-earnings drift (the earnings announcement premium).

x_runup = market-adjusted log return from the close 5 trading days before the event to the close before the reaction
window. Two pre-registered tests:
  A. Premium: is the mean x_runup positive? Events are averaged by week (the week of pre_date), HAC t over weeks.
  B. Cross-section: rank events in the same week by a signal known at the start of the run-up, long the top quintile,
     short the bottom, net of 10 bps per side. Signals (Barber et al. 2013; Aboody, Lehavy & Trueman 2010):
     the stock's past earnings move size, and its past earnings reactions (mean of the last 4 market-adjusted moves).
Discovery 2017-2021 picks the signal; that one signal is scored once on validation 2022-2026. Pass: t > 3.

    python -m research.earnings.runup
"""
import numpy as np
import pandas as pd

from research.common import DISCOVERY, T_CRIT, VALIDATION, hac_tstat, verdict
from research.earnings.move_size import EVENTS, log_trial, validate_flag

COST = 2 * 2 * 0.0010           # 10 bps per side, both legs, in and out


def load() -> pd.DataFrame:
    ev = pd.read_parquet(EVENTS)
    ev = ev[ev["timing"].isin(["before open", "after close"])].sort_values("react_date").reset_index(drop=True)
    g = ev.groupby("instrument")["x_ret"]
    ev["past_size"] = g.transform(lambda s: np.sqrt((s ** 2).shift(1).rolling(8, min_periods=4).mean()))
    ev["past_reaction"] = g.transform(lambda s: s.shift(1).rolling(4, min_periods=4).mean())
    ev["year"] = ev["pre_date"].dt.year
    ev["week"] = ev["pre_date"].dt.to_period("W").dt.start_time
    return ev


def premium(ev: pd.DataFrame) -> tuple[float, float]:
    w = ev.groupby("week")["x_runup"].mean()
    return w.mean(), hac_tstat(w.to_numpy(), 4)


def spread(ev: pd.DataFrame, signal: str) -> pd.Series:
    """Weekly top-minus-bottom quintile x_runup, net of costs; weeks with fewer than 10 ranked events are skipped."""
    d = ev.dropna(subset=[signal])
    out = {}
    for wk, g in d.groupby("week"):
        if len(g) < 10:
            continue
        q = pd.qcut(g[signal].rank(method="first"), 5, labels=False)
        out[wk] = g.loc[q == 4, "x_runup"].mean() - g.loc[q == 0, "x_runup"].mean() - COST
    return pd.Series(out)


def main():
    show_val = validate_flag()
    ev = load()
    disc, val = ev[ev["year"].between(*DISCOVERY)], ev[ev["year"].between(*VALIDATION)]
    print(f"{len(ev):,} events: discovery {len(disc):,}, validation {len(val):,}\n")

    for label, part in [("discovery", disc), ("validation", val)][: 2 if show_val else 1]:
        m, t = premium(part)
        print(f"A. premium, {label}: mean 5-day market-adjusted run-up {m * 1e4:+.1f} bps, weekly HAC t {t:.2f}")
    if show_val:
        m, t = premium(val)
        print(f"   {verdict(t > T_CRIT)} (pre-registered, one test, no selection)")
    print()

    best = None
    for signal in ["past_size", "past_reaction"]:
        s = spread(disc, signal)
        t = hac_tstat(s.to_numpy(), 4)
        log_trial("run-up", signal, "quintile spread", [signal],
                  dict(qlike_model=np.nan, gain=s.mean(), t=t))
        print(f"B. {signal:14s} discovery: {len(s)} weeks, net spread {s.mean() * 1e4:+.1f} bps/week, t {t:.2f}")
        if best is None or t > best[1]:
            best = (signal, t)
    if not show_val:
        print(f"\nbest on discovery: {best[0]}. Validation not run (--validate).")
        return
    s = spread(val, best[0])
    t = hac_tstat(s.to_numpy(), 4)
    print(f"\nfrozen: {best[0]}; validation {len(s)} weeks, net spread {s.mean() * 1e4:+.1f} bps/week, t {t:.2f}")
    print(verdict(t > T_CRIT))


if __name__ == "__main__":
    main()
