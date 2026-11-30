"""Strategy rotation, holdings-based: does picking cross-sectional long-short strategies by trailing Sharpe beat
simply holding them?

    python -m research.test_strategy_rotation

Universe: top 150 instruments by 252-day dollar volume (close >= $5) at the end of the previous year, rebuilt from
stock_daily.parquet with the same rule as data_tools/build_universe.py.

Rules (identical for every portfolio compared):
- Execution. Signals use the close of day t; the trade is done at the open of t+1 and held to the open of t+2. A stock
  with no open at t+1 is not entered (its leg is renormalised); one with no open at t+2 exits at its last close.
  Decision dates whose exit lies beyond the data are dropped, never filled with zero.
- Library. 20 distinct signals, each a decile long-short (top tenth long, bottom tenth short, equal weight). The two
  orientations of a signal are exactly -1 times each other, and a selector may hold a signal in one orientation only.
  Ties at the decile edge are broken by a fixed random stock order, independent of the signal.
- Holdings and costs. Every portfolio's stock weights are built first (the average of its constituents' weights, so
  opposite trades cancel), then charged 5 bps per side on the change in those weights and a 0.25%/yr borrow fee on
  short notional.
- Capital. Returns are per $1 of capital, against which a single strategy is $1 long and $1 short. Cash and short
  proceeds earn nothing (read results as excess returns). Weights are rebuilt daily; capital is not compounded.
- Dates. Discovery 2017-2021, validation 2022-2026, fixed. Anything chosen from data (the fixed strategy, the
  ensemble's orientations) is chosen on discovery only.

Portfolios:
  fixed      the single oriented strategy with the best discovery net Sharpe, frozen
  ensemble   all 20 signals, each oriented by its discovery net Sharpe sign, equal weight
  top5       every Friday close, the 5 oriented strategies with the best trailing net Sharpe, skipping any whose
             trailing returns correlate above 0.7 with one already picked; 1/5 of capital each
  top5_abst  the same, but only strategies with trailing Sharpe > 1.0 are eligible; unfilled slots stay in cash
  random     1,000 complete histories that pick 5 distinct signals at random each week, random orientation, same rules

Pre-registered verdict (63-day lookback top5, validation): net return > 0 with HAC t > 3.0, beats the ensemble
(paired HAC t > 2.0) and the fixed strategy (paired HAC t > 2.0), and its Sharpe lies above the 95th percentile of
the random histories. The 21- and 126-day lookbacks and the abstaining variant are reported, not used for the verdict.
"""

import numpy as np
import pandas as pd

from research.common import T_CRIT, hac_tstat, verdict

COST, BORROW = 0.0005, 0.0025
TOP_N, PICK, DRAWS = 150, 5, 1000
LOOKBACKS, PRIMARY = (63, 21, 126), 63
CORR_MAX, SHARPE_MIN, T_PAIR = 0.7, 1.0, 2.0
VAL_START = pd.Timestamp("2022-01-01")
BLOCK, BOOT = 20, 2000
rng = np.random.default_rng(0)


# ---------- data and universe ----------
def load():
    df = pd.read_parquet("stock_daily.parquet", columns=["t", "o", "h", "l", "c", "v", "instrument", "dv252"])
    df["t"] = pd.to_datetime(df["t"])
    uni = {}
    for year in range(2017, 2027):
        cutoff = pd.Timestamp(f"{year - 1}-12-31")
        snap = df[(df["t"] <= cutoff) & (df["t"] > cutoff - pd.Timedelta(days=10))].sort_values("t")
        snap = snap.groupby("instrument").tail(1)
        snap = snap[(snap["c"] >= 5) & snap["dv252"].notna()].nlargest(TOP_N, "dv252")
        uni[year] = set(snap["instrument"])
    insts = sorted(set().union(*uni.values()))
    df = df[df["instrument"].isin(insts)]
    wide = {k: df.pivot(index="t", columns="instrument", values=k).sort_index() for k in "ohlcv"}
    dates = wide["c"].index
    member = pd.DataFrame(False, index=dates, columns=wide["c"].columns)
    for year, s in uni.items():
        member.loc[dates.year == year, sorted(s)] = True
    member &= wide["c"].notna()
    return wide, member


def signals(O, H, L, C, V):
    """Known at the close of t. One orientation each; the selector chooses the sign."""
    ret = C / C.shift(1) - 1
    logret = np.log(C / C.shift(1))

    def rsi(n):
        d = C.diff()
        up = d.clip(lower=0).ewm(alpha=1 / n, min_periods=n).mean()
        dn = (-d.clip(upper=0)).ewm(alpha=1 / n, min_periods=n).mean()
        return 100 - 100 / (1 + up / dn)

    return {
        "ret1": ret, "ret2": C / C.shift(2) - 1, "mom5": C / C.shift(5) - 1, "mom21": C / C.shift(21) - 1,
        "mom63": C / C.shift(63) - 1, "mom126x21": C.shift(21) / C.shift(126) - 1,
        "mom252x21": C.shift(21) / C.shift(252) - 1,
        "vol21": logret.rolling(21, min_periods=21).std(), "vol63": logret.rolling(63, min_periods=63).std(),
        "volshock": V / V.shift(1).rolling(20, min_periods=20).mean(), "gap": O / C.shift(1) - 1,
        "intraday": C / O - 1, "near52wH": C / H.rolling(252, min_periods=252).max(),
        "maxret21": ret.rolling(21, min_periods=21).max(), "dollarvol": (C * V).rolling(21, min_periods=21).mean(),
        "hlrange21": ((H - L) / C).rolling(21, min_periods=21).mean(),
        "sma50dist": C / C.rolling(50, min_periods=50).mean() - 1,
        "sma200dist": C / C.rolling(200, min_periods=200).mean() - 1, "rsi14": rsi(14), "rsi2": rsi(2),
    }  # fmt: skip


def decile_weights(s: pd.DataFrame, member: pd.DataFrame, enter: pd.DataFrame, tiebreak: np.ndarray) -> np.ndarray:
    s = s.where(member)
    perm = s.columns[tiebreak]
    r = s[perm].rank(axis=1, method="first")[s.columns]  # ties broken by the fixed random column order
    n = s.notna().sum(axis=1)
    k = np.maximum((n / 10).round(), 1)
    long, short = r.gt(n - k, axis=0) & enter, r.le(k, axis=0) & enter
    nl, ns = long.sum(axis=1), short.sum(axis=1)
    w = long.div(nl.where(nl > 0), axis=0).fillna(0) - short.div(ns.where(ns > 0), axis=0).fillna(0)
    w[(n < 20) | (nl == 0) | (ns == 0)] = 0.0
    return w.to_numpy(np.float32)


# ---------- portfolio accounting ----------
def account(W: np.ndarray, R: np.ndarray) -> np.ndarray:
    """Daily net return of holdings W (days x stocks) earning R, with turnover cost and borrow."""
    gross = (W * R).sum(1)
    turn = np.abs(np.diff(W, axis=0, prepend=np.zeros((1, W.shape[1]), W.dtype))).sum(1)
    borrow = BORROW / 252 * np.clip(-W, 0, None).sum(1)
    return gross - COST * turn - borrow


def build_holdings(Wt: np.ndarray, weeks, picks) -> np.ndarray:
    """picks[w] = list of (signal, sign, weight) held for decision days weeks[w] = (start, end)."""
    W = np.zeros(Wt.shape[1:], np.float32)
    for (a, b), p in zip(weeks, picks, strict=True):
        for s, sign, wt in p:
            W[a:b] += sign * wt * Wt[s, a:b]
    return W


def trailing_picks(g, c, f, lb, abstain):
    """Oriented strategies to hold from Friday close f. Only returns realised by then (decision days <= f-2)."""
    if f - 1 - lb < 0:
        return []
    G, Cc = g[:, f - 1 - lb:f - 1], c[:, f - 1 - lb:f - 1]
    sign = np.sign(G.mean(1))
    net = sign[:, None] * G - Cc
    sd = net.std(1, ddof=1)
    sh = np.where(sd > 0, net.mean(1) / sd * np.sqrt(252), -np.inf)
    out = []
    for s in np.argsort(-sh, kind="stable"):
        if len(out) == PICK or (abstain and sh[s] <= SHARPE_MIN) or not np.isfinite(sh[s]):
            break
        x = sign[s] * G[s]
        if any(abs(np.corrcoef(x, sg * G[j])[0, 1]) > CORR_MAX for j, sg, _ in out):
            continue
        out.append((s, sign[s], 1 / PICK))
    return out


def stats(x: np.ndarray) -> dict:
    eq = np.cumsum(x)
    return dict(ann=x.mean() * 252, sharpe=x.mean() / x.std(ddof=1) * np.sqrt(252) if x.std() > 0 else np.nan,
                mdd=(eq - np.maximum.accumulate(eq)).min(), t=hac_tstat(x, 5))


def block_boot(x: np.ndarray) -> tuple:
    """95% moving-block bootstrap intervals for annualised mean and Sharpe."""
    n = len(x)
    starts = rng.integers(0, n - BLOCK, size=(BOOT, n // BLOCK + 1))
    idx = (starts[:, :, None] + np.arange(BLOCK)).reshape(BOOT, -1)[:, :n]
    xs = x[idx]
    m, s = xs.mean(1), xs.std(1, ddof=1)
    return np.percentile(m * 252, [2.5, 97.5]), np.percentile(m / s * np.sqrt(252), [2.5, 97.5])


def main():
    wide, member = load()
    O, H, L, C, V = (wide[k] for k in "ohlcv")
    enter = O.shift(-1).notna()
    exit_px = O.shift(-2).fillna(C.ffill().shift(-2).where(C.ffill().notna()))
    R = (exit_px / O.shift(-1) - 1).where(enter)
    dates = C.index
    sig = signals(O, H, L, C, V)
    names = list(sig)
    tiebreak = rng.permutation(C.shape[1])
    Wt = np.stack([decile_weights(sig[k], member, enter, tiebreak) for k in names])  # (signals, days, stocks)
    valid = R.index < dates[-2]  # exit at t+2 must exist
    active = (np.abs(Wt).sum(2) > 0).all(0) & valid
    first = int(np.argmax(active))
    keep = np.arange(first, int(np.where(valid)[0][-1]) + 1)
    Wt, Rn, d = Wt[:, keep], np.nan_to_num(R.to_numpy(np.float32)[keep]), dates[keep]
    print(f"{len(names)} signals, {Wt.shape[2]} instruments, decision days {d[0].date()} to {d[-1].date()}")

    # per-strategy gross and own trading cost (identical for both orientations)
    g = np.einsum("sdn,dn->sd", Wt, Rn)
    turn = np.abs(np.diff(Wt, axis=1, prepend=np.zeros_like(Wt[:, :1]))).sum(2)
    c = COST * turn + BORROW / 252 * np.clip(-Wt, 0, None).sum(2)

    # fixed evaluation dates; discovery-only choices
    disc = d < VAL_START
    dsh = np.array([(lambda x: x.mean() / x.std())(np.sign(g[s, disc].mean()) * g[s, disc] - c[s, disc])
                    for s in range(len(names))])  # fmt: skip
    dsign = np.sign(g[:, disc].mean(1))
    best = int(np.argmax(dsh))
    print(f"fixed: {names[best]}{'+' if dsign[best] > 0 else '-'} (discovery net Sharpe {dsh[best] * np.sqrt(252):+.2f})")
    print("ensemble orientations: " + ", ".join(f"{n}{'+' if s > 0 else '-'}" for n, s in zip(names, dsign, strict=True)))

    fridays = np.where(pd.Series(d).dt.day_of_week.to_numpy() == 4)[0]
    starts = fridays[fridays >= max(LOOKBACKS) + 1]
    weeks = list(zip(starts, np.r_[starts[1:], len(d)], strict=True))
    span = slice(weeks[0][0], len(d))
    dd = d[span]
    val = dd >= VAL_START

    series = {"fixed": account(dsign[best] * Wt[best], Rn),
              "ensemble": account(np.einsum("s,sdn->dn", dsign / len(names), Wt).astype(np.float32), Rn)}
    picks_log = {}
    for lb in LOOKBACKS:
        for abst in (False, True):
            p = [trailing_picks(g, c, a, lb, abst) for a, _ in weeks]
            key = f"top5{'_abst' if abst else ''} lb{lb}"
            series[key] = account(build_holdings(Wt, weeks, p), Rn)
            picks_log[key] = p
    series = {k: v[span] for k, v in series.items()}

    print(f"\n{DRAWS} random-selection histories...")
    rand_sh = {"disc": [], "val": []}
    for _ in range(DRAWS):
        p = [[(s, rng.choice([-1.0, 1.0]), 1 / PICK) for s in rng.choice(len(names), PICK, replace=False)]
             for _ in weeks]
        x = account(build_holdings(Wt, weeks, p), Rn)[span]
        for lab, m in [("disc", ~val), ("val", val)]:
            rand_sh[lab].append(stats(x[m])["sharpe"])
    rand_sh = {k: np.array(v) for k, v in rand_sh.items()}

    for lab, m in [("DISCOVERY", ~val), ("VALIDATION", val)]:
        rs = rand_sh["val" if lab[0] == "V" else "disc"]
        q = ", ".join(f"{v:+.2f}" for v in np.percentile(rs, [5, 50, 95]))
        print(f"\n=== {lab}: {dd[m][0].date()} to {dd[m][-1].date()}, {m.sum()} days (random Sharpe 5/50/95%: {q}) ===")
        print(f"{'portfolio':18s}{'ann':>8s}{'Sharpe':>8s}{'max dd':>8s}{'t':>7s}{'vs ens t':>10s}{'vs fixed t':>11s}"
              f"{'rand pct':>10s}")
        for k, x in series.items():
            s = stats(x[m])
            te = hac_tstat(x[m] - series["ensemble"][m], 5) if k != "ensemble" else np.nan
            tf = hac_tstat(x[m] - series["fixed"][m], 5) if k != "fixed" else np.nan
            print(f"{k:18s}{s['ann'] * 100:+7.1f}%{s['sharpe']:+8.2f}{s['mdd'] * 100:+7.0f}%{s['t']:+7.2f}"
                  f"{te:+10.2f}{tf:+11.2f}{(rs < s['sharpe']).mean() * 100:9.0f}%")

    prim = series[f"top5 lb{PRIMARY}"][val]
    ci_m, ci_s = block_boot(prim)
    yrs = val.sum() / 252
    mde = (T_CRIT + 0.84) / np.sqrt(yrs)
    p = picks_log[f"top5 lb{PRIMARY}"]
    held = pd.Series([names[s] + ("+" if sg > 0 else "-") for wk in p for s, sg, _ in wk]).value_counts() / len(p)
    abst = picks_log[f"top5_abst lb{PRIMARY}"]
    print(f"\ntop5 lb{PRIMARY} validation, {BLOCK}-day block bootstrap 95%: ann {ci_m[0] * 100:+.1f}% to "
          f"{ci_m[1] * 100:+.1f}%, Sharpe {ci_s[0]:+.2f} to {ci_s[1]:+.2f}")
    print(f"power: with {yrs:.1f} validation years, a t > {T_CRIT} pass at 80% power needs a true Sharpe of "
          f"about {mde:.2f}")
    print("most held (share of weeks): " + ", ".join(f"{n} {v:.0%}" for n, v in held.head(6).items()))
    print(f"abstaining variant: average {np.mean([len(w) for w in abst]):.1f} of 5 slots filled, "
          f"all cash in {np.mean([len(w) == 0 for w in abst]):.0%} of weeks")

    sp = stats(prim)
    te = hac_tstat(prim - series["ensemble"][val], 5)
    tf = hac_tstat(prim - series["fixed"][val], 5)
    pct = (rand_sh["val"] < sp["sharpe"]).mean()
    checks = {f"validation net > 0, HAC t > {T_CRIT}": sp["ann"] > 0 and sp["t"] > T_CRIT,
              f"beats ensemble, paired t > {T_PAIR}": te > T_PAIR,
              f"beats fixed, paired t > {T_PAIR}": tf > T_PAIR,
              "Sharpe above 95% of random histories": pct > 0.95}
    print()
    for k, v in checks.items():
        print(f"  [{'x' if v else ' '}] {k}")
    print(f"VERDICT (top5, {PRIMARY}-day lookback): {verdict(all(checks.values()))}")


if __name__ == "__main__":
    main()
