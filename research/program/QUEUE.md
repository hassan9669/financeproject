# Test queue

Before each test: literature check, ledger rows, `python -m research.program.ledger stamp`, then run. One at a time.

| order | test | status |
|---|---|---|
| T1 | FOMC window split into (a) 14:00 to close the day before, (b) overnight, (c) open to 13:59; before vs after Feb 2016; SPY, QQQ | done: overnight leg meets its own criteria but no longer survives BH; other two fail |
| T2 | Intraday periodicity (Heston, Korajczyk, Sadka): same half-hour slot, lags 1-5 days; needs stock_5min/ | done: fails after costs |
| T3 | Overnight vs intraday tug of war (Lou, Polk, Skouras); daily data | done: fails, both legs |
| T4 | Macro announcement days: CPI, payrolls, FOMC vs other days, market returns; daily data | done: fails, all four |
| T5 | Turn-of-month and pre-holiday effects on SPY; daily data | done: fails, both |
| T6 | Daily short-term reversal in the stock universe, net of realistic costs, liquidity filters | done: fails, both |
| T7 | Post-earnings drift with SEC filing dates as the announcement proxy, if available | done: see ledger |
| after T7 | Propose 10 more hypotheses (2024-2026 papers and own ideas), each with why it exists and why it is not arbitraged away. Do not run until Hassan approves | done: see below |

## Follow-up tests

Hassan approved running these on 2026-12-21. Run, all failed: T8, T10, T11, T12, T13, T16 (rows in LEDGER.md). T9 and T14 were run later the same day with Yahoo bond ETF prices; both failed. Not run: T15 (needs Treasury auction dates), T17 (expected to fail on costs). The literature checks used abstracts and summaries, not full papers.

| id | hypothesis | source | why it should exist | why it would not be arbitraged away | data |
|---|---|---|---|---|---|
| T8 | End-of-day reversal: the day's losers to 15:30 beat its winners from 15:30 to the close | Baltussen, Da, Soebhag 2025 | Intraday losers are bought back into the close as shorts cut overnight exposure and dip buyers step in | A 30-minute trade with a full spread each way; risk limits force the flows whatever the price | stock_5min/ |
| T9 | Rebalancing pressure: after stocks beat bonds enough to push a 60/40 fund past a threshold, stocks underperform bonds the next day | Harvey, Mazzoleni, Melone 2025 (17 bps next day, 1997-2023) | Funds follow fixed allocation rules and must sell whatever rose | Mandates do not respond to price; front-runners need capital exactly when stocks have run. Our month-end version already failed | SPY minute bars; needs bond ETF prices |
| T10 | The overnight gap into CPI and payrolls mornings is positive when VIX is high | Own idea, from T1b; Hu, Pan, Wang, Zhu 2022 | Same as T1b: few want to hold overnight into scheduled news when fear is high | It is pay for bearing risk, so competition shrinks it but does not remove it. Partly seen: T4 used the same days | SPY and QQQ minute bars, VIX |
| T11 | Daily reversal in the 50 most liquid stocks works only when VIX is high | Nagel 2012; own variant after T6b | Dealers and market makers pull back when volatility jumps, so absorbing sales pays more | Capital is scarcest exactly then. Partly seen: T6b had a gross effect on this data | stock_5min/, VIX |
| T12 | After a large index move by 15:30, the move continues into the close and reverses by the next open | Barbon, Beckmeyer, Buraschi, Moerke 2021; own extension to the single-stock leveraged ETF era | Leveraged ETFs must trade in the direction of the day's move near the close | Their rebalancing is contractual and has grown; fading it means holding overnight risk | SPY and QQQ minute bars |
| T13 | Moves in the last 5 minutes of the day reverse overnight | Bogousslavsky and Muravyev (closing auction) | Index funds need the closing price and push it in one direction | Index funds are judged against the close, so they accept the cost; the reversal is earned overnight, unhedged | stock_5min/ |
| T14 | Long Treasuries drift up the day before FOMC, ahead of the stock drift | Pan and Peng 2026 draft | Rate uncertainty begins to resolve before the announcement | Pay for rate risk on 8 days a year, too rare to fill a fund's capacity | Needs Treasury ETF prices |
| T15 | SPY rises in the hours after 13:00 on 10- and 30-year Treasury auction days | NY Fed Staff Report 1188 (yields rise before auctions, fall after); equity link is my own | Dealers hedge ahead of supply and unwind after, easing pressure on rates and so on stocks | Dealer balance sheets are limited; the equity link is indirect, so this is the weakest prior here | SPY minute bars; needs auction dates |
| T16 | Large overnight gaps with no company filing reverse during the day; gaps with an 8-K do not | Own idea | A gap without news is mostly order imbalance; a gap with news is information | Telling the two apart needs filing data before the open, and errors are costly when real news is missed | stock_5min/ plus the 8-K timestamps |
| T17 | In the first half hour, stocks that lag the market's opening move catch up over the next hour | Own idea | Attention and liquidity go to the biggest names first at the open, so prices of others adjust late | Spreads are widest then, which protects the gap. Likely to fail on costs, as T2 did | stock_5min/, SPY minute bars |

## Wider search, 2026-12-21

Areas no earlier test touched: smaller stocks, bonds, the VIX curve, oil and gas, gold, country funds, Bitcoin, new listings, SEC filing times, and the volatility model itself. Rows T9, T14, T18 to T32 and TV1 to TV4 in LEDGER.md. One pass: T32.

| lead | next step |
|---|---|
| T18b and T32, Treasuries over the last three sessions of the month | Freeze the rule. It is the first candidate worth opening the holdout for |
| T27, gold overnight | Net t 2.48 pooled, short of the bar in both periods. Leave it |
| T9, rebalancing pressure | Net t 2.18 pooled, right sign in both periods. Same mechanism as T18b, so not independent support |
| TV1, VIX in the volatility model | 4% lower loss, but it comes from a few crisis weeks (t 1.75). Not enough to change the site |

## Follow-ups, 2026-12-21

T33 to T37 and TV5. One pass: TV5, a stock that has moved a lot today moves more in the rest of the day. It now sets the live odds on the stock page.

- T33 to T36 asked why month-end Treasuries rise. The rise is no bigger in refunding months, does not reverse, and does not clearly show in foreign (T35, t 2.01) or corporate bonds. The index-buying story is not confirmed.
- Placebo, not a test: of 18 three-session windows in the month, the last one is the best (23.6 bps, t 5.9). Next is the window ending 9 sessions before month end (12.6 bps, t 3.0).
- T37, month-end euro: nothing.
