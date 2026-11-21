# Pre-registration: earnings model

Written 2026-11-21, before any earnings event data was built or looked at.

## Universe and events

- Stocks: the yearly top 150 by 252-day dollar volume (close >= $5), built from `stock_daily.parquet`
  (`universe.csv`, 296 distinct names from 2017 to 2026, 19 of them since delisted). An event counts if the stock is in
  that year's universe. If power is too low, the universe may grow to the top 500 by the same rule. That decision is
  made on event counts alone, before any results.
- Events: earnings 8-Ks (item 2.02) from SEC EDGAR, with acceptance timestamps (`research/earnings/events.py`;
  timestamps are UTC and converted to Eastern).
  Timing classes: before the open (released before 9:30 ET, so the reaction runs from the previous close to the same
  day's close) and after the close (released after 16:00, so the reaction runs from the same day's close to the next
  day's close). Releases during market hours are a separate class and are reported but not modelled.
- Reaction: log return over the reaction window, minus SPY's return over the same window (market-adjusted).

## Targets, in order

1. **Move size**: |market-adjusted reaction|. Baseline: the website's current band (HAR forecast plus the stock's
   past-earnings scaling). Metric: QLIKE on the squared move, and coverage of the 68% and 95% bands. Useful for the
   website whether or not it trades. Tradable check, 2024 on only (when Alpaca option history starts): the model's
   move against the implied move from the straddle.
2. **Pre-earnings drift / announcement premium** (Barber, De George, Lehavy & Trueman 2013; Frazzini & Lamont):
   market-adjusted return from the close 5 days before the event to the close before the reaction window. It is
   ranked across all events in the same week, so it is tradable with stock only.
3. **Reaction direction**: sign and size of the market-adjusted reaction. There are no consensus estimates, so the
   surprise proxy is a seasonal random-walk SUE from SEC XBRL EPS. This target is attempted last.

## Features (each stamped with the time it became known; nothing from after the decision time)

| Family | Source | Known at |
|---|---|---|
| Price and volatility: trailing returns, realised volatility, HAR forecast, last 4-8 earnings moves, run-up | Alpaca daily and 5-minute bars | previous close |
| Fundamentals: revenue and EPS growth, margin trend, accruals, SUE history | SEC companyfacts (`filed` date) | filing date |
| Insiders: net open-market buys and sells (codes P/S), 30/90/180 days | SEC Form 4 | filing date |
| Institutions: change in 13F holders and shares | SEC 13F data sets | quarter end + 45 days |
| Short interest: level and change | FINRA | publication date |
| Congress: House PTR buys and sells, 90 days | House clerk PTRs | filing date |
| Guidance: tone and language of the previous release's outlook section | 8-K exhibit 99 (`data_sources/guidance.py`) | previous release |
| News sentiment, 1-10 days before the event | Alpaca news (Benzinga, from 2015) with our own sentiment model, no FinBERT | headline time |
| Regulatory pressure: SEC litigation and proceedings, EU, Congress bills | `data_sources/regulatory.py` | publication date |

## Protocol

- Discovery 2017-2021, validation 2022-2026 (the house rule). All model selection, feature choice and tuning happens
  inside discovery with walk-forward folds by year. Validation is scored once per frozen model.
- Every variant tried is logged in `research/earnings_trials.csv` (date, target, features, model, discovery score).
  The validation bar for the best of k variants is raised with a permutation null of the best score.
- Pass bar: validation beats the baseline with t > 3.0 (Diebold-Mariano for target 1; for targets 2 and 3, a
  long-short top-minus-bottom quintile spread net of 10 bps per side, t over weeks).
- Models: a regularised linear baseline first, then gradient boosting. Deep learning only if the event count supports
  it (roughly 6,000 events at top 150, so probably not).
- Feature families are added one at a time on top of the price baseline, each with its incremental discovery score,
  so we can see which family carries the signal.

## Build order

1. Event table: CIK map (including delisted names), 8-K times, timing class, reaction and run-up returns.
2. Baselines for targets 1 and 2, plus the evaluation harness and trial log.
3. Feature families in order of cost: price, then fundamentals, insiders, short interest, 13F, Congress.
4. Text: guidance tone and news sentiment (the largest build, needs the sentiment model).
