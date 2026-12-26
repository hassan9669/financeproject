"""P3 of PREREG_public.md: when a company reports next, from its own past SEC release dates.

    python -m research.public.earnings_dates              # discovery
    python -m research.public.earnings_dates --validate   # plus the frozen choice on validation, once
"""

import numpy as np
import pandas as pd

from research.earnings import events as E
from research.public import xbrl
from research.public.score import DISC, VAL, log_trial, paired, passed, validate_flag

CLIP = 30
PANEL = xbrl.CACHE / "release_dates.parquet"
RULE = "year ago + 364"


def year_on(end: pd.Timestamp) -> pd.Timestamp:
    """The same fiscal quarter's end a year later: month end stays month end, 52-week years move 364 days."""
    if (end + pd.Timedelta(days=1)).day == 1:
        return (end + pd.DateOffset(years=1)) + pd.offsets.MonthEnd(0)
    return end + pd.Timedelta(days=364)


def snap(d: pd.Timestamp, weekday: int) -> pd.Timestamp:
    """The nearest date on the given weekday."""
    return d + pd.Timedelta(days=(weekday - d.dayofweek + 3) % 7 - 3)


def panel() -> pd.DataFrame:
    if PANEL.exists():
        return pd.read_parquet(PANEL)
    x = pd.read_parquet(xbrl.OUT, columns=["cik", "item", "end"])
    rows = []
    for cik, g in x[x["item"].isin(["revenue", "net_income"])].groupby("cik"):
        ends = np.sort(g["end"].unique())
        try:
            rel = E.releases(int(cik))["accepted"].dt.normalize().to_numpy()
        except Exception as e:  # noqa: BLE001 - a filer without a cached index is skipped, and counted
            print(f"  {cik}: no release list ({e.__class__.__name__})")
            continue
        report = {}  # quarter end -> release day
        for r in rel:
            lag = (r - ends) / np.timedelta64(1, "D")
            i = np.where((lag >= 10) & (lag <= 110))[0]
            if len(i) and ends[i[-1]] not in report:
                report[ends[i[-1]]] = r
        q = [(pd.Timestamp(e), pd.Timestamp(r)) for e, r in sorted(report.items())]
        for i, (e, r) in enumerate(q):
            past = [(pe, pr) for pe, pr in q[:i] if any(abs((e - pe).days - 365 * k) <= 10 for k in (1, 2, 3))]
            prev = q[i - 1][1] if i else None
            if len(past) < 2 or prev is None or (r - prev).days > 150 or abs((e - past[-1][0]).days - 365) > 10:
                continue
            end = year_on(past[-1][0])
            lags = [(pr - pe).days for pe, pr in past]
            wd = pd.Series([pr.dayofweek for _, pr in q[max(0, i - 4):i]]).mode().iloc[0]
            row = {"cik": cik, "release": r, "made": prev + pd.Timedelta(days=1), RULE: past[-1][1] + pd.Timedelta(days=364)}
            for n in (2, 3):
                est = end + pd.Timedelta(days=float(np.median(lags[-n:])).__round__())
                row[f"median lag, {n} years"] = est
                row[f"median lag, {n} years, usual weekday"] = snap(est, int(wd))
            rows.append(row)
    df = pd.DataFrame(rows)
    df.to_parquet(PANEL, index=False)
    return df


def run(show_val: bool) -> None:
    df = panel()
    names = [c for c in df.columns if c not in ("cik", "release", "made")]
    off = {k: (df[k] - df["release"]).dt.days.abs().clip(upper=CLIP) for k in names}
    disc = df["release"].between(*DISC)
    print(f"{len(df):,} reports, {df['cik'].nunique()} companies; discovery {disc.sum():,}")
    for k in names:
        s = paired(off[RULE][disc], off[k][disc], df["release"][disc])
        o = off[k][disc]
        print(f"  {k:38s} mean miss {s['model']:.2f} days  same day {(o == 0).mean():.0%}  within 1 {(o <= 1).mean():.0%}"
              f"  within 7 {(o <= 7).mean():.0%}  t vs rule {s['t']:+.2f}")
        log_trial("P3 report date", k, "discovery", s)
    best = min((k for k in names if k != RULE), key=lambda k: off[k][disc].mean())
    print(f"  frozen: {best}")
    if not show_val:
        return
    for name, m in (("validation", df["release"].between(*VAL)), ("after 2025-06, described only", df["release"] > VAL[1])):
        s = paired(off[RULE][m], off[best][m], df["release"][m])
        for k in (RULE, best):
            o = off[k][m]
            print(f"  {name}: {k:38s} mean miss {o.mean():.2f}  same day {(o == 0).mean():.0%}  "
                  f"within 1 {(o <= 1).mean():.0%}  within 7 {(o <= 7).mean():.0%}")
        print(f"  {name}: t {s['t']:+.2f}" + (f"  {passed(s['t'])}" if name == "validation" else ""))
        log_trial("P3 report date", best, name.split(",")[0], s)


if __name__ == "__main__":
    run(validate_flag())
