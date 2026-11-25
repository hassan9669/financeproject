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

THESIS: A calm instrument for one question, how far this stock is likely to move. Product-dashboard polish (Linear, Stripe, Robinhood): content on white sheets floating on bright paper, separated by space and soft shade, never by rules. Quiet everywhere except where colour carries meaning.

OWN-WORLD: Calm Instrument on the Electric palette (DESIGN.md, 2026-11-24). Bright paper #F7F8FC, white sheets #FFFFFF with 12px corners, 24-32px padding and one subtle shadow; midnight ink #0E1424 for type; a midnight top bar (no rule) as the only navigation, no navigation rail (Browse alone gets a 320px content rail at 1600px and wider). Electric blue #0B4FFF (#5C9BFF dark) for the forecast only (expected-move figure, 68/95 bands #A9C3FF/#D6E3FF, price line, focus, selection); blue never reads as up or down and never marks a control. Direction is the market convention, vivid green up #007A4B and red down #D9102B, always with the drawn triangle, a sign and screen-reader text; amber #A65800 marks errors and weak scores; factual series are ink and violet (#0E1424, #7A3CFF, #BBA5FF). IBM Plex Sans, weights 400 body / 500 labels and nav / 600 titles and key figures, sentence case, no uppercase tracking. Controls: one segmented pill control for filters and ranges, ghost and icon buttons, filled inputs; nothing outlined. Corners 8px on controls, full pill on segmented controls and chips. No section, column or row rules; long tables alone keep a faint row line. Charts: smooth monotone lines over a gradient wash, faint horizontal gridlines, no axis lines, muted labels. 150ms ease-out. Dark mode is deep blue-black (#060914 bar, #0B1020 page, #141B2E sheet, #1A2238 tint).

STORY: The visitor reads the expected move first, as a headline and a key figure, sees the range strip, then scans sheets of evidence: chart, earnings comparison, financials, ownership, news. They search from the top bar, switch filters and ranges with pill controls, and sort tables by their headings.

FIRST VIEWPORT: Top bar (wordmark, page links, search with "/" hint, Alerts, Watchlist, theme icon). Stock page: display headline with the expected move, muted dek, byline with chips and ghost actions, key figures (price, today, expected move, next earnings) spaced without dividers, the range strip. Below: section switcher, then sheets for the chart and the side facts.

ROLLOUT: Every page and route is on the new system (tracked in design/TODO.md, completed 2026-11-24): sheets, Segmented, ghost and field primitives in theme.css and ui.jsx. The legacy ruled classes (.card without .sheet, .btn, .page-h, .row/.half; .tab survives only inside .page-tabs) remain in theme.css only as unused fallbacks and can be pruned.

FINISH: each page that moves over ends with light, dark and phone screenshots checked against DESIGN.md.
