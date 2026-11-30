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

## Deviations

- **2026-11-30, universe grown to the top 500.** Made after the price-only results at top 150 were seen (move size
  validation t 2.95; run-up and drift null), so it is not the counts-only decision the universe section describes.
  Reason: power. About 3,000 validation events at top 150 need an event-level IC of about 0.055 for t > 3; top 500
  roughly triples the events. Consequences: the top-150 verdicts stand as scored. On the top-500 events the price
  baselines are re-run as discovery only, and the new feature families (fundamentals, short interest, insiders, 13F)
  are chosen on discovery and scored on validation once, as before. Validation for the 150 names already scored is
  no longer untouched for price-only models; it is for every model with non-price features. Scripts print validation
  only with `--validate`. Short interest (FINRA's free history starts December 2017) has discovery 2018-2021.

## Build order

1. Event table: CIK map (including delisted names), 8-K times, timing class, reaction and run-up returns.
2. Baselines for targets 1 and 2, plus the evaluation harness and trial log.
3. Feature families in order of cost: price, then fundamentals, insiders, short interest, 13F, Congress.
4. Text: guidance tone and news sentiment (the largest build, needs the sentiment model).
- **2026-11-30, frozen move-size model before validation.** Chosen on discovery from the trials in
  `earnings_trials.csv`: linear Gamma GLM, the price features plus short interest (si_pct, log days to cover, change),
  no missing-value indicators, events from 2018 on with all three short features. Discovery gain over price-only:
  t 3.32 (t 2.66 with a dollar-volume control). Validation (`families.py --validate`): walk-forward by year, primary
  test is the weekly QLIKE gain over price-only at t > 3. The site band and the volume-controlled comparison are
  reported as secondary. No permutation adjustment for the number of trials, so a pass is generous; a fail is final.
  **Result (run once, 2026-11-30): FAIL.** 7,944 validation events, 247 weeks. Gain over price-only -0.0051
  (t -0.64); with the volume control t -0.38. Event-level gains by year are +0.0005 to +0.0066 (2026: -0.0014), against
  +0.0125 on discovery. Short interest adds nothing to earnings move size out of sample.
- **2026-11-30, three more families for reaction direction, written before their data was built.**
  1. *Congress* (`congress.py`): House PTR stock trades by filing date, 180 days to asof: buys, sells, net
     (buys - sells) / (buys + sells), members. Senate not included. Scored like the other families in `families.py`
     (discovery, one family at a time); validation once for anything with discovery t > 3.
  2. *Release tone* (`tone.py`): the text of the company's previous earnings release, scored by TF-IDF ridge models
     refit every year on earlier years only (an LLM is not used: it has read what happened next). Two scores:
     trained on the release's own reaction, and trained on the next release's reaction. Same protocol as 1.
  3. *Options skew* (`options_skew.py`), separate protocol, because Alpaca option history starts February 2024 and
     there are no discovery years. No fitting, so the whole 2024-2026 sample is one test of two fixed signals, each
     from daily option closes on the pre-event close, first expiry on or after the reaction day, Black-Scholes IV:
     - skew = IV of the out-of-the-money put nearest K/S 0.95 (0.90-0.975) minus the mean IV of the call and put
       nearest the money (0.975-1.025). Hypothesis (Xing, Zhang & Zhao 2010): higher skew, lower reaction.
     - cpiv = mean over strikes in 0.95-1.05 with both a call and a put of IV(call) - IV(put). Hypothesis (Cremers &
       Weinbaum 2010): higher cpiv, higher reaction.
     Pass: weekly Spearman IC with the market-adjusted reaction in the stated direction, HAC t > 3, and a positive
     net quintile spread (10 bps per side, breakpoints from the previous 13 weeks). Each signal is scored once.
