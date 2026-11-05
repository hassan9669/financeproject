"""Replication: Si, Wu & Zhang (2025), "A data-driven framework for stock return prediction and market risk
identification using rolling machine learning models", Proc. SPIE 14170, 1417039. doi:10.1117/12.3110703

Stage 1: XGBoost, Random Forest, SVR and LSTM predict next-day log returns of 16 large caps from technical and
macro features, retrained on a rolling 504-day window. Stage 2: an XGBoost classifier maps the cross-section of
those predictions plus same-day macro moves to P(SPY is in a "high-risk" 20-day drawdown state).
The paper reports AUC 0.965 and that 70% of high-risk days were flagged 1-3 days in advance.

What this script adds, because the paper does not test it:
  * Stage 1 against the trivial forecasts (zero return, "always up"), with HAC t-tests on the daily cross-section.
  * Stage 2 against a no-ML persistence baseline (yesterday's drawdown) and ablations without the ML features.
  * A genuinely forward-looking target: will a high-risk state START in the next 1-3 days, given it is calm today?

Deviations from the paper (compute and data limits): models are refit every 21 trading days instead of daily;
the LSTM is pooled across the 16 stocks (per-stock standardisation); turnover change is replaced by log volume
change (historical shares outstanding are not freely available); hyperparameters are fixed in advance rather
than tuned on 2022-2023. Data are extended past the paper's June 2025 end to the latest finished session.

    python -m research.replications.ml_risk_early_warning          # ~20 minutes on 16 cores, cached afterwards
"""
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import f1_score, roc_auc_score, roc_curve
from sklearn.svm import SVR
from xgboost import XGBClassifier, XGBRegressor

from research.common import T_CRIT, hac_tstat, load_daily_yahoo

warnings.filterwarnings("ignore", category=RuntimeWarning)

STOCKS = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "ORCL", "AMD",
          "JPM", "GS", "XOM", "CVX", "JNJ", "PG", "KO", "CAT"]
MACRO = {"SPY": "SPY", "QQQ": "QQQ", "VIX": "^VIX", "TNX": "^TNX", "DXY": "DX-Y.NYB"}
DOWNLOAD_START = "2014-01-01"          # 126-day warm-up, then training windows from 2015 as in the paper
FIRST_PREDICTION = "2017-01-01"        # first day with a full 504-day training window
WINDOW, REFIT, SEQ = 504, 21, 20
MODELS = ("xgb", "rf", "svr", "lstm")
STAGE1_PERIODS = {"paper backtest 2024": ("2024-01-01", "2024-12-31"),
                  "paper holdout 2025H1": ("2025-01-01", "2025-06-30"),
                  "our validation 2022-2026": ("2022-01-01", "2026-12-31")}
CLF_TRAIN, CLF_VAL, CLF_TEST = ("2017-01-01", "2021-12-31"), ("2022-01-01", "2023-12-31"), ("2024-01-01", "2026-12-31")
LABEL_QUANTILE_YEARS = ("2015-01-01", "2023-12-31")       # the paper's window for the 80th-percentile threshold
N_BOOT, BLOCK = 2000, 20
CACHE = Path("research/.cache")
rng = np.random.default_rng(0)


# ---------------------------------------------------------------- data and features (paper section 3.3)

def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    gain = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + gain / loss)


def market_frame() -> pd.DataFrame:
    px = {k: load_daily_yahoo(t, start=DOWNLOAD_START)["Close"] for k, t in MACRO.items()}
    idx = px["SPY"].index                                      # U.S. trading days; macro series forward-filled
    al = {k: s.reindex(idx).ffill() for k, s in px.items()}
    return pd.DataFrame({"r_spy": np.log(al["SPY"]).diff(), "r_qqq": np.log(al["QQQ"]).diff(),
                         "d_vix": al["VIX"].diff(), "d_tnx": al["TNX"].diff(), "d_dxy": np.log(al["DXY"]).diff(),
                         "spy_close": al["SPY"]})


def stock_frame(ticker: str, mkt: pd.DataFrame) -> pd.DataFrame:
    df = load_daily_yahoo(ticker, start=DOWNLOAD_START, volume=True).reindex(mkt.index).ffill()
    c, h, l = df["Close"], df["High"], df["Low"]
    lr = np.log(c).diff()
    f = pd.DataFrame(index=df.index)
    for k in (1, 5, 20, 60):
        f[f"ret_{k}"] = np.log(c / c.shift(k))                 # short, medium and long price memory
    for k in (21, 63, 126):
        f[f"mom_{k}"] = c - c.shift(k)                          # momentum as the paper defines it (price change)
    for k in (21, 63):
        f[f"vol_{k}"] = lr.rolling(k).std()
    f["rsi14"] = rsi(c)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    f["atr14"] = tr.ewm(span=14, adjust=False).mean()
    ma, sd = c.rolling(20).mean(), c.rolling(20).std()
    f["bbw"] = 4 * sd / ma
    lo, hi = l.rolling(14).min(), h.rolling(14).max()
    f["stoch_k"] = 100 * (c - lo) / (hi - lo)
    f["stoch_d"] = f["stoch_k"].rolling(3).mean()
    f["vol_chg"] = np.log(df["Volume"].replace(0, np.nan)).diff()
    f["corr_spy_63"] = lr.rolling(63).corr(mkt["r_spy"])
    f = f.join(mkt[["r_spy", "r_qqq", "d_vix", "d_tnx", "d_dxy"]])
    f["y"] = lr.shift(-1)                                       # target: next day's log return
    return f


# ---------------------------------------------------------------- stage 1: rolling return prediction

def preprocess(Xtr: np.ndarray, Xte: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Clip to the training window's 1st/99th percentiles, then z-score with training statistics (paper 3.4)."""
    lo, hi = np.nanpercentile(Xtr, [1, 99], axis=0)
    Xtr, Xte = np.clip(Xtr, lo, hi), np.clip(Xte, lo, hi)
    mu, sd = Xtr.mean(0), Xtr.std(0, ddof=1)
    sd[sd == 0] = 1.0
    return (Xtr - mu) / sd, (Xte - mu) / sd


def refit_points(dates: pd.DatetimeIndex) -> list[int]:
    first = int(np.searchsorted(dates, pd.Timestamp(FIRST_PREDICTION)))
    return list(range(max(first, WINDOW), len(dates), REFIT))


def tabular_one_stock(ticker: str, f: pd.DataFrame) -> pd.DataFrame:
    """XGB, RF and SVR for one stock. Train rows [s-504, s): row s-1's target is day s's return, known at s's close."""
    feats = [c for c in f.columns if c != "y"]
    f = f.dropna(subset=feats)
    X, y, dates = f[feats].to_numpy(), f["y"].to_numpy(), f.index
    out = []
    for s in refit_points(dates):
        e = min(s + REFIT, len(f))
        tr = slice(s - WINDOW, s)
        ok = ~np.isnan(y[tr])
        Xtr, Xte = preprocess(X[tr][ok], X[s:e])
        ytr = y[tr][ok]
        ymu, ysd = ytr.mean(), ytr.std(ddof=1)
        z = (ytr - ymu) / ysd                                    # SVR's epsilon-tube needs a unit-scale target
        models = {
            "xgb": XGBRegressor(n_estimators=300, max_depth=3, learning_rate=0.03, subsample=0.8,
                                colsample_bytree=0.8, reg_lambda=1.0, n_jobs=1, random_state=0),
            "rf": RandomForestRegressor(n_estimators=300, min_samples_leaf=20, max_features="sqrt",
                                        n_jobs=1, random_state=0),
            "svr": SVR(kernel="rbf", C=1.0, epsilon=0.1, gamma="scale"),
        }
        for name, mdl in models.items():
            pred = mdl.fit(Xtr, z).predict(Xte) * ysd + ymu
            out.append(pd.DataFrame({"date": dates[s:e], "ticker": ticker, "model": name,
                                     "pred": pred, "y": y[s:e]}))
    return pd.concat(out, ignore_index=True)


def lstm_pooled(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One LSTM over all 16 stocks (sequences of 20 days of standardised features), refit every 21 days."""
    import torch
    from torch import nn

    torch.manual_seed(0)
    torch.set_num_threads(8)

    class Net(nn.Module):
        def __init__(self, n_in: int):
            super().__init__()
            self.lstm = nn.LSTM(n_in, 32, batch_first=True)
            self.drop = nn.Dropout(0.2)
            self.head = nn.Linear(32, 1)

        def forward(self, x):
            h, _ = self.lstm(x)
            return self.head(self.drop(h[:, -1])).squeeze(-1)

    feats = [c for c in next(iter(frames.values())).columns if c != "y"]
    clean = {t: f.dropna(subset=feats) for t, f in frames.items()}
    dates = clean[STOCKS[0]].index
    for t in STOCKS:                                            # all stocks share the trading calendar after ffill
        clean[t] = clean[t].reindex(dates)
    out = []
    for s in refit_points(dates):
        e = min(s + REFIT, len(dates))
        Xtr_all, ytr_all, Xte_all, meta = [], [], [], []
        for t in STOCKS:
            X, y = clean[t][feats].to_numpy(), clean[t]["y"].to_numpy()
            lo = s - WINDOW - SEQ + 1
            Ztr, Zte = preprocess(X[lo:s], X[s - SEQ + 1:e])
            ytr = y[lo:s]
            ymu, ysd = np.nanmean(ytr[SEQ - 1:]), np.nanstd(ytr[SEQ - 1:], ddof=1)
            for j in range(SEQ - 1, len(Ztr)):
                if not np.isnan(ytr[j]):
                    Xtr_all.append(Ztr[j - SEQ + 1:j + 1])
                    ytr_all.append((ytr[j] - ymu) / ysd)
            for j in range(SEQ - 1, len(Zte)):
                Xte_all.append(Zte[j - SEQ + 1:j + 1])
                meta.append((t, s + j - SEQ + 1, ymu, ysd))
        Xtr_t = torch.tensor(np.array(Xtr_all), dtype=torch.float32)
        ytr_t = torch.tensor(np.array(ytr_all), dtype=torch.float32)
        net = Net(len(feats))
        opt = torch.optim.Adam(net.parameters(), lr=1e-3, weight_decay=1e-4)
        net.train()
        for _ in range(15):
            perm = torch.randperm(len(Xtr_t))
            for b in range(0, len(perm), 256):
                idx = perm[b:b + 256]
                opt.zero_grad()
                loss = nn.functional.mse_loss(net(Xtr_t[idx]), ytr_t[idx])
                loss.backward()
                opt.step()
        net.eval()
        with torch.no_grad():
            z = net(torch.tensor(np.array(Xte_all), dtype=torch.float32)).numpy()
        for (t, i, ymu, ysd), zi in zip(meta, z, strict=True):
            out.append((dates[i], t, "lstm", zi * ysd + ymu, clean[t]["y"].iloc[i]))
    return pd.DataFrame(out, columns=["date", "ticker", "model", "pred", "y"])


def stage1(mkt: pd.DataFrame) -> pd.DataFrame:
    cache = CACHE / "ml_risk_stage1.parquet"
    if cache.exists():
        return pd.read_parquet(cache)
    frames = {t: stock_frame(t, mkt) for t in STOCKS}
    print(f"Stage 1: fitting {len(MODELS)} models x {len(STOCKS)} stocks, refit every {REFIT} days ...")
    tab = Parallel(n_jobs=-1)(delayed(tabular_one_stock)(t, frames[t]) for t in STOCKS)
    preds = pd.concat([*tab, lstm_pooled(frames)], ignore_index=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    preds.to_parquet(cache)
    return preds


def report_stage1(preds: pd.DataFrame) -> None:
    p = preds.dropna(subset=["y"]).copy()
    p = p[p["y"] != 0]
    print(f"\n{'=' * 22} STAGE 1: next-day return prediction, 16 stocks {'=' * 22}")
    print("Accuracy = share of days the predicted sign is right. 'Always up' predicts a positive return every day.")
    print("R2 vs zero = 1 - SSE/sum(y^2) (out-of-sample R2 against a zero forecast; > 0 means real skill).")
    for label, (a, b) in STAGE1_PERIODS.items():
        q = p[(p["date"] >= a) & (p["date"] <= b)]
        up = (q.drop_duplicates(["date", "ticker"])["y"] > 0).mean()
        print(f"\n  --- {label}: {q['date'].nunique()} days, always-up accuracy {up:.1%} ---")
        print(f"  {'model':6s} {'accuracy':>9s} {'vs up':>7s} {'t':>6s} {'MAE':>8s} {'RMSE':>8s} {'RMSE(0)':>8s} "
              f"{'R2 vs 0':>8s} {'R2 paper':>9s} {'DM t':>6s}  verdict")
        for name in MODELS:
            m = q[q["model"] == name]
            hit = (np.sign(m["pred"]) == np.sign(m["y"])).astype(float)
            excess = (hit - (m["y"] > 0)).groupby(m["date"]).mean()              # vs always-up, per day
            sq_diff = ((m["y"] - m["pred"]) ** 2 - m["y"] ** 2).groupby(m["date"]).mean()   # vs zero forecast
            t_acc, t_dm = hac_tstat(excess), hac_tstat(sq_diff)
            r2_zero = 1 - ((m["y"] - m["pred"]) ** 2).sum() / (m["y"] ** 2).sum()
            r2_paper = 1 - ((m["y"] - m["pred"]) ** 2).sum() / ((m["y"] - m["y"].mean()) ** 2).sum()
            skill = t_acc > T_CRIT or t_dm < -T_CRIT
            print(f"  {name:6s} {hit.mean():9.1%} {excess.mean():+7.1%} {t_acc:6.2f} {m['y'].sub(m['pred']).abs().mean():8.5f} "
                  f"{np.sqrt(((m['y'] - m['pred']) ** 2).mean()):8.5f} {np.sqrt((m['y'] ** 2).mean()):8.5f} "
                  f"{r2_zero:8.4f} {r2_paper:9.4f} {t_dm:6.2f}  {'SKILL' if skill else 'no skill'}")


# ---------------------------------------------------------------- stage 2: risk classification (paper 4.2-4.3)

def daily_frame(preds: pd.DataFrame, mkt: pd.DataFrame) -> pd.DataFrame:
    x = preds[preds["model"] == "xgb"].pivot(index="date", columns="ticker", values="pred")
    mode = np.sign(x.sum(axis=1))
    d = pd.DataFrame({"r_bar": x.mean(axis=1), "s": x.std(axis=1, ddof=1),
                      "c": np.sign(x).eq(mode, axis=0).mean(axis=1)}).join(mkt)
    spy = mkt["spy_close"]
    dd = 1 - spy / spy.rolling(20).max()                         # 20-day drawdown from the recent peak (eq. 41)
    a, b = LABEL_QUANTILE_YEARS
    q80 = dd[a:b].quantile(0.80)
    d["dd"], d["dd_prev"] = dd, dd.shift(1)
    d["R"] = (dd >= q80).astype(int)
    future = pd.concat([d["R"].shift(-h) for h in (1, 2, 3)], axis=1).max(axis=1, skipna=False)
    d["onset"] = np.where(d["R"] == 0, future, np.nan)           # calm today, high-risk within 3 days?
    print(f"\n  80th-percentile drawdown threshold ({a[:4]}-{b[:4]}): {q80:.4f} (paper: 0.0234)")
    return d.dropna(subset=["r_bar", "s", "r_spy", "dd_prev"])


def clf() -> XGBClassifier:
    return XGBClassifier(n_estimators=300, max_depth=3, learning_rate=0.05, subsample=0.8,
                         colsample_bytree=0.8, eval_metric="logloss", n_jobs=8, random_state=0)


def youden_threshold(y: np.ndarray, p: np.ndarray) -> float:
    fpr, tpr, thr = roc_curve(y, p)
    return float(thr[np.argmax(tpr - fpr)])


def lead_hit(R: np.ndarray, alert: np.ndarray, k: int) -> float:
    """Share of high-risk days that had an alert on at least one of the previous k days (paper eq. 52)."""
    hits = [alert[t - k:t].any() for t in np.where(R == 1)[0] if t >= k]
    return float(np.mean(hits))


def block_bootstrap_auc_diff(y: np.ndarray, p1: np.ndarray, p2: np.ndarray) -> tuple[float, float]:
    """AUC(p1) - AUC(p2) with a 95% moving-block bootstrap interval (blocks keep the label's persistence)."""
    n, diffs = len(y), []
    starts = np.arange(n - BLOCK + 1)
    for _ in range(N_BOOT):
        idx = np.concatenate([np.arange(s, s + BLOCK) for s in rng.choice(starts, n // BLOCK + 1)])[:n]
        if y[idx].min() == y[idx].max():
            continue
        diffs.append(roc_auc_score(y[idx], p1[idx]) - roc_auc_score(y[idx], p2[idx]))
    return tuple(np.percentile(diffs, [2.5, 97.5]))


def report_stage2(d: pd.DataFrame) -> None:
    print(f"\n{'=' * 22} STAGE 2: SPY high-risk state classifier {'=' * 22}")
    split = lambda a, b: d[(d.index >= a) & (d.index <= b)]
    tr, va, te = split(*CLF_TRAIN), split(*CLF_VAL), split(*CLF_TEST)
    print(f"  train {CLF_TRAIN[0][:4]}-{CLF_TRAIN[1][:4]} n={len(tr)}, threshold chosen on {CLF_VAL[0][:4]}-"
          f"{CLF_VAL[1][:4]} n={len(va)}, test {CLF_TEST[0][:4]}-{te.index.max():%Y-%m} n={len(te)}, "
          f"high-risk share in test {te['R'].mean():.0%}")

    feature_sets = {
        "PAPER: ML predictions + same-day macro": ["r_bar", "s", "c", "r_spy", "d_vix", "d_tnx", "d_dxy"],
        "same-day macro only (no ML)": ["r_spy", "d_vix", "d_tnx", "d_dxy"],
        "ML predictions only": ["r_bar", "s", "c"],
        "yesterday's drawdown only (no ML)": ["dd_prev"],
    }
    y_te = te["R"].to_numpy()
    scores = {}
    print(f"\n  {'features':40s} {'AUC':>6s} {'F1':>6s} {'prec':>6s} {'recall':>7s} {'spec':>6s} {'theta':>6s} "
          f"{'LH@1':>6s} {'LH@2':>6s} {'LH@3':>6s}")
    for name, cols in feature_sets.items():
        m = clf().fit(tr[cols], tr["R"])
        theta = youden_threshold(va["R"].to_numpy(), m.predict_proba(va[cols])[:, 1])
        p = m.predict_proba(te[cols])[:, 1]
        scores[name] = p
        yhat = (p > theta).astype(int)
        tp, fp = ((yhat == 1) & (y_te == 1)).sum(), ((yhat == 1) & (y_te == 0)).sum()
        fn, tn = ((yhat == 0) & (y_te == 1)).sum(), ((yhat == 0) & (y_te == 0)).sum()
        lh = [lead_hit(y_te, p > theta, k) for k in (1, 2, 3)]
        print(f"  {name:40s} {roc_auc_score(y_te, p):6.3f} {f1_score(y_te, yhat):6.3f} {tp / max(tp + fp, 1):6.3f} "
              f"{tp / max(tp + fn, 1):7.3f} {tn / max(tn + fp, 1):6.3f} {theta:6.3f} "
              f"{lh[0]:6.3f} {lh[1]:6.3f} {lh[2]:6.3f}")
    lh_naive = [lead_hit(y_te, te["R"].to_numpy() == 1, k) for k in (1, 2, 3)]
    print(f"  {'no model: alert = today is high-risk':40s} {'':>6s} {'':>6s} {'':>6s} {'':>7s} {'':>6s} {'':>6s} "
          f"{lh_naive[0]:6.3f} {lh_naive[1]:6.3f} {lh_naive[2]:6.3f}")
    lo, hi = block_bootstrap_auc_diff(y_te, scores["PAPER: ML predictions + same-day macro"],
                                      scores["same-day macro only (no ML)"])
    print(f"\n  Do the ML predictions add anything? AUC(paper) - AUC(macro only), 95% block-bootstrap CI: "
          f"[{lo:+.3f}, {hi:+.3f}] -> {'YES' if lo > 0 else 'NO'}")

    print("\n  Genuine early warning: among CALM days, will a high-risk state start within the next 3 days?")
    calm = lambda x: x.dropna(subset=["onset"])
    tr_c, te_c = calm(tr), calm(te)
    y_on = te_c["onset"].to_numpy().astype(int)
    base_on = None
    for name, cols in [("PAPER features", feature_sets["PAPER: ML predictions + same-day macro"]),
                       ("PAPER features + today's drawdown", [*feature_sets["PAPER: ML predictions + same-day macro"], "dd"]),
                       ("today's drawdown only (no ML)", ["dd"])]:
        p = clf().fit(tr_c[cols], tr_c["onset"].astype(int)).predict_proba(te_c[cols])[:, 1]
        base_on = p if name.startswith("today's") else base_on
        scores[name] = p
        print(f"    {name:36s} AUC {roc_auc_score(y_on, p):.3f}  (test n={len(y_on)}, onsets {y_on.sum()})")
    lo, hi = block_bootstrap_auc_diff(y_on, scores["PAPER features"], base_on)
    print(f"    AUC(paper features) - AUC(today's drawdown only), 95% block-bootstrap CI: [{lo:+.3f}, {hi:+.3f}] -> "
          f"{'ML ADDS EARLY WARNING' if lo > 0 else 'no evidence the ML adds early warning'}")


def main() -> None:
    mkt = market_frame()
    preds = stage1(mkt)
    report_stage1(preds)
    report_stage2(daily_frame(preds, mkt))


if __name__ == "__main__":
    main()
