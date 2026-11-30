"""Target 3 of PREREG_earnings.md: earnings surprise and the reaction.

There are no consensus estimates, so the surprise is a seasonal random-walk SUE from SEC XBRL diluted EPS:
    SUE = (EPS_q - EPS_q-4) / sd of the last 8 such seasonal differences (at least 4).
Q4 EPS is the annual figure minus the first three quarters. Each value is the one first filed (10-Q/10-K, a few weeks
after the press release, so restatements do not leak in; the 8-K carries the same number at release time).

The surprise is only known at the release, so it cannot predict the release-day move in a tradable way:
  A. Sanity (not tradable): weekly top-minus-bottom SUE quintile spread of the market-adjusted reaction x_ret.
  B. Post-earnings drift (tradable): enter at the reaction-day close, hold 5 sessions (x_drift). Signals: SUE, and the
     earnings-announcement return itself (x_ret; Brandt, Kishore, Santa-Clara & Venkatachalam 2008). Weekly quintile
     spread net of 10 bps per side. Discovery picks the signal, validation scores it once. Pass: HAC t > 3.

    python -m research.earnings.surprise
"""

import time

import numpy as np
import pandas as pd

from research.common import DISCOVERY, T_CRIT, VALIDATION, hac_tstat, verdict
from research.earnings import events as E
from research.earnings.move_size import EVENTS, log_trial, validate_flag
from research.earnings.runup import COST

GAP = 1.0  # seconds between uncached SEC requests: the 8-K downloader already uses 8 of the SEC's 10 a second


def facts(cik: int) -> dict | None:
    name = f"facts_{cik}.json"
    if not (E.CACHE / name).exists():
        time.sleep(GAP)
    try:
        return E.sec_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", name)
    except Exception as e:  # noqa: BLE001 - a missing or broken filer just has no SUE
        print(f"  CIK {cik}: no company facts ({e.__class__.__name__})")
        return None


def quarterly_eps(js: dict) -> pd.Series:
    """Diluted (else basic) EPS by fiscal quarter end, first-filed values, Q4 derived from the annual figure."""
    gaap = js.get("facts", {}).get("us-gaap", {})
    for concept in ["EarningsPerShareDiluted", "EarningsPerShareBasic"]:
        units = gaap.get(concept, {}).get("units", {}).get("USD/shares")
        if units:
            break
    else:
        return pd.Series(dtype=float)
    df = pd.DataFrame(units)
    df = df[df["form"].isin(["10-Q", "10-K", "10-Q/A", "10-K/A"]) & df["start"].notna()]
    df["start"], df["end"], df["filed"] = (pd.to_datetime(df[c]) for c in ["start", "end", "filed"])
    df["days"] = (df["end"] - df["start"]).dt.days
    first = df.sort_values("filed").drop_duplicates(["start", "end"])
    q = first[first["days"].between(80, 100)].drop_duplicates("end").set_index("end")["val"]
    out = q.to_dict()
    for a in first[first["days"].between(350, 380)].itertuples():
        inside = first[first["days"].between(80, 100) & (first["start"] >= a.start) & (first["end"] < a.end)]
        inside = inside.drop_duplicates("end")
        if len(inside) == 3 and a.end not in out:
            out[a.end] = a.val - inside["val"].sum()
    return pd.Series(out).sort_index()


def sue(eps: pd.Series) -> pd.Series:
    """Seasonal random-walk SUE indexed by quarter end; quarters must be about a year apart to count as seasonal."""
    ends = eps.index
    diffs = {}
    for i, end in enumerate(ends):
        prior = [j for j in range(i) if 350 <= (end - ends[j]).days <= 380]
        if prior:
            diffs[end] = eps.iloc[i] - eps.iloc[prior[-1]]
    d = pd.Series(diffs).sort_index()
    sd = d.shift(1).rolling(8, min_periods=4).std()
    return (d / sd).replace([np.inf, -np.inf], np.nan)


def build() -> pd.DataFrame:
    ev = pd.read_parquet(EVENTS)
    ev = ev[ev["timing"].isin(["before open", "after close"])].sort_values("react_date").reset_index(drop=True)
    E.load_dotenv()
    ev["sue"] = np.nan
    for k, (cik, g) in enumerate(ev.groupby("cik")):
        js = facts(int(cik))
        if js is None:
            continue
        s = sue(quarterly_eps(js)).dropna()
        if s.empty:
            continue
        for i, acc in zip(g.index, g["accepted"], strict=True):
            lag = (acc - s.index).days
            ok = (lag >= 10) & (lag <= 110)  # the release lands 10-110 days after its quarter ends
            if ok.any():
                ev.at[i, "sue"] = s[ok].iloc[-1]
        if (k + 1) % 50 == 0:
            print(f"  {k + 1} companies")
    ev["year"] = ev["react_date"].dt.year
    ev["week"] = ev["react_date"].dt.to_period("W").dt.start_time
    return ev


BREAK_WEEKS = 13  # quintile breakpoints come from the previous quarter's events, never from later in the same week


def spread(ev: pd.DataFrame, signal: str, target: str, cost: float) -> pd.Series:
    """Weekly top-minus-bottom quintile spread. Each event is sorted at its own entry against breakpoints from the
    previous BREAK_WEEKS weeks of events, so it never waits for, or is ranked against, events later in the week."""
    d = ev.dropna(subset=[signal, target])
    out = {}
    for wk, g in d.groupby("week"):
        past = d.loc[(d["week"] < wk) & (d["week"] >= wk - pd.Timedelta(weeks=BREAK_WEEKS)), signal]
        if len(past) < 50:
            continue
        lo, hi = past.quantile([0.2, 0.8])
        top, bot = g.loc[g[signal] >= hi, target], g.loc[g[signal] <= lo, target]
        if len(top) < 2 or len(bot) < 2:
            continue
        out[wk] = top.mean() - bot.mean() - cost
    return pd.Series(out)


def main():
    show_val = validate_flag()
    ev = build()
    print(f"\n{len(ev):,} events, {ev['sue'].notna().mean():.0%} with a SUE")
    disc, val = ev[ev["year"].between(*DISCOVERY)], ev[ev["year"].between(*VALIDATION)]
    for label, part in [("discovery", disc), ("validation", val)][: 2 if show_val else 1]:
        s = spread(part, "sue", "x_ret", 0.0)
        c = part[["sue", "x_ret"]].dropna().corr(method="spearman").iloc[0, 1]
        print(f"A. {label:10s} SUE vs reaction: rank corr {c:+.3f}, top-minus-bottom {s.mean() * 1e4:+.0f} bps, "
              f"t {hac_tstat(s.to_numpy(), 4):.2f}  (sanity, not tradable)")

    best = None
    for signal in ["sue", "x_ret"]:
        s = spread(disc, signal, "x_drift", COST)
        t = hac_tstat(s.to_numpy(), 4)
        log_trial("post-earnings drift", signal, "quintile spread", [signal], dict(qlike_model=np.nan, gain=s.mean(), t=t))
        print(f"B. {signal:6s} discovery: {len(s)} weeks, net spread {s.mean() * 1e4:+.1f} bps per 5 days, t {t:.2f}")
        if best is None or t > best[1]:
            best = (signal, t)
    if not show_val:
        print(f"\nbest on discovery: {best[0]}. Validation not run (--validate).")
        return
    s = spread(val, best[0], "x_drift", COST)
    t = hac_tstat(s.to_numpy(), 4)
    gross = spread(val, best[0], "x_drift", 0.0).mean()
    print(f"\nfrozen: {best[0]}; validation {len(s)} weeks, net spread {s.mean() * 1e4:+.1f} bps "
          f"(gross {gross * 1e4:+.1f}), t {t:.2f}")
    print(verdict(t > T_CRIT))


if __name__ == "__main__":
    main()
