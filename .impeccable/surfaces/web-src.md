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

OWN-WORLD: Red Line (DESIGN.md, 2026-11-24). Paper #F5F5F3 with ink #111111 for type, controls and furniture; a solid black masthead edged with a 3px red rule; red #C8102E for the forecast only (expected-move figure, 68/95 bands, price line, focus). Rises and falls are ink with the drawn triangle and a sign, never a colour; amber #9A4F00 marks errors, sells and weak scores; factual chart series are greys. IBM Plex Sans throughout, hierarchy by size and weight. Heavy ink rules above sections instead of card borders; hairline rules between rows; corners 2px at most, bars square; no shadows on the page. Dark mode is the night edition: true black, the same roles. Retired: salmon newsprint (read as the FT's colours) and Signal Violet.

STORY: The visitor reads the headline ("Apple expected to move 1.7% on Monday"), sees the range and the price in a ruled figures row, then scans the chart, earnings comparison and evidence columns. They search, switch sections and sort tables with standard controls.

FIRST VIEWPORT: Masthead (site name in serif, section links, search with "/" hint, watchlist, theme). Stock header: kicker line (ticker, name, exchange), serif headline with the expected move, one-sentence dek with the 68% range and today's move, then a four-figure row (price, today, expected move, next earnings) on a top rule. Below: section tabs, then the chart (2/3) beside Next earnings and key stats (1/3).

FORM: Market Pages, my top-ranked grounded candidate (position 1), chosen as the pick card. seed:f50045b45f85d33a

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
