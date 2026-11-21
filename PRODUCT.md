# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Primary: the builder, a quant-minded individual investor who uses the site as his own stock research desk and
builds the research behind it. Later: other retail investors who will arrive without knowing the tool or its
vocabulary, so every number has to explain itself.

## Product Purpose

One page per stock that answers, within seconds, how big a move to expect: today's expected range from a calibrated
volatility model, and at earnings the options-implied move against the stock's own history. Everything else on the
page (price history, financials, insiders, Congress trades, filings, regulatory pressure, guidance, news) is
supporting evidence for that judgment. Success: the expected move is read first and trusted, and the evidence behind
it is one glance away.

## Positioning

Expected ranges come from a volatility model (HAR on Garman-Klass variance) validated out of sample in this
project's own research, with bands whose real coverage is measured (about 68% and 95%), plus a separate earnings
band because ordinary bands miss earnings days. Neighbouring sites show price and headlines; this one shows how far
the price is likely to go and how often that has held. Every figure carries its source and freshness.

## Operating Context

- Routes: Home (search, markets today, most traded, earnings this week, news), Browse by family (NYSE, Nasdaq,
  S&P 500, Dow 30), Top 10, Earnings this week, and a stock page with four sections: Overview, Financials & risk,
  Ownership & filings, Sentiment & news.
- Read on a desktop monitor in long sessions today; phones must work (tables scroll, nav collapses).
- Keyboard: "/" focuses search, 1-4 switch stock sections.

## Capabilities and Constraints

- Free data only: Alpaca (IEX trades in real time, consolidated SIP prices 15 minutes delayed), SEC EDGAR (filings,
  XBRL financials, Form 4, 8-K earnings releases, 13F), House clerk disclosures, FINRA short interest, Finnhub free
  tier (calendar, recommendation trends, news), Alpaca options (indicative feed).
- Not available: consensus estimates history, price targets, retail sentiment feeds, intraday futures.
- Up and down always carry an arrow, never colour alone.
- Planned, not built: a news sentiment model of our own (no FinBERT) and a pre-earnings model. Unbuilt features are
  not shown on screen.

## Evidence on Hand

- Research results in research/README.md: what the volatility model does and does not do, measured band coverage
  (69.1% / 95.7% out of sample on 20 large caps; earnings days 51% without the earnings band).
- No testimonials, users, or performance claims exist; none may be invented. The site gives no trading advice.

## Product Principles

1. The expected move is the headline; price is context.
2. Show where every number comes from and how fresh it is.
3. Never put a placeholder, estimate or unverified figure on screen without saying so.
4. Dense is fine; noise is not. Every element earns its place in the judgment.
5. Explain on the page, not in hover-only tooltips, so a newcomer can read it.

## Accessibility & Inclusion

Colour never carries meaning alone (arrows on every change). Keyboard and screen-reader access for every control,
WCAG AA contrast, reduced-motion respected, usable at phone width.
