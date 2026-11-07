import numpy as np
import pandas as pd

from backend import news, risk


def row(**kw):
    base = {k: None for k in [*risk.FLOWS, *risk.STOCKS]}
    return base | kw


def test_debt_takes_the_larger_tag_construction():
    # KO style: LongTermDebt is a sliver, the noncurrent + current split holds the real total
    r = row(debt_total=1.5e9, debt_noncurrent=36.6e9, debt_current=4.9e9, commercial_paper=1e9)
    assert risk.debt_of(r) == 36.6e9 + 4.9e9 + 1e9
    assert risk.debt_of(row()) is None


def test_ratios_and_scores():
    prev = row(revenue=100.0, gross_profit=40.0, net_income=8.0, ocf=9.0, assets=200.0, current_assets=80.0,
               current_liabilities=60.0, shares_diluted=10.0, equity=100.0, debt_total=50.0)  # fmt: skip
    cur = row(revenue=120.0, gross_profit=50.0, operating_income=20.0, net_income=12.0, ocf=15.0, capex=3.0,
              dna=5.0, interest=2.0, assets=210.0, current_assets=90.0, current_liabilities=60.0, cash=30.0,
              equity=110.0, debt_total=40.0, retained_earnings=50.0, liabilities=100.0, shares_diluted=9.8)  # fmt: skip
    r = risk.ratios(cur, prev)
    assert round(r["revenue_growth"], 4) == 0.2
    assert r["fcf"] == 12.0 and r["net_debt"] == 10.0 and r["ebitda"] == 25.0
    assert r["interest_coverage"] == 10.0 and round(r["net_debt_to_ebitda"], 2) == 0.4
    assert round(r["roe"], 4) == round(12 / 105, 4)
    cur |= r
    f = risk.piotroski(cur, prev)
    assert f["out_of"] == 9 and f["score"] == 9
    z = risk.altman_z(cur, market_cap=300.0)
    assert z["zone"] == "safe" and z["score"] > 2.99


def test_price_risk_drawdown_and_var():
    idx = pd.bdate_range("2024-01-01", periods=300)
    closes = pd.Series(np.r_[np.linspace(100, 150, 150), np.linspace(150, 90, 150)], index=idx)
    p = risk.price_risk(closes)
    assert round(p["drawdown_5y"]["max"], 2) == -0.4
    assert p["var95_1d"] > 0 and p["from_52w_high"] < 0


def test_news_merge_drops_syndicated_copies():
    a = [{"headline": "Apple beats on iPhone sales!", "time": "2026-11-06T10:00:00Z", "source": "benzinga"}]
    b = [{"headline": "Apple Beats on iPhone Sales", "time": "2026-11-06T10:05:00Z", "source": "Yahoo"},
         {"headline": "Fed holds rates", "time": "2026-11-06T09:00:00Z", "source": "Reuters"}]  # fmt: skip
    out = news.merge(a, b)
    assert [i["source"] for i in out] == ["Yahoo", "Reuters"]
