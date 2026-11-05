"""Volatility-managed exposure (Moreira & Muir, 2017) using our walk-forward HAR forecast.

Hold SPY/QQQ with weight w_t = min(target / forecast_vol_t, MAX_LEV), set at the previous close, so exposure
shrinks when the forecast says turbulence is coming. Pre-registered test, as in the paper: regress the managed
returns on buy-and-hold returns. A positive alpha means better risk-adjusted performance than any static mix of
the ETF and cash. Pass: alpha > 0 with HAC t > T_CRIT in 2022-2026 validation, net of costs.

The target volatility is the median forecast in discovery (2019-2021), fixed before validation is seen.
"""

import numpy as np
import pandas as pd
import statsmodels.api as sm

from research.common import SYMBOLS, T_CRIT, VALIDATION
from research.volatility.forecast_comparison import daily, forecasts

DISCOVERY = (2019, 2021)          # walk-forward forecasts start in 2019 (2017-2018 is the first training window)
MAX_LEV = 2.0
COST_BPS = 1.0                    # per unit of turnover (|change in weight|)
ANN = 252


def stats(r: pd.Series) -> dict:
    eq = np.exp(r.cumsum())
    return {"ann_ret": r.mean() * ANN, "ann_vol": r.std() * np.sqrt(ANN),
            "sharpe": r.mean() / r.std() * np.sqrt(ANN), "max_dd": (eq / eq.cummax() - 1).min()}


def alpha_test(managed: pd.Series, bh: pd.Series) -> tuple[float, float, float]:
    m = sm.OLS(managed, sm.add_constant(bh)).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
    return m.params["const"] * ANN, m.tvalues["const"], m.params.iloc[1]


def run(sym: str) -> None:
    d = daily(sym)
    f = forecasts(d)
    vol = np.sqrt(f["har_gk"])                                   # forecast for day t, made at the close of t-1
    yr = d.index.year
    disc = (yr >= DISCOVERY[0]) & (yr <= DISCOVERY[1])
    target = vol[disc].median()
    w = np.minimum(target / vol, MAX_LEV)
    simple = np.exp(d["ret"]) - 1
    cost = w.diff().abs().fillna(0) * COST_BPS / 1e4
    managed = np.log1p(w * simple - cost)
    print(f"\n{'=' * 20} {sym}: target daily vol {target:.4f} (from {DISCOVERY[0]}-{DISCOVERY[1]}), "
          f"max leverage {MAX_LEV:g}x, cost {COST_BPS:g} bp/turnover {'=' * 20}")
    for label, years in [("discovery", DISCOVERY), ("validation", VALIDATION)]:
        m = (yr >= years[0]) & (yr <= years[1]) & w.notna()
        bh, mg = d.loc[m, "ret"], managed[m]
        a, t, beta = alpha_test(mg, bh)
        sb, sm_ = stats(bh), stats(mg)
        print(f"  --- {label} {years[0]}-{years[1]}: {m.sum()} days, average weight {w[m].mean():.2f}, "
              f"turnover {w[m].diff().abs().mean():.3f}/day ---")
        for name, s in [("buy & hold", sb), ("vol-managed", sm_)]:
            print(f"  {name:12s} return {s['ann_ret']:6.1%}  vol {s['ann_vol']:6.1%}  Sharpe {s['sharpe']:5.2f}  "
                  f"max drawdown {s['max_dd']:6.1%}")
        verdict = ""
        if label == "validation":
            verdict = f" -> {'PASS' if a > 0 and t > T_CRIT else 'FAIL'} (pre-registered: alpha > 0, t > {T_CRIT:g})"
        print(f"  alpha vs buy & hold {a:+.2%}/yr (HAC t={t:.2f}), beta {beta:.2f}{verdict}")


def main() -> None:
    for sym in SYMBOLS:
        run(sym)


if __name__ == "__main__":
    main()
