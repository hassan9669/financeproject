---
version: 1
slug: "web-src"
primary_target: "web/src"
related_targets: []
---

# Surface brief: the whole web app (web/src)

Mode: Operate. A stock research tool; the stock page answers "how big a move should I expect" first.
Audience: the builder and retail investors equally: impressive at first glance, still fast for daily use.
Constraints: PRODUCT.md (free data, no placeholders, arrows with colour, sources shown). Every page, route and feature
stays; the expected-move-first story stays; light and dark editions; the side navigation stays.
Redesign 2026-11-30: the Electric "calm instrument" look was rejected as generic, flat, boxy and amateur in type.

## Direction contract

THESIS: The stock page as a certificate face. Each stock carries its own engraved seal and its expected move is printed like a banknote denomination. Refuses the category's soft white cards with a blue accent and system sans.

OWN-WORLD: Security printing. Cool bond paper #F4F5F0 and engraving-blue ink #14224F; forecast blue #2F6BFF for the expected move, its bands and the price line; certificate violet #6B3FD1 for factual series; stamp gold #B8862E for stamps and attention; green up and red down only for direction, with triangles. Panels are framed like certificates: hairline frame plus an inner rule, square-ish 4px corners, no soft shadows. Bodoni Moda (didone) for headlines and key figures, Schibsted Grotesk for UI and tables with tabular figures. Dark edition: night note, ink #0A0F22 paper, light engraving lines.

STORY: The visitor sees the seal and the denomination (expected move) first, reads the engraved range band, then works through framed panels of evidence with standard tabs, segmented filters, sortable tables and charts.

FIRST VIEWPORT: Ink top bar (Bodoni wordmark with seal mark, search, alerts, watchlist, theme), paper side rail. Stock page: certificate face panel with guilloche underprint, the stock's seal at right (drawn from its ticker and expected move), the headline, the expected move as a 100px+ didone denomination with the range sentence beside it, the engraved 68/95 band with the price pin, an earnings stamp; below it a ruled row of four key figures, then section tabs.

FORM: Certificate (engraved stock certificates and banknote security printing), position 6 of 7 on the grounded list; seed:6cc3bc54dd571a07. Signature move: the per-stock guilloche seal whose petals and amplitude come from the stock's expected move. Raises: one figure owns the first viewport; one numeral face at strict steps; states stamp on; fixed scale across small multiples; changed digits update in place.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
