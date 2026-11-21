"""Can a small 1D CNN that learns its own features from raw 5-minute bars rank stocks by their next 60 minutes?

Pre-registered test (see research/PREREG_cnn.md once written). Decisions at the close of the 11:00, 12:30 and 14:00
bars; input is the last 60 bars; target is the log return from the next bar's open to the close 12 bars later, minus
that moment's cross-sectional median. Walk-forward: each test year from 2020 is scored by models trained on all earlier
years. Baseline: gradient boosting on 13 hand features from the same window. Control: the same CNN on shuffled labels.

    python research/test_cnn_discovery.py              # real data from stock_5min/ (data_tools/download_intraday.py)
    python research/test_cnn_discovery.py --synthetic  # planted reversal pattern; the pipeline must find it
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
from scipy.signal import lfilter
from sklearn.ensemble import HistGradientBoostingClassifier
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.common import NYSE, tstat  # noqa: E402

BARS, WIN, HOLD = 78, 60, 12
MOMENTS = (18, 36, 54)              # bar index of 11:00, 12:30, 14:00 (bar 0 starts 9:30)
MIN_STOCKS = 20
CLIP = 5.0
COST_BPS = 6.0
T_PASS, T_CONTROL = 2.24, 3.0
FIRST_TEST = 2020
VAL_FRAC = 0.10
EPOCHS, PATIENCE, BATCH, LR = 10, 2, 512, 1e-3
SEED = 0
HAND = ["r1", "r3", "r6", "r12", "r24", "r60", "vol60", "vol12", "range12", "volz1", "volz6", "pos", "moment"]
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


# ---------------- data ----------------
def day_arrays(df: pd.DataFrame):
    """One instrument's bars -> dates and (n_days, 78) O/H/L/C/V for days with all 78 bars."""
    df = df.drop_duplicates("t")
    idx = (df["t"].dt.hour * 60 + df["t"].dt.minute - 570) // 5
    df = df.assign(i=idx.to_numpy(), date=df["t"].dt.normalize())
    df = df[(df["i"] >= 0) & (df["i"] < BARS)]
    df = df[df.groupby("date")["i"].transform("size") == BARS].sort_values(["date", "i"])
    if df.empty:
        return None
    dates = df["date"].to_numpy()[::BARS]
    arr = [df[k].to_numpy(dtype=np.float64).reshape(-1, BARS) for k in "ohlcv"]
    return dates, *arr


def build(inst: str, df: pd.DataFrame, prev_day: dict):
    """Windows, hand features and forward returns at each decision moment for one instrument."""
    got = day_arrays(df)
    if got is None:
        return None
    dates, O, H, L, C, V = got
    ok = np.r_[False, [prev_day.get(pd.Timestamp(d)) == pd.Timestamp(p) for p, d in zip(dates[:-1], dates[1:], strict=True)]]
    di = np.where(ok)[0]
    if len(di) == 0:
        return None
    two = lambda A: np.concatenate([A[di - 1], A[di]], axis=1)      # previous session + today, 156 bars
    h, l, c, v = two(H), two(L), two(C), two(V)
    out = []
    with np.errstate(divide="ignore", invalid="ignore"):
        for m, i in enumerate(MOMENTS):
            j = BARS + i
            r = np.diff(np.log(c[:, j - WIN:j + 1]), axis=1)               # 60 close-to-close log returns
            rng = np.log(h[:, j - WIN + 1:j + 1] / l[:, j - WIN + 1:j + 1])
            lv = np.log1p(v[:, j - WIN + 1:j + 1])
            sd = r.std(1, keepdims=True)
            vz = (lv - lv.mean(1, keepdims=True)) / lv.std(1, keepdims=True)
            x = np.clip(np.nan_to_num(np.stack([r / sd, rng / sd, vz], axis=2), nan=0, posinf=0, neginf=0),
                        -CLIP, CLIP)
            cs = np.cumsum(r[:, ::-1], axis=1)
            hi, lo = h[:, j - WIN + 1:j + 1].max(1), l[:, j - WIN + 1:j + 1].min(1)
            hand = np.column_stack([cs[:, 0], cs[:, 2], cs[:, 5], cs[:, 11], cs[:, 23], cs[:, 59], sd[:, 0],
                                    r[:, -12:].std(1), rng[:, -12:].mean(1) / sd[:, 0], vz[:, -1],
                                    vz[:, -6:].mean(1), (c[:, j] - lo) / (hi - lo), np.full(len(di), m)])
            fwd = np.log(C[di, i + HOLD] / O[di, i + 1])
            good = np.isfinite(fwd) & (sd[:, 0] > 0) & np.isfinite(hand).all(1)
            out.append(dict(x=x[good].astype(np.float16), hand=hand[good].astype(np.float32), fwd=fwd[good],
                            date=dates[di][good], moment=np.full(good.sum(), m), inst=np.full(good.sum(), inst)))
    return out


def assemble(pieces):
    """Stack all samples, sort by time, keep moments with >= MIN_STOCKS stocks, add excess return and label."""
    pieces = [p for p in pieces if p is not None and len(p["fwd"])]
    cat = lambda k: np.concatenate([p[k] for p in pieces])
    meta = pd.DataFrame({"date": pd.to_datetime(cat("date")), "moment": cat("moment"), "inst": cat("inst"),
                         "fwd": cat("fwd")})
    X, Hf = cat("x"), cat("hand")
    meta["n"] = meta.groupby(["date", "moment"])["fwd"].transform("size")
    keep = (meta["n"] >= MIN_STOCKS).to_numpy()
    meta, X, Hf = meta[keep].reset_index(drop=True), X[keep], Hf[keep]
    order = np.lexsort((meta["moment"].to_numpy(), meta["date"].to_numpy()))
    meta, X, Hf = meta.iloc[order].reset_index(drop=True), X[order], Hf[order]
    meta["excess"] = meta["fwd"] - meta.groupby(["date", "moment"])["fwd"].transform("median")
    meta["label"] = (meta["excess"] > 0).astype(np.float32)
    meta["year"] = meta["date"].dt.year
    return meta, X, Hf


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


def load_synthetic(n_stocks=60, phi=-0.3, seed=SEED):
    """Planted pattern: every 5-minute return partly reverses the previous one (AR(1), phi < 0)."""
    rng = np.random.default_rng(seed)
    cal = pd.bdate_range("2017-01-02", "2021-12-31")
    prev_day = dict(zip(cal[1:], cal[:-1], strict=True))
    clock = pd.timedelta_range("09:30:00", periods=BARS, freq="5min")
    t = (cal.to_numpy()[:, None] + clock.to_numpy()[None, :]).ravel()
    pieces = []
    for s in range(n_stocks):
        vol = rng.uniform(0.001, 0.004)
        r = lfilter([1.0], [1.0, -phi], rng.standard_normal(len(t)) * vol)
        c = 50 * np.exp(np.cumsum(r))
        o = np.r_[c[0], c[:-1]]
        wig = np.abs(rng.standard_normal((2, len(t)))) * vol * 0.5
        df = pd.DataFrame({"t": t, "o": o, "h": np.maximum(o, c) * np.exp(wig[0]),
                           "l": np.minimum(o, c) * np.exp(-wig[1]), "c": c,
                           "v": rng.lognormal(8, 0.6, len(t)).round()})
        drop = rng.random(len(t)) < 0.0005                          # a few missing bars, to exercise the 78-bar filter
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
    def __init__(self, ch=32, k=5):
        super().__init__()
        self.convs = nn.ModuleList([CausalConv(3, ch, k, 1), CausalConv(ch, ch, k, 2), CausalConv(ch, ch, k, 4)])
        self.head = nn.Sequential(nn.Linear(ch + 4 * ch, 32), nn.ReLU(), nn.Dropout(0.1), nn.Linear(32, 1))

    def forward(self, x):                       # x: (batch, 60, 3)
        z = x.permute(0, 2, 1)
        for conv in self.convs:
            z = F.relu(conv(z))
        return self.head(torch.cat([z.mean(2), z[:, :, -4:].flatten(1)], 1)).squeeze(1)


def batches(n, size, rng=None):
    idx = rng.permutation(n) if rng is not None else np.arange(n)
    for s in range(0, n, size):
        yield idx[s:s + size]


def predict(net, X):
    net.eval()
    out = []
    with torch.no_grad():
        for b in batches(len(X), 4096):
            out.append(torch.sigmoid(net(torch.from_numpy(X[b].astype(np.float32)).to(DEVICE))).cpu().numpy())
    return np.concatenate(out)


def train_cnn(X, y, seed):
    """Adam + BCE; the last VAL_FRAC of training samples (by time) is the early-stopping set."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    cut = int(len(X) * (1 - VAL_FRAC))
    net = Net().to(DEVICE)
    opt = torch.optim.Adam(net.parameters(), lr=LR, weight_decay=1e-5)
    lossf = nn.BCEWithLogitsLoss()
    best, best_state, bad = np.inf, None, 0
    yv = y[cut:].astype(np.float64)
    for ep in range(EPOCHS):
        net.train()
        for b in batches(cut, BATCH, rng):
            xb = torch.from_numpy(X[b].astype(np.float32)).to(DEVICE)
            loss = lossf(net(xb), torch.from_numpy(y[b]).to(DEVICE))
            opt.zero_grad()
            loss.backward()
            opt.step()
        p = np.clip(predict(net, X[cut:]), 1e-6, 1 - 1e-6)
        vloss = float(-(yv * np.log(p) + (1 - yv) * np.log(1 - p)).mean())
        if vloss < best - 1e-5:
            best, bad = vloss, 0
            best_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
            if bad >= PATIENCE:
                break
    net.load_state_dict(best_state)
    return net, ep + 1


def train_gbm(Hf, y):
    gbm = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=500,
                                         early_stopping=True, validation_fraction=VAL_FRAC, n_iter_no_change=20,
                                         random_state=SEED)
    return gbm.fit(Hf, y)


# ---------------- scoring ----------------
def score_moments(meta: pd.DataFrame, s: np.ndarray) -> pd.DataFrame:
    """Per decision moment: Spearman IC and top-decile minus bottom-decile excess return (bps); averaged per day."""
    d = meta[["date", "moment", "excess"]].assign(s=s)
    g = d.groupby(["date", "moment"])
    d["rs"], d["rx"] = g["s"].rank(method="first"), g["excess"].rank()
    n = g["s"].transform("size")
    k = np.maximum(n // 10, 1)
    d["top"] = np.where(d["rs"] > n - k, d["excess"], np.nan)
    d["bot"] = np.where(d["rs"] <= k, d["excess"], np.nan)
    per = d.groupby(["date", "moment"]).apply(
        lambda x: pd.Series({"ic": np.corrcoef(x["rs"], x["rx"])[0, 1],
                             "spread": (x["top"].mean() - x["bot"].mean()) * 1e4}), include_groups=False)
    return per.groupby("date").mean()


def summarize(daily: pd.DataFrame) -> dict:
    net = daily["spread"] - COST_BPS
    return dict(ic=daily["ic"].mean(), ic_t=tstat(daily["ic"]), spread=daily["spread"].mean(),
                net=net.mean(), net_t=tstat(net), days=len(daily))


# ---------------- main ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    meta, X, Hf = load_synthetic() if args.synthetic else load_real()
    y = meta["label"].to_numpy(np.float32)
    print(f"{'SYNTHETIC' if args.synthetic else 'REAL'}: {len(meta):,} samples, {meta['inst'].nunique()} instruments, "
          f"{meta['date'].nunique()} days, {meta['date'].min().date()} to {meta['date'].max().date()}, device {DEVICE}")
    years = sorted(y_ for y_ in meta["year"].unique() if y_ >= FIRST_TEST)
    scores = {m: np.full(len(meta), np.nan) for m in ["cnn", "gbm", "shuffled"]}
    yr_arr = meta["year"].to_numpy()              # samples are sorted by date, so each split is a contiguous block:
    for yr in years:                              # slices are views, not copies of the ~400 MB window array
        tr = slice(0, int(np.searchsorted(yr_arr, yr)))
        te = slice(tr.stop, int(np.searchsorted(yr_arr, yr, side="right")))
        cnn, ep = train_cnn(X[tr], y[tr], SEED + yr)
        scores["cnn"][te] = predict(cnn, X[te])
        y_shuf = np.random.default_rng(SEED + yr).permutation(y[tr])
        shuf, ep_s = train_cnn(X[tr], y_shuf, SEED + yr + 1)
        scores["shuffled"][te] = predict(shuf, X[te])
        scores["gbm"][te] = train_gbm(Hf[tr], y[tr]).predict_proba(Hf[te])[:, 1]
        print(f"  {yr}: train {tr.stop:,} test {te.stop - te.start:,}, CNN epochs {ep}, shuffled epochs {ep_s}, "
              f"{time.time() - t0:.0f}s")

    test = meta["year"].to_numpy() >= FIRST_TEST
    res, by_year = {}, {}
    for m, s in scores.items():
        daily = score_moments(meta[test], s[test])
        res[m] = summarize(daily)
        by_year[m] = daily["ic"].groupby(daily.index.year).agg(["mean", tstat])
    print(f"\nTest {years[0]}-{years[-1]}, per-day averages, t-stats over days (cost {COST_BPS:.0f} bps)")
    print(f"{'model':10s}{'IC':>9s}{'IC t':>8s}{'spread bps':>12s}{'net bps':>9s}{'net t':>8s}{'days':>7s}")
    for m, r in res.items():
        print(f"{m:10s}{r['ic']:+9.4f}{r['ic_t']:+8.2f}{r['spread']:+12.2f}{r['net']:+9.2f}{r['net_t']:+8.2f}"
              f"{r['days']:7d}")
    print("\nIC by test year (mean, t):")
    for yr in years:
        print(f"  {yr}: " + "  ".join(f"{m} {by_year[m].at[yr, 'mean']:+.4f} ({by_year[m].at[yr, 'tstat']:+.2f})"
                                       for m in scores))

    c, g, sh = res["cnn"], res["gbm"], res["shuffled"]
    checks = {f"CNN IC > 0, t > {T_PASS}": c["ic"] > 0 and c["ic_t"] > T_PASS,
              f"spread - {COST_BPS:.0f} bps > 0, t > {T_PASS}": c["net"] > 0 and c["net_t"] > T_PASS,
              "CNN IC > GBM IC": c["ic"] > g["ic"],
              f"shuffled control IC t < {T_CONTROL}": sh["ic_t"] < T_CONTROL}
    print()
    for k, v in checks.items():
        print(f"  [{'x' if v else ' '}] {k}")
    print(f"VERDICT{' (synthetic)' if args.synthetic else ''}: {'PASS' if all(checks.values()) else 'FAIL'}")
    if args.synthetic:
        found = c["ic"] > 0 and c["ic_t"] > T_PASS and sh["ic_t"] < T_CONTROL
        print(f"SYNTHETIC CHECK (planted pattern found, shuffled control clean): {'OK' if found else 'NOT OK'}")


if __name__ == "__main__":
    main()
