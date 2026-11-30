"""Can a small 1D CNN that learns its own features from raw 5-minute bars rank stocks by their next 60 minutes?

Decisions at the close of bars 18, 36 and 54 (11:05, 12:35 and 14:05 ET; bar 0 is 9:30-9:35). Input: the last 60
bars (returns and ranges scaled by the window's own volatility, volume z-scores, and a flag on the overnight return),
plus the window volatility and the decision moment, so the CNN sees what the hand-feature baseline sees. Target: the
log return from the next traded open to the last traded close within 12 bars, minus that moment's cross-sectional
median. Walk-forward: each test year from 2020 is scored by models trained on all earlier years.

Leakage rules
- Eligibility uses only what is known at the decision: the previous session complete, today's bars up to the decision
  present, and at least MIN_STOCKS eligible stocks at that moment. Missing future bars do not remove a sample; the
  trade enters at the first traded open and exits at the last traded close in the holding window. A sample with no
  trade at all in that window is unresolved, counted and dropped.
- Early stopping and the objective choice (classify above-median vs regress the scaled excess return) use the last
  10% of training *dates*, so one cross-section is never split. The GBM (XGBoost, same hand features as before) uses
  the same date-based tail and the same objective choice.

Scoring (validation 2022-2026 is the verdict; 2020-2021 is reported)
- IC: Spearman with average ranks, per moment, averaged per day. HAC t over days.
- P&L: per $1 long and $1 short, top decile long, bottom decile short, equal weight, simple returns; 1.5 bps per side
  per leg, so 6 bps per round trip. The three trades of a day do not overlap (11:05-12:05, 12:35-13:35,
  14:05-15:05), so the same capital is reused and the daily P&L is their sum. Ties at the decile edge are broken by
  a fixed random key, not by row order.
- CNN vs GBM: paired HAC t on daily IC and P&L differences, reported separately from whether the CNN works at all.
- Controls: CNN retrained on labels shuffled within each cross-section (keeps the market's structure, breaks the
  link to each stock's window), several seeds; any |IC t| above 3, in either direction, fails the control.

Pre-registered verdict: validation IC > 0 with HAC t > 3, validation net P&L > 0 with HAC t > 3, all shuffled
controls |IC t| < 3. "Adds over GBM" is a second verdict: paired IC t > 2.

    python research/test_cnn_discovery.py                       # real data from stock_5min/
    python research/test_cnn_discovery.py --synthetic           # one planted pattern, quick pipeline check
    python research/test_cnn_discovery.py --suite               # sensitivity: null, 3 strengths, a changing effect
    options: --device cpu|cuda|xla  --shuffles N  --seeds N  --out PATH
Real and --synthetic runs save every row's scores to research/.cache/ for research/cnn_diagnostics.py.
"""

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
import xgboost as xgb
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.common import NYSE, T_CRIT, hac_tstat  # noqa: E402

BARS, WIN, HOLD = 78, 60, 12
MOMENTS = (18, 36, 54)
MIN_STOCKS = 20
CLIP = 5.0
COST_SIDE_BPS = 1.5  # per side per leg: 2 legs x 2 sides = 6 bps per round trip
T_PAIR = 2.0
FIRST_TEST, VAL_START = 2020, 2022
VAL_FRAC = 0.10
EPOCHS, PATIENCE, BATCH, LR = 10, 2, 512, 1e-3
SEED = 0
CH = 4  # scaled return, scaled range, volume z, overnight flag
HAND = ["r1", "r3", "r6", "r12", "r24", "r60", "vol60", "vol12", "range12", "volz1", "volz6", "pos", "moment"]
DEVICE = "cpu"
UNRESOLVED = [0, 0]  # dropped (no trade in the holding window), all eligible


# ---------------- data ----------------
def day_grid(df: pd.DataFrame):
    """One instrument's bars -> dates and (n_days, 78) O/H/L/C/V grids, NaN where a bar is missing."""
    df = df.drop_duplicates("t")
    i = ((df["t"].dt.hour * 60 + df["t"].dt.minute - 570) // 5).to_numpy()
    df = df[(i >= 0) & (i < BARS)]
    i = i[(i >= 0) & (i < BARS)]
    if df.empty:
        return None
    day = df["t"].dt.normalize().to_numpy()
    dates, row = np.unique(day, return_inverse=True)
    out = []
    for k in "ohlcv":
        g = np.full((len(dates), BARS), np.nan)
        g[row, i] = df[k].to_numpy(np.float64)
        out.append(g)
    return dates, *out


def build(inst: str, df: pd.DataFrame, prev_day: dict):
    """Windows, aux inputs, hand features and outcomes at each decision moment for one instrument."""
    got = day_grid(df)
    if got is None:
        return None
    dates, O, H, L, C, V = got
    full = np.isfinite(np.stack([O, H, L, C, V])).all((0, 2))
    ok = np.r_[False, [prev_day.get(pd.Timestamp(d)) == pd.Timestamp(p) for p, d in zip(dates[:-1], dates[1:], strict=True)]]
    ok[1:] &= full[:-1]  # the previous session is complete (known before today's open)
    di0 = np.where(ok)[0]
    if len(di0) == 0:
        return None
    out = []
    with np.errstate(divide="ignore", invalid="ignore"):
        for m, i in enumerate(MOMENTS):
            seen = np.isfinite(np.stack([O, H, L, C, V])[:, di0, : i + 1]).all((0, 2))  # today's bars so far
            di = di0[seen]
            if len(di) == 0:
                continue
            two = lambda A: np.concatenate([A[di - 1], A[di]], axis=1)  # noqa: E731
            h, l, c, v = two(H), two(L), two(C), two(V)
            j = BARS + i
            r = np.diff(np.log(c[:, j - WIN : j + 1]), axis=1)
            rng = np.log(h[:, j - WIN + 1 : j + 1] / l[:, j - WIN + 1 : j + 1])
            lv = np.log1p(v[:, j - WIN + 1 : j + 1])
            sd = r.std(1, keepdims=True)
            vz = (lv - lv.mean(1, keepdims=True)) / lv.std(1, keepdims=True)
            on = np.zeros_like(r)
            on[:, BARS - (j - WIN) - 1] = 1.0  # the return that spans the overnight gap
            x = np.clip(np.nan_to_num(np.stack([r / sd, rng / sd, vz, on], axis=2), nan=0, posinf=0, neginf=0),
                        -CLIP, CLIP)  # fmt: skip
            cs = np.cumsum(r[:, ::-1], axis=1)
            hi, lo = h[:, j - WIN + 1 : j + 1].max(1), l[:, j - WIN + 1 : j + 1].min(1)
            hand = np.column_stack([cs[:, 0], cs[:, 2], cs[:, 5], cs[:, 11], cs[:, 23], cs[:, 59], sd[:, 0],
                                    r[:, -12:].std(1), rng[:, -12:].mean(1) / sd[:, 0], vz[:, -1],
                                    vz[:, -6:].mean(1), (c[:, j] - lo) / (hi - lo), np.full(len(di), m)])  # fmt: skip
            aux = np.column_stack([np.log(sd[:, 0]), *(np.full(len(di), float(m == k)) for k in range(3))])
            # outcome: first traded open after the decision, last traded close by the end of the holding window
            Os, Cs = O[di, i + 1 : i + HOLD + 1], C[di, i + 1 : i + HOLD + 1]
            fo, has_o = np.isfinite(Os).argmax(1), np.isfinite(Os).any(1)
            lc, has_c = HOLD - 1 - np.isfinite(Cs[:, ::-1]).argmax(1), np.isfinite(Cs).any(1)
            rr = np.arange(len(di))
            fwd = np.where(has_o & has_c & (lc >= fo), np.log(Cs[rr, lc] / Os[rr, fo]), np.nan)
            good = (sd[:, 0] > 0) & np.isfinite(hand).all(1) & np.isfinite(aux).all(1)  # decision-time only
            out.append(dict(x=x[good].astype(np.float16), aux=aux[good].astype(np.float32),
                            hand=hand[good].astype(np.float32), fwd=fwd[good], date=dates[di][good],
                            moment=np.full(good.sum(), m), inst=np.full(good.sum(), inst)))  # fmt: skip
    return out


def assemble(pieces):
    """Stack, filter moments by the eligible count, drop unresolved outcomes, add excess return and targets."""
    pieces = [p for p in pieces if p is not None and len(p["fwd"])]
    cat = lambda k: np.concatenate([p[k] for p in pieces])  # noqa: E731
    meta = pd.DataFrame({"date": pd.to_datetime(cat("date")), "moment": cat("moment"), "inst": cat("inst"),
                         "fwd": cat("fwd")})  # fmt: skip
    X, A, Hf = cat("x"), cat("aux"), cat("hand")
    meta["n_elig"] = meta.groupby(["date", "moment"])["fwd"].transform("size")
    eligible = (meta["n_elig"] >= MIN_STOCKS).to_numpy()
    resolved = np.isfinite(meta["fwd"].to_numpy())
    UNRESOLVED[0] += int((eligible & ~resolved).sum())
    UNRESOLVED[1] += int(eligible.sum())
    keep = eligible & resolved
    meta, X, A, Hf = meta[keep].reset_index(drop=True), X[keep], A[keep], Hf[keep]
    order = np.lexsort((meta["moment"].to_numpy(), meta["date"].to_numpy()))
    meta, X, A, Hf = meta.iloc[order].reset_index(drop=True), X[order], A[order], Hf[order]
    g = meta.groupby(["date", "moment"])["fwd"]
    meta["excess"] = meta["fwd"] - g.transform("median")
    meta["z"] = np.clip(meta["excess"] / g.transform("std"), -CLIP, CLIP).fillna(0.0)
    meta["label"] = (meta["excess"] > 0).astype(np.float32)
    meta["year"] = meta["date"].dt.year
    meta["gid"] = meta.groupby(["date", "moment"]).ngroup()
    return meta, X, A, Hf


def load_real():
    files = sorted(Path("stock_5min").rglob("*.parquet"))
    if not files:
        sys.exit("no files in stock_5min/ (run python -m data_tools.download_intraday first)")
    by_inst = {}
    for f in files:
        by_inst.setdefault(f.stem, []).append(f)
    cal = NYSE.valid_days("2016-06-01", pd.Timestamp.today()).tz_localize(None)
    prev_day = dict(zip(cal[1:], cal[:-1], strict=True))
    pieces = []
    for k, (inst, fs) in enumerate(sorted(by_inst.items())):
        df = pd.concat([pd.read_parquet(f, columns=["t", "o", "h", "l", "c", "v"]) for f in fs])
        df["t"] = pd.to_datetime(df["t"])
        pieces += build(inst, df, prev_day) or []
        if (k + 1) % 50 == 0:
            print(f"  built {k + 1}/{len(by_inst)} instruments")
    return assemble(pieces)


def load_synthetic(phi=-0.3, phi_late=None, n_stocks=60, seed=SEED, end="2021-12-31"):
    """Planted pattern: each stock's idiosyncratic 5-minute return partly reverses the previous one (AR(1), phi).
    Realism: a common market factor, volatility clustering across days, an intraday U-shape, a few missing bars.
    phi_late, if given, replaces phi from 2020 on (an effect that weakens out of sample)."""
    rng = np.random.default_rng(seed)
    cal = pd.bdate_range("2017-01-02", end)
    prev_day = dict(zip(cal[1:], cal[:-1], strict=True))
    clock = pd.timedelta_range("09:30:00", periods=BARS, freq="5min")
    t = (cal.to_numpy()[:, None] + clock.to_numpy()[None, :]).ravel()
    late = np.repeat(cal >= pd.Timestamp("2020-01-01"), BARS)
    u = np.tile(1 + 0.8 * np.linspace(-1, 1, BARS) ** 2, len(cal))  # intraday U-shape
    lv_m = np.zeros(len(cal))
    for k in range(1, len(cal)):  # market log-vol AR(1) by day
        lv_m[k] = 0.95 * lv_m[k - 1] + 0.2 * rng.standard_normal()
    mkt = rng.standard_normal(len(t)) * 0.0008 * np.repeat(np.exp(lv_m), BARS) * u
    pieces = []
    for s in range(n_stocks):
        vol = rng.uniform(0.001, 0.004)
        lv = np.zeros(len(cal))
        for k in range(1, len(cal)):
            lv[k] = 0.9 * lv[k - 1] + 0.25 * rng.standard_normal()
        e = rng.standard_normal(len(t)) * vol * np.repeat(np.exp(lv), BARS) * u
        ph = np.where(late, phi if phi_late is None else phi_late, phi)
        idio = np.empty_like(e)
        idio[0] = e[0]
        for k in range(1, len(e)):  # time-varying AR(1); a loop because phi can change
            idio[k] = ph[k] * idio[k - 1] + e[k]
        r = rng.uniform(0.6, 1.4) * mkt + idio
        c = 50 * np.exp(np.cumsum(r))
        o = np.r_[c[0], c[:-1]]
        wig = np.abs(rng.standard_normal((2, len(t)))) * vol * 0.5
        df = pd.DataFrame({"t": t, "o": o, "h": np.maximum(o, c) * np.exp(wig[0]),
                           "l": np.minimum(o, c) * np.exp(-wig[1]), "c": c,
                           "v": rng.lognormal(8, 0.6, len(t)).round()})  # fmt: skip
        drop = rng.random(len(t)) < 0.0005
        pieces += build(f"SYN{s:02d}", df[~drop], prev_day) or []
    return assemble(pieces)


# ---------------- models ----------------
class CausalConv(nn.Module):
    def __init__(self, cin, cout, k, d):
        super().__init__()
        self.pad = (k - 1) * d
        self.conv = nn.Conv1d(cin, cout, k, dilation=d)

    def forward(self, x):
        return self.conv(F.pad(x, (self.pad, 0)))


class Net(nn.Module):
    def __init__(self, ch=32, k=5, n_aux=4):
        super().__init__()
        self.convs = nn.ModuleList([CausalConv(CH, ch, k, 1), CausalConv(ch, ch, k, 2), CausalConv(ch, ch, k, 4)])
        self.head = nn.Sequential(nn.Linear(ch + 4 * ch + n_aux, 32), nn.ReLU(), nn.Dropout(0.1), nn.Linear(32, 1))

    def forward(self, x, a):  # x: (batch, 60, CH), a: (batch, n_aux)
        z = x.permute(0, 2, 1)
        for conv in self.convs:
            z = F.relu(conv(z))
        return self.head(torch.cat([z.mean(2), z[:, :, -4:].flatten(1), a], 1)).squeeze(1)


def sync():
    if DEVICE == "xla":
        import torch_xla

        torch_xla.sync()


def dev():
    if DEVICE == "xla":
        import torch_xla

        return torch_xla.device()
    return torch.device(DEVICE)


def predict(net, X, A):
    net.eval()
    out = []
    with torch.no_grad():
        for s in range(0, len(X), 4096):
            xb = torch.from_numpy(X[s : s + 4096].astype(np.float32)).to(dev())
            ab = torch.from_numpy(((A[s : s + 4096] - net.a_mu) / net.a_sd).astype(np.float32)).to(dev())
            out.append(net(xb, ab).cpu().numpy())
    return np.concatenate(out)


def tail_cut(dates: np.ndarray) -> int:
    """First row of the last VAL_FRAC of training dates (rows are sorted by date)."""
    u = np.unique(dates)
    return int(np.searchsorted(dates, u[int(len(u) * (1 - VAL_FRAC))]))


def train_cnn(X, A, target, kind, cut, seed):
    """Adam; BCE on the above-median label or MSE on the scaled excess. Early stopping on rows [cut:]."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    net = Net().to(dev())
    net.a_mu, net.a_sd = A[:cut].mean(0), A[:cut].std(0) + 1e-6
    An = ((A - net.a_mu) / net.a_sd).astype(np.float32)
    opt = torch.optim.Adam(net.parameters(), lr=LR, weight_decay=1e-5)
    lossf = nn.BCEWithLogitsLoss() if kind == "clf" else nn.MSELoss()
    yv = target[cut:].astype(np.float64)
    best, best_state, bad, ep = np.inf, None, 0, 0
    for ep in range(EPOCHS):
        net.train()
        idx = rng.permutation(cut)
        for s in range(0, cut, BATCH):
            b = np.sort(idx[s : s + BATCH])
            xb = torch.from_numpy(X[b].astype(np.float32)).to(dev())
            ab = torch.from_numpy(An[b]).to(dev())
            loss = lossf(net(xb, ab), torch.from_numpy(target[b].astype(np.float32)).to(dev()))
            opt.zero_grad()
            loss.backward()
            opt.step()
            sync()
        p = predict(net, X[cut:], A[cut:])
        if kind == "clf":
            q = np.clip(1 / (1 + np.exp(-p)), 1e-6, 1 - 1e-6)
            vloss = float(-(yv * np.log(q) + (1 - yv) * np.log(1 - q)).mean())
        else:
            vloss = float(((p - yv) ** 2).mean())
        if vloss < best - 1e-5:
            best, bad = vloss, 0
            best_state = {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
            if bad >= PATIENCE:
                break
    net.load_state_dict(best_state)
    return net, ep + 1


def train_gbm(Hf, target, kind, cut):
    params = dict(n_estimators=300, learning_rate=0.05, max_leaves=31, grow_policy="lossguide", min_child_weight=50,
                  tree_method="hist", early_stopping_rounds=20, random_state=SEED, n_jobs=8)  # fmt: skip
    m = xgb.XGBClassifier(**params) if kind == "clf" else xgb.XGBRegressor(**params)
    m.fit(Hf[:cut], target[:cut], eval_set=[(Hf[cut:], target[cut:])], verbose=False)
    return m


def gbm_predict(m, Hf):
    return m.predict_proba(Hf)[:, 1] if isinstance(m, xgb.XGBClassifier) else m.predict(Hf)


def shuffle_within(y: np.ndarray, gid: np.ndarray, seed: int) -> np.ndarray:
    """Permute targets inside each cross-section (gid is sorted, so groups are contiguous)."""
    r = np.random.default_rng(seed)
    perm = np.lexsort((r.random(len(y)), gid))
    return y[perm]


# ---------------- scoring ----------------
def score(meta: pd.DataFrame, s: np.ndarray) -> pd.DataFrame:
    """Per day: mean Spearman IC (average ranks) over moments, and summed net P&L (bps) of the decile trades."""
    tie = np.random.default_rng(12345).random(len(meta))
    d = pd.DataFrame({"g": meta["gid"].to_numpy(), "date": meta["date"].to_numpy(), "s": s,
                      "x": meta["excess"].to_numpy(), "r": np.expm1(meta["fwd"].to_numpy()), "tie": tie})  # fmt: skip
    gb = d.groupby("g")
    d["ic_s"], d["ic_x"] = gb["s"].rank(method="average"), gb["x"].rank(method="average")
    d = d.sort_values(["g", "s", "tie"])
    d["pos"] = d.groupby("g").cumcount()
    n = d.groupby("g")["s"].transform("size")
    k = np.maximum(n // 10, 1)
    d["leg"] = np.where(d["pos"] >= n - k, 1, np.where(d["pos"] < k, -1, 0))
    per = pd.DataFrame({
        "date": gb["date"].first(),
        "ic": d.groupby("g")[["ic_s", "ic_x"]].corr().unstack().iloc[:, 1],
        "pnl": d[d["leg"] == 1].groupby("g")["r"].mean() - d[d["leg"] == -1].groupby("g")["r"].mean(),
    })
    per["ic"] = per["ic"].fillna(0.0)  # constant predictions carry no ranking information
    per["pnl"] = (per["pnl"] * 1e4 - 4 * COST_SIDE_BPS).where(per["pnl"].notna())
    return per.groupby("date").agg(ic=("ic", "mean"), pnl=("pnl", "sum"))


def tail_ic(meta: pd.DataFrame, s: np.ndarray) -> float:
    return float(score(meta, s)["ic"].mean())


def summarize(daily: pd.DataFrame) -> dict:
    return dict(ic=daily["ic"].mean(), ic_t=hac_tstat(daily["ic"].to_numpy(), 5), pnl=daily["pnl"].mean(),
                pnl_t=hac_tstat(daily["pnl"].to_numpy(), 5), days=len(daily))  # fmt: skip


# ---------------- run ----------------
def walk_forward(meta, X, A, Hf, shuffles, quiet=False):
    t0 = time.time()
    y, z, gid = meta["label"].to_numpy(np.float32), meta["z"].to_numpy(np.float32), meta["gid"].to_numpy()
    years = sorted(y_ for y_ in meta["year"].unique() if y_ >= FIRST_TEST)
    scores = {m: np.full(len(meta), np.nan) for m in ["cnn", "gbm", *(f"shuf{k}" for k in range(shuffles))]}
    yr_arr, dates = meta["year"].to_numpy(), meta["date"].to_numpy()
    choice = []
    for yr in years:
        n_tr = int(np.searchsorted(yr_arr, yr))
        te = slice(n_tr, int(np.searchsorted(yr_arr, yr, side="right")))
        cut = tail_cut(dates[:n_tr])
        tail = meta.iloc[cut:n_tr]
        fits = {}
        for kind, tgt in [("clf", y), ("reg", z)]:
            net, ep = train_cnn(X[:n_tr], A[:n_tr], tgt[:n_tr], kind, cut, SEED + yr)
            fits[kind] = (net, ep, tail_ic(tail, predict(net, X[cut:n_tr], A[cut:n_tr])))
        kind = max(fits, key=lambda k: fits[k][2])
        net, ep, _ = fits[kind]
        scores["cnn"][te] = predict(net, X[te], A[te])
        tgt = y if kind == "clf" else z
        for k in range(shuffles):
            ys = shuffle_within(tgt[:n_tr], gid[:n_tr], SEED + yr * 10 + k)
            sh, _ = train_cnn(X[:n_tr], A[:n_tr], ys, kind, cut, SEED + yr * 10 + k + 1)
            scores[f"shuf{k}"][te] = predict(sh, X[te], A[te])
        g = {kd: train_gbm(Hf[:n_tr], tg[:n_tr], kd, cut) for kd, tg in [("clf", y), ("reg", z)]}
        g_ic = {kd: tail_ic(tail, gbm_predict(m, Hf[cut:n_tr])) for kd, m in g.items()}
        gk = max(g_ic, key=g_ic.get)
        scores["gbm"][te] = gbm_predict(g[gk], Hf[te])
        choice.append(dict(year=yr, cnn_kind=kind, cnn_epochs=ep, cnn_tail_clf=fits["clf"][2],
                           cnn_tail_reg=fits["reg"][2], gbm_kind=gk, gbm_tail_clf=g_ic["clf"],
                           gbm_tail_reg=g_ic["reg"]))  # fmt: skip
        if not quiet:
            print(f"  {yr}: train {n_tr:,} test {te.stop - te.start:,}, CNN {kind} (tail IC clf "
                  f"{fits['clf'][2]:+.4f} reg {fits['reg'][2]:+.4f}, {ep} epochs), GBM {gk}, {time.time() - t0:.0f}s")
    return scores, years, choice


def dump(meta, Hf, scores, choice, path: Path):
    """Every row (all years, so baselines can train on pre-test years) with outcomes, hand features and scores."""
    df = meta[["date", "moment", "inst", "year", "gid", "n_elig", "fwd", "excess", "z", "label"]].copy()
    for j, name in enumerate(HAND):
        df[f"h_{name}"] = Hf[:, j]
    for k, v in scores.items():
        df[f"s_{k}"] = v
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    pd.DataFrame(choice).to_csv(path.with_suffix(".choice.csv"), index=False)
    print(f"saved {len(df):,} rows to {path} (objective choices in {path.with_suffix('.choice.csv').name})")


def report(meta, scores, mask, label):
    daily = {m: score(meta[mask], s[mask]) for m, s in scores.items()}
    res = {m: summarize(d) for m, d in daily.items()}
    print(f"\n{label}: per-day averages, HAC t over days (P&L net of {4 * COST_SIDE_BPS:.0f} bps per trade, 3 trades)")
    print(f"{'model':10s}{'IC':>9s}{'IC t':>8s}{'P&L bps/day':>13s}{'P&L t':>8s}{'days':>7s}")
    for m, r in res.items():
        print(f"{m:10s}{r['ic']:+9.4f}{r['ic_t']:+8.2f}{r['pnl']:+13.2f}{r['pnl_t']:+8.2f}{r['days']:7d}")
    dc, dg = daily["cnn"], daily["gbm"]
    pic = hac_tstat((dc["ic"] - dg["ic"]).dropna().to_numpy(), 5)
    ppl = hac_tstat((dc["pnl"] - dg["pnl"]).dropna().to_numpy(), 5)
    print(f"CNN - GBM paired: IC diff {(dc['ic'] - dg['ic']).mean():+.4f} (t {pic:+.2f}), "
          f"P&L diff {(dc['pnl'] - dg['pnl']).mean():+.2f} bps/day (t {ppl:+.2f})")
    return res, pic


def verdicts(res, pic, label):
    c = res["cnn"]
    shuf_t = [r["ic_t"] for m, r in res.items() if m.startswith("shuf")]
    checks = {f"CNN IC > 0, HAC t > {T_CRIT}": c["ic"] > 0 and c["ic_t"] > T_CRIT,
              f"net P&L > 0, HAC t > {T_CRIT}": c["pnl"] > 0 and c["pnl_t"] > T_CRIT,
              f"all {len(shuf_t)} shuffled controls |IC t| < {T_CRIT}": all(abs(t) < T_CRIT for t in shuf_t)}
    print()
    for k, v in checks.items():
        print(f"  [{'x' if v else ' '}] {k}")
    print(f"VERDICT {label}: {'PASS' if all(checks.values()) else 'FAIL'}")
    print(f"CNN adds over GBM (paired IC t > {T_PAIR}): {'YES' if pic > T_PAIR else 'NO'}")


def suite(shuffles, seeds):
    configs = [("null", 0.0, None), ("weak", -0.05, None), ("medium", -0.15, None), ("strong", -0.3, None),
               ("fading", -0.15, -0.05)]  # fmt: skip
    print(f"{'config':8s}{'seed':>5s}{'CNN IC':>9s}{'IC t':>7s}{'GBM IC':>9s}{'IC t':>7s}{'paired t':>9s}"
          f"{'shuf max|t|':>12s}{'found':>7s}")
    for name, phi, late in configs:
        for sd in range(seeds):
            meta, X, A, Hf = load_synthetic(phi, late, seed=sd)
            scores, _, _ = walk_forward(meta, X, A, Hf, shuffles, quiet=True)
            m = meta["year"].to_numpy() >= FIRST_TEST
            daily = {k: score(meta[m], s[m]) for k, s in scores.items()}
            r = {k: summarize(d) for k, d in daily.items()}
            pic = hac_tstat((daily["cnn"]["ic"] - daily["gbm"]["ic"]).to_numpy(), 5)
            st = max(abs(v["ic_t"]) for k, v in r.items() if k.startswith("shuf"))
            found = r["cnn"]["ic"] > 0 and r["cnn"]["ic_t"] > T_CRIT
            print(f"{name:8s}{sd:5d}{r['cnn']['ic']:+9.4f}{r['cnn']['ic_t']:+7.2f}{r['gbm']['ic']:+9.4f}"
                  f"{r['gbm']['ic_t']:+7.2f}{pic:+9.2f}{st:12.2f}{'yes' if found else 'no':>7s}", flush=True)
    print("Expected: null never found and controls clean; detection rising with strength.")


def main():
    global DEVICE
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--suite", action="store_true")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--shuffles", type=int, default=3)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--out", default=None, help="prediction dump (default research/.cache/cnn_preds[_synthetic].parquet)")
    args = ap.parse_args()
    DEVICE = args.device
    if args.suite:
        suite(max(1, args.shuffles), args.seeds)
        return
    meta, X, A, Hf = load_synthetic() if args.synthetic else load_real()
    print(f"{'SYNTHETIC' if args.synthetic else 'REAL'}: {len(meta):,} samples, {meta['inst'].nunique()} instruments, "
          f"{meta['date'].nunique()} days, {meta['date'].min().date()} to {meta['date'].max().date()}, device {DEVICE}")
    print(f"unresolved (eligible but no trade in the holding window): {UNRESOLVED[0]:,} of {UNRESOLVED[1]:,}")
    scores, years, choice = walk_forward(meta, X, A, Hf, args.shuffles)
    dump(meta, Hf, scores, choice, Path(args.out or f"research/.cache/cnn_preds{'_synthetic' * args.synthetic}.parquet"))
    yr = meta["year"].to_numpy()
    if args.synthetic:
        res, pic = report(meta, scores, yr >= FIRST_TEST, f"Test {years[0]}-{years[-1]}")
        verdicts(res, pic, "(synthetic)")
        return
    report(meta, scores, (yr >= FIRST_TEST) & (yr < VAL_START), f"Walk-forward {FIRST_TEST}-{VAL_START - 1}")
    res, pic = report(meta, scores, yr >= VAL_START, f"VALIDATION {VAL_START}-{years[-1]}")
    verdicts(res, pic, f"(validation {VAL_START}-{years[-1]})")


if __name__ == "__main__":
    main()
