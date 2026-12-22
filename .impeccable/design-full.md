---
name: Expected Move
description: The stock page as the face of an engraved share certificate. Bond paper and engraving-blue ink, a didone for headlines and key figures, a news grotesk for everything you operate; the expected move is printed like a banknote denomination under the stock's own guilloche seal.
colors:
  bond-paper: "#F2F3EE"
  panel-paper: "#FBFBF8"
  shaded-paper: "#E8EAE3"
  hairline: "#D2D6DE"
  panel-frame: "#B7BDCC"
  engraving-blue: "#14224F"
  faded-ink: "#535D7E"
  on-ink: "#F4F5F0"
  forecast-blue: "#2456E8"
  forecast-band-68: "#9DB6FA"
  forecast-band-95: "#D5DFFA"
  certificate-violet: "#6B3FD1"
  violet-light: "#B9A6F0"
  stamp-gold: "#8A5E0E"
  rise-green: "#047048"
  fall-red: "#C40F2C"
  error-amber: "#A65800"
  masthead-link: "#B4BCD6"
  masthead-blue: "#8FB0FF"
  night-paper: "#111418"
  night-panel: "#191D23"
  night-shaded: "#20252D"
  night-hairline: "#2C323C"
  night-frame: "#3A414D"
  night-ink: "#F1F3F6"
  night-faded-ink: "#A3AAB6"
  night-forecast-blue: "#5C9BFF"
  night-band-68: "#2A55B8"
  night-band-95: "#1A2C55"
  night-violet: "#A98BFF"
  night-violet-light: "#5A4A9C"
  night-stamp-gold: "#E6B85C"
  night-rise-green: "#2FD98A"
  night-fall-red: "#FF5C70"
  night-amber: "#FFB020"
  night-masthead: "#0A0C0F"
typography:
  denomination:
    fontFamily: "Bodoni Moda, Didot, 'Bodoni 72', Georgia, serif"
    fontSize: "clamp(84px, 9vw, 132px)"
    fontWeight: 600
    lineHeight: 0.95
    letterSpacing: "-0.03em"
  display:
    fontFamily: "Bodoni Moda, Didot, 'Bodoni 72', Georgia, serif"
    fontSize: "clamp(30px, 3.2vw, 44px)"
    fontWeight: 600
    lineHeight: 1.06
    letterSpacing: "-0.01em"
  hero:
    fontFamily: "Bodoni Moda, Didot, 'Bodoni 72', Georgia, serif"
    fontSize: "clamp(38px, 4.6vw, 64px)"
    fontWeight: 600
    lineHeight: 1.02
    letterSpacing: "-0.01em"
  headline:
    fontFamily: "Bodoni Moda, Didot, 'Bodoni 72', Georgia, serif"
    fontSize: "clamp(32px, 3.4vw, 44px)"
    fontWeight: 600
    lineHeight: 1.05
    letterSpacing: "-0.01em"
  figure:
    fontFamily: "Bodoni Moda, Didot, 'Bodoni 72', Georgia, serif"
    fontSize: "32px"
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: "-0.005em"
  title:
    fontFamily: "Bodoni Moda, Didot, 'Bodoni 72', Georgia, serif"
    fontSize: "22px"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  wordmark:
    fontFamily: "Bodoni Moda, Didot, 'Bodoni 72', Georgia, serif"
    fontSize: "21px"
    fontWeight: 700
    lineHeight: 1
    letterSpacing: "0.005em"
  dek:
    fontFamily: "Schibsted Grotesk, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.5
  body:
    fontFamily: "Schibsted Grotesk, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Schibsted Grotesk, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "13px"
    fontWeight: 600
    lineHeight: 1.4
  table-head:
    fontFamily: "Schibsted Grotesk, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "12px"
    fontWeight: 600
    lineHeight: 1.4
    letterSpacing: "0.02em"
  tab:
    fontFamily: "Schibsted Grotesk, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "15px"
    fontWeight: 600
    lineHeight: 1.4
rounded:
  inner-rule: "2px"
  surface: "4px"
  control: "4px"
  hairline-control: "3px"
  pill: "9999px"
spacing:
  xs: "6px"
  sm: "12px"
  md: "24px"
  lg: "36px"
  panel: "24px"
  cert-x: "40px"
components:
  panel:
    backgroundColor: "{colors.panel-paper}"
    rounded: "{rounded.surface}"
    padding: "24px"
  certificate-face:
    backgroundColor: "{colors.panel-paper}"
    textColor: "{colors.engraving-blue}"
    rounded: "{rounded.surface}"
    padding: "36px 40px 30px"
  denomination:
    textColor: "{colors.forecast-blue}"
    typography: "{typography.denomination}"
  stamp:
    textColor: "{colors.stamp-gold}"
    rounded: "3px"
    padding: "3px 12px"
  stamp-inline:
    textColor: "{colors.stamp-gold}"
    rounded: "3px"
    padding: "0 7px"
  top-bar:
    backgroundColor: "{colors.engraving-blue}"
    textColor: "{colors.on-ink}"
    padding: "10px 16px 10px 22px"
  side-rail:
    backgroundColor: "{colors.shaded-paper}"
    textColor: "{colors.faded-ink}"
    padding: "16px 10px 12px"
  side-link-current:
    backgroundColor: "{colors.engraving-blue}"
    textColor: "{colors.on-ink}"
    rounded: "{rounded.control}"
    padding: "7px 10px"
  section-tab:
    textColor: "{colors.faded-ink}"
    typography: "{typography.tab}"
    padding: "10px 0"
  section-tab-current:
    textColor: "{colors.engraving-blue}"
  segmented:
    backgroundColor: "{colors.shaded-paper}"
    rounded: "{rounded.control}"
    padding: "3px"
  segmented-item-on:
    backgroundColor: "{colors.engraving-blue}"
    textColor: "{colors.on-ink}"
    rounded: "3px"
    padding: "5px 14px"
  ghost-button:
    textColor: "{colors.engraving-blue}"
    rounded: "{rounded.control}"
    padding: "6px 12px"
  search-big-button:
    backgroundColor: "{colors.engraving-blue}"
    textColor: "{colors.on-ink}"
    rounded: "3px"
  field:
    backgroundColor: "{colors.shaded-paper}"
    textColor: "{colors.engraving-blue}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
  chip:
    textColor: "{colors.engraving-blue}"
    rounded: "{rounded.hairline-control}"
    padding: "1px 9px"
  tile-row:
    backgroundColor: "{colors.panel-paper}"
    rounded: "{rounded.surface}"
    padding: "22px 24px"
---

# Design System: Expected Move

## Overview

**Creative North Star: "The Share Certificate"**

The stock page is the face of an engraved certificate. Each stock carries its own guilloche seal, drawn from its ticker and its expected move, and the expected move itself is printed as a banknote-style denomination, 84 to 132px of didone, beside a one-sentence reading of the range. Below it sit framed panels of evidence, each with a hairline frame and an inner rule, then ruled tables, ink-underlined section tabs and charts filled with engraved hatching. The paper is cool bond, the ink is engraving blue, and the night edition prints the same certificate in light lines on a charcoal slate.

Two faces divide the work. Bodoni Moda names and states: headlines, panel titles, key figures, the wordmark. Schibsted Grotesk operates: body, labels, tables, tabs, controls. Colour is rationed by meaning. Forecast blue is the expected move, its bands and the price line it forecasts. Certificate violet carries factual series. Stamp gold prints stamps. Green and red mean direction only, always with a triangle and a sign. Amber means error.

Depth is printed, not cast. Panels are framed in a hairline with a second rule 5px inside; there are no soft shadows on surfaces. The only shadow in the system belongs to floating layers.

**Key Characteristics:**
- Hairline-framed panels with an inner rule, 4px corners, no surface shadow.
- Didone for headlines, panel titles and every key figure; grotesk for everything operated.
- Proportional lining figures everywhere, because Schibsted's tabular punctuation sets wide.
- Engraved hatching, not flat fills, for chart marks and ranges.
- States are printed as stamps (absolute on the face, `.inline` in text, dashed for estimated).
- Light and night editions as one token set.
- Ink is the active state: current tab underline, current rail page, chosen segment, primary button.
- Signature: the per-stock seal, engraving itself once on page load.

## Colors

Cool bond paper and engraving-blue ink, with one electric accent reserved for the forecast.

### Primary
- **Engraving Blue** (#14224F, 14:1 on paper): text, rules, the top bar, the ink fills of active states (current rail page, chosen segment, primary button), the first factual series and the price pin. Night edition: Night Ink (#F1F3F6).

### Secondary
- **Forecast Blue** (#2456E8, 5.6:1): the expected move and the denomination, the 68 and 95 bands (#9DB6FA and #D5DFFA, rendered as hatching), the price line, focus rings and selection. Night: #5C9BFF with bands #2A55B8 and #1A2C55.
- **Certificate Violet** (#6B3FD1) with **Light Violet** (#B9A6F0): factual chart series and revenue-split bars. Night: #A98BFF and #5A4A9C.

### Tertiary
- **Stamp Gold** (#8A5E0E, 5.4:1): stamps only. Night: #E6B85C.
- **Rise Green** (#047048) and **Fall Red** (#C40F2C): direction only. Night: #2FD98A and #FF5C70.
- **Error Amber** (#A65800): errors, invalid inputs, bad flags. Night: #FFB020.

### Neutral
- **Bond Paper** (#F2F3EE): the page. **Panel Paper** (#FBFBF8): panels, menus, inputs. **Shaded Paper** (#E8EAE3): the side rail, segmented tracks, filled fields, row hovers. **Hairline** (#D2D6DE): row and head rules. **Panel Frame** (#B7BDCC): panel and chip frames. **Faded Ink** (#535D7E, 6.4:1): secondary text. **On Ink** (#F4F5F0): text on ink fills.
- Night: paper #111418, panel #191D23, shaded #20252D, hairline #2C323C, frame #3A414D, masthead #0A0C0F, faded ink #A3AAB6.
- Top bar links rest at #B4BCD6 and focus at #8FB0FF (night: #A3AAB6 and #5C9BFF).

### Named Rules
**The Forecast Rule.** Forecast blue states the expected move and what is drawn from it, the bands and the price line, and nothing else. It never colours links, controls or factual series; ink does controls, violet does facts.

**The Triangle Rule.** Green and red are direction only and always travel with a drawn triangle, a sign (+ or minus) and screen-reader text. Never colour alone.

**The Night Edition Rule.** Night swaps each role for its night token and invents no new roles. Ink and paper invert; every accent brightens; bands deepen so they still read apart.

## Typography

**Display Font:** Bodoni Moda (with Didot, Bodoni 72, Georgia, serif), self-hosted, weights 400 to 900 variable.
**Body Font:** Schibsted Grotesk (with system-ui, Segoe UI, sans-serif), self-hosted, weights 400 to 900 variable.

**Character:** A high-contrast didone that reads as engraved lettering against a sturdy news grotesk that stays out of the way. The didone is spent only where something is named or a number is the point.

### Hierarchy
- **Denomination** (600, clamp 84 to 132px, line 0.95, -0.03em, forecast blue): the expected move on the certificate face. One per page.
- **Display** (600, clamp 30 to 44px, 1.06): the stock headline, max 18ch. Page titles use clamp 32 to 44px; the Home hero clamp 38 to 64px at 16ch.
- **Figure** (600, 32px, 1.15; 24px under 760px): price, change, key figures, index levels (28px), tile values (22px).
- **Title** (600, 22px, 1.2): the head of every panel.
- **Dek** (400, 17 to 18px, 1.5, faded ink, max 68ch): the sentence under a headline.
- **Body** (400, 15px, 1.55): running text and cells; prose measure capped at 36em.
- **Label** (600, 12 to 13px, +0.02em, sentence case): figure labels, table heads (over a 1px ink rule), rail group labels, tabs at 15px.
- **Wordmark** (700, 21px, Bodoni; 18px on phones).

### Named Rules
**The Lining Figures Rule.** Figures are proportional and lining everywhere (`lining-nums proportional-nums`), including tables and key-value rows. Tabular numerals are not used: this grotesk's tabular commas and periods set wide.

**The Two Faces Rule.** Didone for names and key figures only. Any control, tab, table or running text is grotesk.

## Layout

A 1280px content column (`.wrap`, 24px side padding, 16px on phones), widening to 1624px with a 320px right rail on Browse at 1600px and up. A 232px side rail (60px collapsed to monogram strip) sits left from 900px; under 900px it is a 280px drawer opened from the top bar. Panels sit on a 24px gap; panel padding is 24px (32px on wide panels, 20px on phones). The stock page is a wide column beside a 360px side column from 1100px, packed as masonry; once the side column runs out of panels, Earnings history and What the company does run full width below (`.stock-stack`), the company panel splitting into text and revenue columns. Home follows the same rule: Market news runs full width below Most traded and Earnings, its stories in two columns from 1000px. Price axes keep a tight padded domain and print round ticks inside it only. Breakpoints: 600px (phone), 760px (figures to two columns), 900px (rail), 1000px (two-up grids), 1100px (stock two-column, seal moves to the corner). The certificate face holds the body to calc(100% - 320px) so the seal never collides with the text, and at 600px the seal shrinks to 96px in the top corner. Rhythm is 6, 12, 24, 36px.

## Elevation & Depth

Flat and framed. Surfaces carry no shadow; depth comes from the 1px frame, the inner rule, and the paper steps (page, panel, shaded). Floating layers alone, menus, suggestions, chart and regulatory tooltips, take a shadow.

### Shadow Vocabulary
- **Pop** (`box-shadow: 0 8px 24px -8px rgba(20, 34, 79, .22)`; night `0 10px 30px -8px rgba(0, 0, 0, .6)`): menus, suggestion lists, tooltips only.
- **Raise** (`box-shadow: 0 1px 0 rgba(20, 34, 79, .05)`): a hairline lip on toasts and the mobile drawer; not used on panels.

### Named Rules
**The Printed Depth Rule.** A panel is a frame plus an inner rule 5px inside (`rgba` ink at 16%), never a shadow. Only layers that float over content may cast one.

## Shapes

Square and printed. Panels, controls and the side-rail links take 4px corners; chips, stamps, the denomination controls and the big-search button take 3px; the inner rule and chart bars 1 to 2px. Pills (9999px) appear only on scrollbar thumbs and count badges. Icons are a 12-unit drawn set: solid triangles for direction, 1.4 to 1.6 stroke elsewhere. The seal is a circle of fine rosette lines, the one organic form in the system.

## Components

### Certificate Face
Double frame (a 1px panel frame and a 1px ink-55% rule 7px inside), a guilloche underprint of faint concentric blue rings and diagonal lines fading in from the right, the seal at the right, the headline, the denomination with its dek beside it, the engraved range strip, and an absolute stamp at the foot. Under the face: the byline (ticker, chips, ghost actions), then the figures row ruled by a 1px ink line with hairline column dividers.

### Seal (signature)
A guilloche rosette generated from the ticker: the hash picks 7 to 12 petals and the phase; the expected move sets petal depth (6 to 26 units), so calm stocks print round and volatile ones spiky. Nine fine outer rings and seven forecast-blue inner rings frame a centre disc carrying the ticker in Bodoni. It engraves itself once on load (stroke-dashoffset, 1400ms, the blue rings 260ms later and 1700ms long) and is hidden from screen readers. A heavier mini variant (two rings per band, a solid dot) is the wordmark mark at 26px.

### Counterfoil
The tear-off stub that closes every stock and fund page (`.stub`, Counterfoil.jsx): a 2px dotted perforation in the frame colour with two punched holes in the page colour at its ends, 64px above it. Below, a 96px seal (64px on phones), the ticker and the expected move in Bodoni 24px with the move in forecast blue, one sentence with the 68% range and the forecast record's hit rate, and a hairline-ruled row of sources (label muted, name in 600 ink): Alpaca with the price's freshness, SEC EDGAR, House Clerk, FINRA, Finnhub; a fund lists Alpaca and Finnhub only. Name only sources the page actually uses.

### Stamps
Gold, 2px border, 3px corners, uppercase 12px at +0.06em, tilted -4deg. `.stamp` is absolute on the certificate face; `.stamp.inline` is a 12px, 1.5px-border impression within text at -2deg; `.stamp.est` switches the border to dashed to mean estimated. Stamps print a state (earnings date confirmed or estimated, no guidance); they are never decorative.

### Panels
Panel Paper, 1px frame, 4px corners, inner rule. A panel head is a 22px didone title over a 1px hairline with 18px below. Tables inside: 12px 600 heads over a 1px ink rule, 1px hairline row rules, a 6% forecast-blue wash on row hover.

### Tile Row
One framed panel split into three ruled columns (insiders, Congress, regulatory), 22px by 24px padding, 1px hairline dividers (a top rule when stacked under 760px).

### Navigation
- **Top bar:** engraving-blue band (night #0A0C0F), Bodoni wordmark with the mini seal, a soft translucent search field, ghost Alerts and Watchlist with count badges.
- **Side rail:** Shaded Paper strip, 14px 500 links in faded ink; the current page is a solid ink block with On Ink text. Group labels are 12px 600.
- **Section tabs:** a hairline baseline, 28px apart, 15px 600; the current tab carries a 3px ink underline, hover a 3px hairline underline.
- **Segmented control:** a squared Shaded Paper track with 3px padding; the chosen item is a solid ink thumb (night: ink-light) that slides over 150ms ease-out, with On Ink text. Used for every filter and range.

### Buttons, Fields and Chips
- **Ghost:** borderless, 600, 4px corners, a Shaded Paper fill on hover, 0.97 scale on press, a 1px frame inset when pressed on. 40% opacity when disabled.
- **Primary:** only the big search button, solid ink with On Ink text.
- **Field:** Shaded Paper fill, no border, 4px corners; focus is a 2px forecast-blue ring.
- **Chip:** 1px frame, 3px corners, 12px 500, transparent; linked chips take an ink border on hover.

### Charts
Marks use engraved hatching (`Hatch`: 45deg line work in the series colour over an 18% wash) instead of flat fills. The range strip is the same idea: the 95% range fine blue hatching at 4px pitch, the 68% range dense blue line work, a 3px ink price pin ringed in panel colour. Chart colours mirror the tokens in `theme.js` `PALETTE` (light and dark).

### Odds and Forecast Record
- **Verdict:** one line under the day's change, how often the stock moves more ("Ordinary so far: 48 in 100 days move more").
- **Odds:** a chance as a count in 100, over 20 equally likely closes drawn as dots, with a price slider. While the market trades it starts from the live price and shrinks with the time left; otherwise from the last close. Hidden on earnings days.
- **Forecast record:** the last 250 sessions, each move over its 68 and 95 bands, misses included, tagged "Backtest". Freak days sit on the chart's edge with their size written beside them.

### Loading
A pending value is a shimmering 2px-corner bar at text height with screen-reader text "Loading"; it holds the place and claims nothing. Absent data reads "n/a". Responses are cached in memory (api.js): a page seen in the last five minutes paints from the cache and refreshes behind it, hovering or focusing a stock link for 60ms prefetches that page's core data, and the hero's requests go out at high fetch priority while slow evidence panels go low.

## Do's and Don'ts

### Do:
- **Do** frame every panel with a 1px Panel Frame and an inner rule 5px inside; use 4px corners.
- **Do** set headlines, panel titles and key figures in Bodoni Moda 600 and everything operated in Schibsted Grotesk.
- **Do** use lining proportional figures everywhere, including tables.
- **Do** keep forecast blue for the expected move, its bands and the price line.
- **Do** pair every green or red with a triangle, a sign and screen-reader text.
- **Do** print states as stamps: absolute on the face, `.inline` in text, dashed when estimated.
- **Do** fill chart marks and ranges with engraved hatching.
- **Do** show the active state as solid ink: current rail page, chosen segment, primary button, 3px tab underline.
- **Do** keep the shadow for floating layers (menus, tooltips) only.
- **Do** swap to night tokens for the dark edition rather than reinventing roles.

- **Do** let a label carry the meaning. A term's definition may sit behind its "?", closed until asked for.
- **Do** shorten a long company name with an ellipsis in lists, and never let a phone table cut off the expected move.

### Don't:
- **Don't** explain how the site, a chart or a forecast works in running copy. State results, not methods or instructions.
- **Don't** write in the first person: no we, us, our or my.
- **Don't** put a soft shadow on a panel or a control.
- **Don't** use forecast blue on links, controls or factual series.
- **Don't** signal direction with colour alone, and don't use green or red for anything but direction.
- **Don't** use tabular numerals.
- **Don't** set controls, tables or running text in the didone.
- **Don't** use a stamp for decoration or without a state to print.
- **Don't** reach for the category default of soft white cards with a blue accent and a system sans.
- **Don't** add a second accent: stamp gold is for stamps, amber is for errors.
