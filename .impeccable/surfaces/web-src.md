---
version: 1
slug: "web-src"
primary_target: "web/src"
related_targets: []
---

# Surface brief: the whole web app (web/src)

Mode: Operate. A stock research tool; the stock page answers "how big a move should I expect" first.
Audience: the builder now, retail investors later. Task: look up a stock, read the expected move, check the evidence.
Constraints: PRODUCT.md (free data, no placeholders, arrows with colour, sources shown). Pages and routes unchanged.

## Direction contract

THESIS: The stock page reads as tomorrow's market report: the expected move is a headline sentence, the evidence is set in dense newspaper columns. Refuses the category's grid of identical white cards with a blue accent.

OWN-WORLD: Electric (DESIGN.md, 2026-11-24). Bright paper #F7F8FC with midnight ink #0E1424 for type, controls and furniture; a solid midnight masthead edged with a 3px electric-blue rule; electric blue #0B4FFF (#5C9BFF dark) for the forecast only (expected-move figure, 68/95 bands #A9C3FF/#D6E3FF, price line, focus, selection, masthead search); blue never reads as up or down. Direction is the market convention, vivid green up #007A4B and red down #D9102B, always with the drawn triangle, a sign and screen-reader text; amber #A65800 marks errors and weak scores; factual chart series are ink and violet (#0E1424, #7A3CFF, #BBA5FF). IBM Plex Sans throughout, hierarchy by size and weight. Heavy ink rules above sections instead of card borders; hairline rules between rows; corners 2px at most, bars square; shadows only on floating layers. Dark mode is deep blue-black (#0B1020 page, #141B2E surface, #060914 masthead), three distinct steps. Retired: salmon newsprint (read as the FT's colours), Signal Violet, Red Line (red reads as "down", true-black dark lacked contrast), Graphite & Steel (too muted).

STORY: The visitor reads the headline ("Apple expected to move 1.7% on Monday"), sees the range and the price in a ruled figures row, then scans the chart, earnings comparison and evidence columns. They search, switch sections and sort tables with standard controls.

FIRST VIEWPORT: Masthead (site name in serif, section links, search with "/" hint, watchlist, theme). Stock header: kicker line (ticker, name, exchange), serif headline with the expected move, one-sentence dek with the 68% range and today's move, then a four-figure row (price, today, expected move, next earnings) on a top rule. Below: section tabs, then the chart (2/3) beside Next earnings and key stats (1/3).

FORM: Market Pages, my top-ranked grounded candidate (position 1), chosen as the pick card. seed:f50045b45f85d33a

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
