"""Feature families on top of the price model, one at a time, for the three targets (PREREG_earnings.md, step 3).

Discovery only (2017-2021, walk-forward by year: each test year is predicted by a model fitted on all earlier years
with at least 500 events). Validation is not touched here; the chosen family set is frozen and scored once by a
separate --validate run.

Targets and scores (the same events for every feature set, so differences are paired):
  move   y = x_ret^2. Gamma-deviance models (linear GLM, boosting). Score: weekly mean QLIKE gain over the price-only
         model of the same kind, HAC t over weeks.
  runup  x_runup (5 sessions before the reaction window). Only features known at the run-up start: the event history
         (past size and reactions) plus the families, which are all as of pre_date - 10 days. Ridge and boosting.
  react  x_ret, held from the pre-event close through the reaction. Price features at the pre-event close are allowed.
  For runup and react: weekly Spearman IC of prediction vs outcome, and a weekly top-minus-bottom quintile spread net
  of 10 bps per side, each event sorted against breakpoints from the previous 13 weeks of predictions (no ranking
  against events later in the same week). HAC t over weeks.

Every (target, feature set, model) is appended to research/earnings_trials.csv.

    python -m research.earnings.families
    python -m research.earnings.families --validate   # the frozen move-size model, scored once (see validate())
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import GammaRegressor, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from research.common import DISCOVERY, T_CRIT, VALIDATION, hac_tstat, verdict
from research.earnings import features as F
from research.earnings.move_size import FEATURES, features, log_trial, qlike, validate_flag
from research.earnings.runup import COST
from research.earnings.surprise import BREAK_WEEKS

PRICE_MOVE = FEATURES["baseline + volatility + history"]
PRICE_REACT = [*PRICE_MOVE, "past_reaction", "x_prev_day"]
PRICE_RUNUP = ["l_base8", "l_base4", "l_last", "past_reaction", "after_close", "l_n"]  # known at the run-up start
FAMILIES = {
    "fund": ["rev_yoy", "rev_accel", "margin_chg", "sue_last", "sue_mean4", "eps_unc", "accruals"],
    "short": ["si_pct", "l_dtc", "si_chg"],
    "insider": ["ins_net90", "ins_net180", "ins_buy90", "ins_sell90", "ins_buyers180"],
    "congress": ["cong_buys", "cong_sells", "cong_net", "cong_members"],  # congress.py
    "tone": ["tone_own", "tone_next"],  # tone.py
}
MIN_TRAIN = 500


def load(validation: bool = False) -> pd.DataFrame:
    df = features()  # price features and the website baseline, only events where the baseline exists
    df["past_reaction"] = df.groupby("instrument")["x_ret"].transform(lambda s: s.shift(1).rolling(4, min_periods=4).mean())
    for fam in list(FAMILIES):
        if not F.out_path(fam).exists():  # caches come from features.py, congress.py and tone.py
            del FAMILIES[fam]
            continue
        f = pd.read_parquet(F.out_path(fam)).drop(columns=["react_date"])
        df = df.merge(f, on=["instrument", "accession"], how="left")
    if "fund" in FAMILIES:
        df["l_eps_unc"] = np.log(df["eps_unc"].clip(lower=1e-5))
        FAMILIES["fund"] = [c if c != "eps_unc" else "l_eps_unc" for c in FAMILIES["fund"]]
    if "short" in FAMILIES:
        df["si_pct"] = df["si_pct"].clip(upper=1.0)  # a few share counts are stale or in the wrong units
    years = (DISCOVERY[0], VALIDATION[1]) if validation else DISCOVERY
    return df[df["year"].between(*years)].sort_values("react_date").reset_index(drop=True)


def winsor(tr: pd.DataFrame, te: pd.DataFrame, cols: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    lo, hi = tr[cols].quantile(0.01), tr[cols].quantile(0.99)
    return tr[cols].clip(lo, hi, axis=1), te[cols].clip(lo, hi, axis=1)


def model(target: str, kind: str):
    if kind == "linear":
        head = GammaRegressor(alpha=1e-3, max_iter=1000) if target == "move" else Ridge(alpha=100.0)
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), head)
    return HistGradientBoostingRegressor(loss="gamma" if target == "move" else "squared_error", max_iter=300,
                                         learning_rate=0.03, max_leaf_nodes=8, min_samples_leaf=100,
                                         l2_regularization=1.0, random_state=0)  # fmt: skip


def walk_forward(df: pd.DataFrame, target: str, kind: str, cols: list[str]) -> pd.Series:
    yname = {"move": "y", "runup": "x_runup", "react": "x_ret"}[target]
    pred = pd.Series(np.nan, index=df.index)
    for yr in sorted(df["year"].unique()):
        tr, te = df[df["year"] < yr], df[df["year"] == yr]
        tr = tr.dropna(subset=[yname])
        if len(tr) < MIN_TRAIN:
            continue
        Xtr, Xte = winsor(tr, te, cols)
        pred[te.index] = model(target, kind).fit(Xtr, tr[yname]).predict(Xte)
    return pred


def spread_t(df: pd.DataFrame, pred: pd.Series, y: str, week: str) -> tuple[float, float, float, float]:
    """Weekly Spearman IC and net quintile spread (breakpoints from the previous BREAK_WEEKS weeks)."""
    d = pd.DataFrame({"p": pred, "y": df[y], "wk": df[week]}).dropna()
    ic = d.groupby("wk").apply(lambda g: g["p"].corr(g["y"], method="spearman") if len(g) >= 10 else np.nan).dropna()
    out = {}
    for wk, g in d.groupby("wk"):
        past = d.loc[(d["wk"] < wk) & (d["wk"] >= wk - pd.Timedelta(weeks=BREAK_WEEKS)), "p"]
        if len(past) < 50:
            continue
        lo, hi = past.quantile([0.2, 0.8])
        top, bot = g.loc[g["p"] >= hi, "y"], g.loc[g["p"] <= lo, "y"]
        if len(top) >= 2 and len(bot) >= 2:
            out[wk] = top.mean() - bot.mean() - COST
    s = pd.Series(out)
    return ic.mean(), hac_tstat(ic.to_numpy(), 4), s.mean(), hac_tstat(s.to_numpy(), 4)


def validate() -> None:
    """Frozen 2026-11-30 from discovery: linear Gamma GLM, PRICE_MOVE + the short family, no missing flags, events
    from 2018 on with all three short features (FINRA history starts December 2017). Walk-forward by year as in
    discovery: each validation year is predicted by a model fitted on every earlier year. Primary test: weekly QLIKE
    gain over the same model without the short family, HAC t > 3. Secondary, reported but not part of the verdict:
    the gain over the site band, and the gain over price + log dollar volume (the liquidity control)."""
    df = load(validation=True)
    short = FAMILIES["short"]
    d = df[(df["year"] >= 2018) & df[short].notna().all(axis=1)].reset_index(drop=True)
    ev = F.load_events()
    ev["l_dv"] = np.log(F.prices(ev)["dv252"].clip(lower=1.0))
    d = d.merge(ev[["instrument", "accession", "l_dv"]], on=["instrument", "accession"], how="left")

    def wf(cols: list[str]) -> np.ndarray:
        out = pd.Series(np.nan, index=d.index)
        for yr in range(VALIDATION[0], VALIDATION[1] + 1):
            tr, te = d[d["year"] < yr], d[d["year"] == yr]
            if len(te):
                Xtr, Xte = winsor(tr, te, cols)
                out[te.index] = model("move", "linear").fit(Xtr, tr["y"]).predict(Xte)
        return out.clip(lower=1e-6).to_numpy()

    v = d["year"].between(*VALIDATION).to_numpy()
    y, wk = d.loc[v, "y"].to_numpy(), d.loc[v, "week"].to_numpy()
    loss = {name: qlike(y, wf(cols)[v]) for name, cols in [
        ("price", PRICE_MOVE), ("price+short", PRICE_MOVE + short),
        ("price+dv", PRICE_MOVE + ["l_dv"]), ("price+dv+short", PRICE_MOVE + ["l_dv"] + short)]}
    loss["site band"] = qlike(y, d.loc[v, "base8"].to_numpy() ** 2)

    def gain(a: str, b: str) -> tuple[float, float]:
        g = pd.Series(loss[a] - loss[b]).groupby(wk).mean()
        return g.mean(), hac_tstat(g.to_numpy(), 4)

    print(f"validation {VALIDATION[0]}-{VALIDATION[1]}: {v.sum():,} events with short interest, "
          f"{d.loc[v, 'instrument'].nunique()} instruments, {len(set(wk))} weeks")
    print("QLIKE: " + ", ".join(f"{k} {x.mean():.4f}" for k, x in loss.items()))
    for a, b, tag in [("price", "price+short", "PRIMARY"), ("site band", "price+short", "secondary"),
                      ("price+dv", "price+dv+short", "secondary"), ("site band", "price", "reference")]:
        m, t = gain(a, b)
        print(f"  {tag:9s} {b} vs {a}: gain {m:+.4f} (t {t:+.2f})")
    for yr in range(VALIDATION[0], VALIDATION[1] + 1):
        s = d.loc[v, "year"].to_numpy() == yr
        print(f"  {yr}: n={s.sum():,}  gain over price {(loss['price'][s] - loss['price+short'][s]).mean():+.4f}")
    m, t = gain("price", "price+short")
    print(f"\nverdict (price+short beats price, t > {T_CRIT}): {verdict(t > T_CRIT)}")


def main():
    if validate_flag():
        validate()
        return
    df = load()
    df["runup_week"] = df["pre_date"].dt.to_period("W").dt.start_time
    print(f"discovery: {len(df):,} events with the website baseline, {df['instrument'].nunique()} instruments, "
          f"years {df['year'].min()}-{df['year'].max()}")
    cover = df[[c for cols in FAMILIES.values() for c in cols]].notna().groupby(df["year"]).mean()
    print(f"feature coverage by year:\n{cover.T.round(2).to_string()}")
    print(f"families: {', '.join(FAMILIES)}\n")

    sets = {"price": [], **{f"+{k}": v for k, v in FAMILIES.items()}, "+all": sum(FAMILIES.values(), [])}
    price_cols = {"move": PRICE_MOVE, "runup": PRICE_RUNUP, "react": PRICE_REACT}
    for target in ["move", "runup", "react"]:
        print(f"== {target}")
        for kind in ["linear", "boosting"]:
            base = None
            for name, extra in sets.items():
                cols = price_cols[target] + extra
                pred = walk_forward(df, target, kind, cols)
                if target == "move":
                    m = pred.notna()
                    y, h = df.loc[m, "y"].to_numpy(), pred[m].clip(lower=1e-6).to_numpy()
                    loss = pd.Series(qlike(y, h), index=df.index[m])
                    if base is None:
                        base = loss
                    d = (base - loss).groupby(df.loc[m, "week"]).mean()  # > 0: the family helps
                    hb = df.loc[m, "base8"].to_numpy() ** 2
                    vs_site = pd.Series(qlike(y, hb) - qlike(y, h)).groupby(df.loc[m, "week"].to_numpy()).mean()
                    s = dict(qlike_model=loss.mean(), gain=d.mean(), t=hac_tstat(d.to_numpy(), 4))
                    print(f"  {kind:8s} {name:9s} n={m.sum():,}  QLIKE {loss.mean():.4f}  gain vs price "
                          f"{d.mean():+.4f} (t {s['t']:+.2f})  vs site band t {hac_tstat(vs_site.to_numpy(), 4):+.2f}")
                else:
                    y, wk = ("x_runup", "runup_week") if target == "runup" else ("x_ret", "week")
                    ic, ict, sp, spt = spread_t(df, pred, y, wk)
                    s = dict(qlike_model=np.nan, gain=sp, t=spt)
                    print(f"  {kind:8s} {name:9s} IC {ic:+.4f} (t {ict:+.2f})  net quintile spread "
                          f"{sp * 1e4:+7.1f} bps/week (t {spt:+.2f})")
                log_trial(f"families {target}", name, kind, cols, s)
        print()


if __name__ == "__main__":
    main()
