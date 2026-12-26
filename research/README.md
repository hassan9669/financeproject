# Research log: short-term predictability in SPY and QQQ

Every script here tests one idea and prints a **pre-registered verdict**: the pass rule is written into the
code before the validation data is looked at. Most ideas fail. That is the expected outcome for liquid index
ETFs, and these results are kept rather than deleted, because a research process that only reports wins is
the problem these tests are designed to catch.

## Protocol

- **Data.** Consolidated (SIP) 1-minute bars for SPY and QQQ, January 2017 to October 2026, from Alpaca.
  They are cleaned to full 390-minute NYSE sessions; early closes and incomplete days are dropped
  ([data_tools/](../data_tools)). The two daily-bar studies use Yahoo data from 1993.
- **Split.** Discovery runs 2017-2021 and validation 2022-2026. Thresholds, parameters and the "best cell"
  are chosen on discovery data only. Walk-forward models are refit using only data that existed at the time.
- **Controls.** A setup's return is compared with the same trade on volatility-matched control days: same
  year, same entry minute, nearest trailing volatility (`common.nearest_by_vol`). Calm and wild days move
  by different amounts, so a raw average is not evidence.
- **Significance.** The main bar is |t| > 3.0. Older scripts used Bonferroni-style bars of 2.24-2.5, chosen
  in advance. Newey-West (HAC) errors are used for overlapping or autocorrelated series. Searches over many
  combinations are checked against a permutation null of the *best* t-statistic.
- **Costs.** Results are reported gross and net at 0.2, 1 and 3 bps round trip, where relevant.

Run any script from the project root as a module, for example `python -m research.intraday.ml_discovery`.
The research extras must be installed (`pip install -e ".[research]"`) and `clean_data/` must exist.

## Results

### Volatility (what works)

| Script | Test | Verdict |
|---|---|---|
| `volatility/forecast_comparison.py` | HAR on Garman-Klass and GARCH(1,1)-t vs a 20-day historical baseline, QLIKE loss against 5-minute realized variance | **HAR and GARCH beat the baseline in 2022-2026 validation**, DM t of -4.1/-4.0 (SPY) and -3.0/-3.6 (QQQ). EWMA does not (t about -1.8) |
| `volatility/validate_on_stocks.py` | The website's HAR model on 20 large caps | Beats the baseline on 19/20. Calibrated bands hit 69.1% / 95.7% coverage out of sample. **Earnings days are the hole:** 51% coverage, fixed by a past-earnings band at 97% |
| `volatility/managed_exposure.py` | Moreira-Muir volatility management: weight = target / HAR forecast vol, capped at 2x, 1 bp per unit of turnover | **FAIL for alpha.** Discovery alpha was +6.8%/yr (SPY) and +8.4%/yr (QQQ), t < 1.8. Validation alpha is -0.3%/yr (t = -0.1) for both. Risk reduction is real: volatility falls by about a quarter and max drawdown shrinks (SPY -25% to -20%) |
| `volatility/universe_model.py` | The site's per-stock HAR vs a pooled HAR vs gradient boosting, each with and without per-stock self-correction (variance level + adaptive conformal bands), on ~7,100 NYSE/Nasdaq stocks, QLIKE / coverage / interval score, paired HAC t | **PASS: site HAR + self-correction, now live.** Validation 2022-2026, 5.9M stock-days: QLIKE 0.781 vs 0.819 as served, paired t = -3.9 (discovery agrees, 0.602 vs 0.641). Well-calibrated stock-years 47% to 92%, 68% band width 4.49% to 2.88%, coverage 68.1% / 95.0%. Sub-$5: width 11.5% to 4.7%, calibrated stock-years 27% to 86%. **Boosting FAIL:** xgb vs as served t = -0.2, xgb +sc worse than xgb (t = +0.9); its edge on sub-$5 and illiquid names is untested post-hoc. Served configs scored as shipped: 300+ prices, served HAR QLIKE 0.784 / 89.9% calibrated, matching the tested site +sc+aci. **Under 300 prices PASS:** served young (22-day avg +sc+aci) beats naive 22-day, t = -4.9; xgb +sc does not beat it (t = -1.2), so no boosting build. Its bands run wide (68% band holds 73.3%, 48% of stock-years calibrated vs 62% for xgb). **5-day level correction FAIL:** HAR x k vs HAR t = +2.0 (worse), young x k vs young t = -1.8; neither passes. 5-day bands are loose either way (68% holds 72%, 43% of stock-years calibrated) |
| `volatility/five_day_bands.py` | 5-day bands on ~7,000 stocks: fixed 0.87 / 1.91 as served vs refitted fixed multipliers, vs borrowing each stock's 1-day ACI multiplier, vs per-stock ACI on 5-day outcomes (each update lands 5 sessions late), 68% interval score, paired HAC t (10 lags) | **PASS: own 5-day ACI, now live.** Discovery: start 0.83 / 2.06, step 0.02. Validation 2022-2026, 6.3M stock-days: interval score 24.19 vs 24.95, t = -23.3 (300+ prices t = -20.0, under 300 t = -16.0); 68% band holds 68.2% (was 72.2%), 95% holds 95.2%; calibrated stock-years 41% to 78%; 68% width 7.96% to 6.85%. Beats borrowing the 1-day multiplier (t = -15.7) and refitted fixed bands (t = -23.0) |
| `volatility/band_breaks.py` | After a close outside the app's 95% band, continuation or reversal over 1/2/5 days, vs volatility-matched controls | **FAIL.** The discovery cells are weak (\|t\| < 1.4) and flip sign in validation. With only 30-65 breaks per period, power is low |

The validation-period gain is about half the discovery-period gain (QLIKE improvement of 0.09 vs 0.20 on SPY).
That is real but shrinking, typical of a published effect.

### Intraday direction (what doesn't)

| Script | Test | Verdict |
|---|---|---|
| `intraday/ml_discovery.py` | Gradient boosting on 28 intraday features, 15/30/60-minute horizons, walk-forward from 2020 | **FAIL, 0/6.** Best was QQQ 15-minute, corr 0.021, p = 0.02 against a 0.008 bar. Shuffled-label runs land in the same range, and a planted 0.5 bp signal is not detectable either |
| `intraday/reversals.py` | Fade strong 30-minute moves, strong days and big gaps, searched over 24 cells | **FAIL.** No discovery cell reaches \|t\| 3.2 |
| `intraday/walkforward_selection.py` | Each year, pick the best of 90 fade/follow configurations by past performance | **FAIL.** 3/7 years positive, pooled t of 0.85 / 0.17 |
| `intraday/lower_high_search.py` | Lower high after a fair-value gap, 86-90 condition combinations | **FAIL.** The best discovery t (4.10) collapses to -0.54 in validation, and the permutation null shows how often luck alone produces that top cell |
| `intraday/lower_high_profile.py` | The same pattern with a time cap on the rejection, full trade path vs controls | **FAIL** for every cap, target and holding time |
| `intraday/sweep_fvg.py` | Liquidity sweep, structure break and fair-value-gap retrace (the "ICT" entry) | **FAIL.** Validation excess of 0.8 / -7.9 bps |
| `intraday/open_flush_reversal.py` | Fade a 9:30-10:00 flush at a key level after a higher-low/breakout confirmation, 2R/3R targets (Riley Coleman style) | **FAIL.** Negative excess in every period, target and symbol, best t = -0.31. The 0.1% whole-dollar level passes almost every flush at today's prices |
| `intraday/indicator_stack.py` | EMA/RSI/MACD/volume breakout and an ATR "scalper" | **FAIL**, all four |

### Public edition: free-to-republish data only (December 2026)

Models built from SEC filings, SEC fails-to-deliver closes and Treasury yields. Rules, results and two data faults found
afterwards: [PREREG_public.md](PREREG_public.md).

- **Works:** next quarter's net income from XBRL (validation t +7.4, median miss 4.0% of revenue against 5.4%).
- **Does not:** any price-range model against the stock's own average on closes weeks old, monthly direction from
  fundamentals, insider buying and momentum, an earnings-day range from SEC closes, 8-K tone retrained on SEC closes
  (t 2.9, just under the bar).

### Paper replications

| Script | Paper / idea | Verdict after the paper's sample |
|---|---|---|
| `replications/baltussen_late_day_momentum.py` | Baltussen et al. (2021): the first 6.5 hours predict the last 30 minutes | **FAIL.** The slope goes to zero after May 2020 (t = 0.15, QQQ) |
| `replications/noise_area_and_overnight.py` | Zarattini, Aziz & Barbon (2024) noise-area momentum | **FAIL.** QQQ Sharpe falls from 1.65 in sample to 1.17 out of sample (t = 1.83), and to 0.37 after 3 bps costs |
| | Iwanaga & Sakemoto (2025): the overnight return reverses in the first half hour | **QQQ passes** (t = -2.70), SPY fails. Untradeable: the fade nets below zero at 3 bps |
| `replications/orb_vwap_fomc_rebalancing.py` | 5-minute opening-range breakout, VWAP trend | **FAIL.** Both lose money net of costs out of sample |
| | Pre-FOMC drift | **Passes the 2.24 bar** (SPY 21 bps, t = 2.81). It concentrates in high-VIX meetings and 2020-2022, and is below the strict 3.0 bar |
| | Month-end pension rebalancing (SPY vs IEF) | **FAIL** (t = -1.04) |
| `replications/event_hypotheses.py` | Earnings-night reversal, 0DTE era, OPEX ranges, quarter-end flows | **FAIL**, all primary tests |
| `replications/ml_risk_early_warning.py` | Si, Wu & Zhang (2025), ML return prediction and risk early warning | See below |

### Daily patterns (1993-2026, Yahoo)

These two predate the 2017-2026 minute-bar protocol and use their own pre-2013 / post-2013 split.

| Script | Test | Verdict |
|---|---|---|
| `daily/classic_reversals.py` | Double tops/bottoms, head and shoulders, RSI extremes; ATR-scaled pivots, volatility-matched controls | QQQ RSI(14) mean reversion **passes its validation bar** (t = 2.94 against 2.5). Everything else fails |
| `daily/buy_weak_rsi.py` | Confirmation of that QQQ cell on 6 ETFs never used to find it | **FAIL.** Positive on 3 of 6, monthly-cluster t = 1.99. The QQQ result does not generalise |

Note: Yahoo's adjusted prices differ by up to a cent between identical downloads. Results for the
pattern-detection studies move in the second decimal from run to run, which is itself a warning about how
fragile hand-defined chart patterns are.

### Stocks, crypto and earnings (re-run after the November 2026 methodology review)

An outside review found lookahead in sample selection, full-sample verdicts and loose execution rules. Every
affected script was fixed and re-run. No verdict changed, and none could have: each fix makes a test stricter, and
every affected test had already failed.

| Script | Test | Verdict |
|---|---|---|
| `test_strategy_rotation.py` | 20 decile long-short stock signals (top 150 by dollar volume); each Friday hold the 5 with the best trailing net Sharpe, correlation-filtered, vs a fixed discovery-best strategy, an equal-weight ensemble and 1,000 random-selection histories. Holdings built first, then 5 bps per side on their change and 0.25%/yr borrow; trade at the next open | **FAIL.** Validation top5 -18.4%/yr, Sharpe -0.87 (block-bootstrap 95%: -1.81 to -0.09). Trailing-Sharpe selection does worse than just holding the fixed strategy in both periods (paired t -2.35 / -1.65). A t > 3 pass would need a true Sharpe of about 1.75 |
| `test_cnn_discovery.py` | 1D CNN on raw 5-minute bars vs XGBoost on 13 hand features, rank stocks over the next hour, 3 decisions a day, walk-forward from 2020; eligibility only from information known at the decision, early stopping on whole dates | **FAIL.** Validation IC 0.0028 (t 0.80), GBM 0.0042 (t 1.46), paired t -0.28. Gross edge under 1 bp per trade against 6 bps of costs, so net -15.5 bps/day. One of 3 shuffled controls reached IC t 3.25: a randomly trained net can carry chance exposure to whatever weak signal the inputs hold, so this is not leakage, but it means the control is no clean null |
| `test_cnn_discovery.py --suite` | Sensitivity on synthetic data (market factor, volatility clustering): no signal, AR(1) reversal at -0.05 / -0.15 / -0.3, and one that fades, 3 seeds each | Null never detected, controls clean. **The CNN is less sensitive than the GBM:** at -0.15 the GBM finds the pattern (t 6-8) and the CNN does not (t 1.0-2.3, paired t -3.3 to -5.4). Both find -0.3. So a CNN null on real data is weak evidence on its own; the GBM null carries the result |
| `cnn_diagnostics.py` | Re-run of the CNN on the full top 150 (cloud), every prediction dumped and compared with ridge on the hand features, 1/6/12-bar reversal and random scores; by decision moment, year, decile, cost grid; HAC and drop-one-year checks | **FAIL, line closed.** Validation IC +0.003 (t 1.04). Best gross edge about 1.6 bps per trade, break-even cost at most 0.4 bps per side. Ridge and reversal equally null, controls reach t of about 2. A stock's own 5-minute bars carry no usable information about its next hour |
| `crypto/short_term_tests.py` | BTC/ETH intraday momentum, funding carry, cross-coin weekly reversal (coins delisted mid-week now held to their last close) | Momentum and reversal **FAIL**. Funding carry passes its rule but earns 6.5% (BTC) / 5.9% (ETH) a year in validation before entry costs and extra collateral, close to T-bill rates; the timed version (1.6-2.0%) loses to cash |
| `crypto/trend.py` | 20/60-day trend, BTC/ETH and top 30 perps (long/flat holds spot, long/short holds the perp and pays its funding) | **FAIL**, all six. Best validation t = 1.43 |
| `earnings/surprise.py` | Post-earnings drift on seasonal SUE or the announcement return; quintile breakpoints from the previous 13 weeks only | **FAIL.** Frozen x_ret, validation -12.8 bps net per 5 days, t -0.20. The SUE uses 10-Q EPS filed after the 8-K, not checked against the press release |
| `earnings/families.py` | Top 500 earnings events (18,957, delisted names included), non-price features added one family at a time on top of the price model: fundamentals (XBRL), FINRA short interest, Form 4 insider trades. Targets: move size (QLIKE), run-up and reaction direction (IC, net quintile spread) | **FAIL.** On discovery, fundamentals and insiders add nothing, and both direction targets are null for every family. Short interest helped move size (t 3.32; an earlier t 4.05 came from missing-value flags acting as a year proxy). Frozen and scored once on validation: t -0.64 vs price-only. Details and the freeze in `PREREG_earnings.md` |

## Paper replication: ML return prediction and risk early warning

Si, Wu & Zhang (2025), *Proc. SPIE* 14170, 1417039. The paper claims (1) XGBoost, RF, SVR and LSTM predict
next-day returns of 16 large caps, and (2) a second-stage XGBoost classifier built on those predictions
detects SPY "high-risk" drawdown states with **AUC 0.965** and flags 70% of them 1-3 days early.
`replications/ml_risk_early_warning.py` rebuilds both stages with the paper's features, its 504-day rolling
window, splits, 20-day drawdown label and Youden threshold. It then adds the baselines the paper leaves out.
Deviations: refit every 21 days rather than daily, a pooled LSTM, volume change in place of turnover, and
fixed hyperparameters. Data run to November 2026.

**Stage 1: return prediction has no skill.** All four models lose to a zero forecast in every period, so
out-of-sample R² is negative (-0.02 to -0.24) and the DM test against zero is significantly *positive*.
Their directional accuracy (50-52%) is significantly worse than simply predicting "up" every day (53-55%).
In the 2022-2026 validation, the four models' t-statistics against "always up" range from -2.8 to -3.7. The
paper's 0.45-0.55 accuracies, reported with no benchmark and no test, are what noise looks like.

**Stage 2: the AUC comes from the label, not the ML.** Test period January 2024 to November 2026,
n = 714, 12% high-risk days.

| Classifier | AUC | F1 | LH@3 |
|---|---|---|---|
| Paper's features (ML predictions + same-day macro) | 0.789 | 0.42 | 0.81 |
| Same-day macro only, no ML | 0.777 | 0.41 | 0.90 |
| ML predictions only | 0.656 | 0.27 | 0.82 |
| **Yesterday's drawdown alone, no ML** | **0.966** | **0.76** | 0.88 |
| No model: alert whenever today is already high-risk | | | 0.85 |

- **The paper's AUC is persistence.** A 20-day drawdown barely changes from one day to the next, so
  yesterday's drawdown alone scores AUC 0.966, the paper's headline number exactly. The paper's own
  feature set, which leaves that variable out, scores 0.79.
- **The ML predictions add nothing.** Removing them changes AUC by -0.03 to +0.04 (95% block-bootstrap
  interval), which includes zero.
- **The "early warning" is the label's persistence.** Lead-Hit asks whether there was an alert in the
  previous 1-3 days given today is high-risk. Since high-risk days come in runs, simply alerting whenever
  today is already high-risk scores LH@3 = 0.85, about the same as the paper's model.
- **A real early-warning test fails.** Restrict to calm days and ask whether a high-risk state starts
  within 3 days. The paper's features reach AUC 0.58, against 0.88 for today's drawdown alone. The ML is
  significantly *worse* than the trivial baseline (difference -0.42 to -0.23, 95% block-bootstrap interval).

**Verdict: does not replicate.** Stage 1 is noise, and stage 2's performance comes from a persistent label
plus same-day information, not from the machine learning.
