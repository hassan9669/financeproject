# Pre-registration: models for the public edition

Written 2026-12-26, before any of these results existed. The public site cannot show Alpaca, Finnhub, Yahoo or FINRA
data. These models use only sources that are free to republish: SEC filings, SEC fails-to-deliver files (previous-day
closes, posted two to six weeks late) and US Treasury yields. Alpaca prices are used here only to score forecasts.

## Shared rules

- Discovery 2017-01 to 2021-12, for every choice of model, feature and constant, walk-forward by year.
- Validation verdicts use 2022-01 to 2025-06. The research program's holdout (2025-07 on) is spent, so results after
  that date are printed as a description and never decide a verdict.
- One frozen choice per test is scored on validation, once. Scripts print validation only with `--validate`.
- A fail is kept and reported. Bar: t > 3.0, Newey-West.
- Everything is timed by when it was public. A fails file for the first half of month M counts as public on the 2nd of
  M+1, one for the second half on the 17th of M+1 (the SEC says month end and about the 15th; two days are added).

## P1. How far will the price go: 1, 5 and 21 sessions, from SEC closes only (`research/public/sec_vol.py`)

- Stocks: 1,500 drawn at random (seed 1) from daily_prices, plus the top 500 by dollar volume shown separately.
  Currently listed names only, so there is survivorship bias; it touches every model alike.
- Forecast for sessions t+1 to t+h, made at the close of t, from closes public by then.
- Baseline: the stock's own mean squared return over its last 250 public returns, with multipliers calibrated the same way.
- Candidates, all Gamma regressions with a log link: (a) mean squared returns over the last 22, 66 and 250 public
  returns plus their market-wide averages; (b) a plus the recent volatility of the 10-year Treasury yield, which is
  only a day old; (c) b plus a per-stock level correction from its own public forecast errors.
- Bands: 68% and 95% multipliers from the training years' own |return| / forecast quantiles.
- Choice: lowest discovery QLIKE against squared returns. PASS, per horizon: beats the baseline on daily mean QLIKE at
  t > 3 (lags = horizon + 4), and pooled validation coverage inside 66-70% and 94-96%.
- Shown for scale, not a test: the same pipeline on yesterday's Alpaca prices, which is what staleness costs.

## P2. Next quarter's revenue and net income, from XBRL (`research/public/earnings_forecast.py`)

- Companies: every filer in the earnings event table with XBRL facts (about 800, delisted included).
- Forecast made at the target quarter's last day, from figures filed by then, first-filed values only.
- Baselines: same quarter last year; the same plus the last quarter's year-on-year change; the best of the two on
  discovery is the one to beat.
- Candidates: ridge and boosting on the last four year-on-year changes, margin levels and changes, the change already
  reported by the same industry, and size.
- Loss: revenue |log error| clipped at 1; net income |error| / average quarterly revenue, clipped at 0.5. Net income
  rather than EPS, because splits break year-ago EPS.
- PASS, per target: lower loss than the best baseline, weekly means by filing week, t > 3 (4 lags).

## P3. When is the next report (`research/public/earnings_dates.py`)

- Baseline: the site's rule, the same report a year earlier plus 364 days.
- Candidates: median lag from quarter end over the last 2 or 3 years for the same fiscal quarter, with and without
  moving to the company's usual weekday.
- Forecast made the day after the previous report. Loss: |days off| clipped at 30. PASS: lower loss at t > 3, by week.

## P4. Does anything clean predict the direction over the next month (`research/public/direction.py`)

- Stocks: the yearly top 500 by dollar volume, delisted included. Rebalanced on the last session of each month,
  return over the next 21 sessions minus the cross-section's mean.
- Features, by filing date: earnings yield, sales to price, book to price, gross profit to assets, asset growth,
  accruals, share issuance, revenue growth and its change, seasonal earnings surprise, insider net buying over 180
  days, momentum (12 months less the last), last month's return, 60-day volatility.
- Models: equal-weight composite with the signs published in the literature (nothing fitted), ridge, boosting.
- Score: monthly rank IC and top-minus-bottom quintile, 10 bps a side on what changes hands. The control is the same
  spread built inside volatility terciles. Expected result: nothing. Earlier price-only work was null.
- PASS: validation net spread t > 3 and the volatility-matched spread t > 3 in the same direction. If no model reaches
  t > 2 net on discovery, the line is closed and validation is not opened.

## P5. Earnings-day range from SEC closes (`research/public/earnings_band.py`)

- The site's band (RMS of the last 8 earnings moves, at least 4, times 1.12 and 2.42) with the moves measured on SEC
  closes. No fitting. PASS: validation coverage inside 65-71% and 93-97%.

## P6. 8-K tone, retrained on SEC closes (`research/public/tone.py`)

Added 2026-12-26, after P1, P2, P3 and P5 and before any P6 result. The site's tone model learned from Alpaca
reactions. The same model (TF-IDF into ridge, alpha 3, no company filter, all frozen earlier) is refitted on reactions
measured with SEC closes, stock minus SPY, using only filings where all four closes exist.

- Trained on filings whose reaction falls in 2017-2021. No tuning.
- Scored on non-earnings 8-Ks of 2022-01 to 2025-06 against the reaction in stored prices (scoring only): monthly
  Spearman correlation. PASS: above zero at t > 3. The original model passed this at t 3.40 on nearly the same
  filings, so this is a check that the clean labels still work, not fresh evidence that tone exists.

## Not run

- FINRA short interest: its terms bar use in models that predict trades, as well as public display.
- Options skew (`PREREG_earnings.md`): already registered, its download is about half finished. Unchanged.
- More models on intraday bars: closed.

## Results (2026-12-26)

Every trial is in `research/public_trials.csv`. "Described" is 2025-07 onward and decides nothing.

| Test | Verdict | Numbers |
|---|---|---|
| P1 price range | **Fail** at 1, 5 and 21 sessions | Validation t against the stock's own usual move: -2.07, -1.72, -0.63. On prices weeks old, nothing beat the simple average |
| P1 baseline | Calibrated, so it is what the site shows | 68% / 95% ranges held 67.0 / 95.6, 66.9 / 95.5 and 66.5 / 95.6% in validation; 68.8 / 95.5, 69.3 / 95.7 and 67.8 / 95.3% described |
| P2 net income | **Pass**, t +7.37 | Median miss 4.0% of a quarter's revenue, 5.4% for the best simple rule |
| P2 revenue | Pass on validation, t +4.27, not used | Described: loses to the simple rule, t -3.77. The site uses the simple rule |
| P3 report date | Closed on discovery | The year-ago rule stays: same day 43%, within 1 day 57%, within 7 days 89% |
| P4 direction | Closed on discovery | Net spread t: composite -0.19, ridge -0.10, boosting -0.17 over 55,118 stock-months. Validation not opened |
| P5 earnings-day range | **Fail** | Held 64.4 / 91.6%. Only 23% of reports have an SEC close on both sides |
| P6 8-K tone | **Fail**, t +2.90 against a bar of 3.0 | Trained on 4,968 of 33,932 filings, the ones with SEC closes. Earnings releases: t -0.98 |

### Two data faults found afterwards, results not rerun

- **P2 and P4 covered fewer companies than intended.** `pick` kept the revenue tag with the longest history, so a
  company that changed tags in 2018 (Apple, for one) lost its later quarters. The site's own code now uses the tag still
  in use, so it also forecasts companies the test did not cover. For those the hit rate is untested.
- **P1, P5 and P6 used closes in which some falls of about a third were read as 3-for-2 splits** (13 of the 500 index
  stocks since mid-2024). That hides a few large moves, so the true hit rates are probably slightly lower than the figures above.
  The site's prices are now checked against reported share counts.

A corrected rerun would reuse a validation period that has already been opened, so it is a repair and not new evidence.
