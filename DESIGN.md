---
name: Expected Move
description: Each stock page reads like tomorrow's market report, set in midnight ink on bright paper under a midnight masthead, with electric blue reserved for the forecast and vivid green and red for direction.
colors:
  paper: "#F7F8FC"
  sheet: "#FFFFFF"
  tinted-panel: "#ECF0F8"
  hairline: "#D9DFEB"
  ink: "#0E1424"
  muted-ink: "#4F5870"
  masthead: "#0E1424"
  masthead-muted: "#A9B3C7"
  masthead-accent: "#5C9BFF"
  electric-blue: "#0B4FFF"
  band-68: "#A9C3FF"
  band-95: "#D6E3FF"
  rise: "#007A4B"
  fall: "#D9102B"
  amber: "#A65800"
  violet: "#7A3CFF"
  light-violet: "#BBA5FF"
  night-paper: "#0B1020"
  night-sheet: "#141B2E"
  night-tint: "#1A2238"
  night-hairline: "#2A3550"
  night-ink: "#EEF2FA"
  night-muted: "#A9B3C7"
  night-masthead: "#060914"
  night-electric-blue: "#5C9BFF"
  night-band-68: "#1E46A8"
  night-band-95: "#142A63"
  night-rise: "#1FE08F"
  night-fall: "#FF4D63"
  night-amber: "#FFB020"
  night-violet: "#A57CFF"
  night-light-violet: "#5B4A9C"
typography:
  display:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(30px, 4vw, 50px)"
    fontWeight: 700
    lineHeight: 1.06
    letterSpacing: "-0.015em"
  page-title:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "40px"
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: "-0.015em"
  figure:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "30px"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.01em"
    fontFeature: "tnum, lnum"
  headline:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "26px"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.01em"
  title:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "20px"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.005em"
  dek:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "19px"
    fontWeight: 400
    lineHeight: 1.45
    fontFeature: "lnum, pnum"
  story:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.35
  body:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
  small:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "11px"
    fontWeight: 700
    letterSpacing: "0.05em"
  nav:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "12.5px"
    fontWeight: 600
    letterSpacing: "0.05em"
  wordmark:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "23px"
    fontWeight: 700
    lineHeight: 1
    letterSpacing: "-0.01em"
rounded:
  none: "0px"
  control: "2px"
spacing:
  hair: "4px"
  xs: "6px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  section: "28px"
  2xl: "32px"
  gutter-wide: "40px"
components:
  button:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "7px 14px"
  button-hover:
    backgroundColor: "{colors.tinted-panel}"
  button-pressed:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
  toggle:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "4px 11px"
  toggle-on:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
  section-tab:
    backgroundColor: "transparent"
    textColor: "{colors.muted-ink}"
    typography: "{typography.nav}"
    rounded: "{rounded.none}"
    padding: "10px 0"
  section-tab-current:
    textColor: "{colors.ink}"
  chip:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "1px 8px"
  input-search:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
  search-submit:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    padding: "8px 16px"
  search-submit-masthead:
    backgroundColor: "{colors.electric-blue}"
    textColor: "{colors.sheet}"
    padding: "8px 16px"
  masthead:
    backgroundColor: "{colors.masthead}"
    textColor: "{colors.paper}"
    padding: "12px 24px"
  figure-cell:
    textColor: "{colors.ink}"
    typography: "{typography.figure}"
    padding: "8px 16px 0 16px"
  chart-bar:
    backgroundColor: "{colors.violet}"
    rounded: "{rounded.none}"
---

# Design System: Expected Move

## Overview

**Creative North Star: "Tomorrow's Market Report"**

Every stock page is set as a financial newspaper's report on that stock: the expected move is the headline sentence, a dek explains it in plain words, a byline names the company, and the evidence follows in dense, ruled columns. The world is "Electric": midnight ink on bright paper, colour at full strength, a solid midnight masthead ruled off from the page by a 3px electric-blue line, and electric blue reserved for the forecast alone. Structure comes from rules, not boxes: a heavy ink line opens every section, hairlines separate rows, and a thin column rule divides the main column from the side column on wide screens.

Density is a newspaper's density. Tables are agate-small with uppercase headings, figures are big bold numerals in a ruled row, and white space is spent on rhythm between sections rather than padding inside cards. One family, IBM Plex Sans, sets everything; hierarchy is size and weight. The world rejects the category's grid of identical white rounded cards with one blue brand accent on every control: here blue is the forecast and nothing else, and controls are ink.

Dark mode is a deep blue-black where the colours glow: page, panels and masthead sit on three distinct steps (the masthead a step below the page) so every layer reads; blue, green, red, amber and violet lift to brighter tones and the bands deepen so they still read apart.

**Key Characteristics:**
- Bright paper, midnight ink, a midnight masthead edged with a 3px electric-blue rule.
- Electric blue (the signal) belongs to the forecast alone: the expected-move figure, the 68/95 bands, the price line, focus, selection, the masthead's search button and rule. Blue never reads as up or down.
- Direction is the market's convention, vivid green up and vivid red down, always with the drawn triangle, a sign and screen-reader text.
- Amber marks what needs attention: errors and weak scores.
- Factual chart series are ink and violet; bars are square.
- IBM Plex Sans throughout, hierarchy by size and weight; tabular lining numerals in data.
- Heavy ink rules open sections; hairlines between rows; no card boxes.
- Corners are square or barely softened (2px); shadows only on floating layers.

## Colors

"Electric": midnight ink for type, controls and furniture; electric blue for the forecast; vivid green and red for direction; amber for warnings; ink and violet for facts. Every text colour clears 4.5:1 on the page and the shaded rows. Measured WCAG contrast on the page, light / dark: ink 17.3 / 16.9, muted 6.7 / 9.0, blue 5.5 / 6.8, rise 4.7 (4.6 on the tint) / 10.9, fall 4.9 / 5.9, amber 4.9, violet 5.1.

### Primary
- **Midnight Ink** (ink): body type, every heavy rule, the fill of every pressed or active control, the price mark on the range strip and score zones, and the first factual chart series (s1). Controls are ink, like the paper's furniture, never a brand hue.

### Secondary
- **Electric Blue** (electric-blue): the forecast and only the forecast. The expected-move figure wherever it is stated, the 68/95 bands (as its tints), the price line the bands forecast, the focus ring, text selection (26% mix), and the masthead's search button and bottom rule. On the midnight masthead the current-link underline and focus ring use the lifted blue (masthead-accent) so they show.
- **Forecast Bands** (band-68, band-95): blue tints for the 68% and 95% ranges in the range strip and the chart's forecast fan.

### Direction
- **Rise** (rise) and **Fall** (fall): green up, red down. Change figures, sparklines, the drag-to-measure span, insider buys and sells, the analyst buy and sell shares, the live tick wash (a 22% mix of its direction), the live status dot (rise), good flags and the good end of score zones (--good is the rise green). Never without the triangle and sign where a move is stated.

### Tertiary
- **Amber** (amber): what needs attention. Error text, invalid-input borders, bad flags and the bad and watch ends of score zones.

### Neutral
- **Paper** (paper): the page itself.
- **Masthead** (masthead): a solid midnight bar with paper text, masthead-muted links and a 3px electric-blue rule beneath. In dark mode it sits a step below the page (night-masthead).
- **Light Sheet** (sheet): inputs, menus, suggestion lists, tooltips, toasts.
- **Shaded Panel** (tinted-panel): table group rows, hover and current-row fills, split-bar tracks, the rail's current link.
- **Hairline** (hairline): rules between rows, column rules, chip and toggle borders.
- **Faded Ink** (muted-ink): secondary text, labels, table headings, deks.
- **Factual Series** (ink, violet, light-violet as s1-s3): factual chart series in that order. Single-series bars use violet (s2).

### Named Rules
**The Signal Rule.** Ink carries text and controls; electric blue carries the forecast; green and red carry direction; amber carries what needs attention; ink and violet carry factual series. Blue on anything that is not the forecast dilutes the one thing the page is for, and because it is blue it can never be mistaken for a move. No other hue appears.

**The Arrow Rule.** Direction is colour plus shape, never colour alone: every rise is green and every fall red, each carried by the drawn up or down triangle and the sign (+ or −), with screen-reader text. A live tick flashes a 22% wash of its direction's colour.

**The Night Edition Rule.** Dark mode swaps every role for its night-* token, never reinvents roles. The ground is a deep blue-black, not true black, with page, panels and masthead on three distinct steps; blue, green, red, amber and violet brighten; bands deepen so they still read apart.

**Why not the newsprint.** The site used to sit on salmon newsprint with teal and claret: the Financial Times' own house colours, so it read as borrowed branding rather than its own product. A neutral grey pass followed and read as generic (warm off-white plus serif is the default AI-product look). The editorial structure (ruled columns, no cards) stayed throughout.

**History.** Signal Violet (2026-11-22): blue-black ink, violet forecast, green rises, coral-red falls, a serif pairing. Red Line (2026-11-24): black and red, red as the forecast, direction in ink, IBM Plex Sans; dropped the same day because in finance red reads as "down", and its true-black dark mode lacked contrast. Graphite & Steel (2026-11-24): graphite ink, steel-blue forecast, charcoal dark mode; dropped the same day as too muted. Electric (2026-11-24): the current world.

## Typography

**Font:** IBM Plex Sans (self-hosted variable woff2, weights 100-700, latin and latin-ext subsets in web/src/assets/fonts), with system-ui, Segoe UI.

**Character:** One technical grotesk set like a newspaper: bold and tight for the story and its numbers, regular for deks and body, uppercase tracked small sizes for what a reader scans or operates.

### Hierarchy
- **Display** (700, clamp 30-50px, 1.06, -0.015em): the stock headline that states the expected move; max 24ch. The home hero uses the same voice at clamp 30-48px.
- **Page title** (700, 40px, 1.1): list pages, over a 4px ink rule.
- **Figure** (700, 30px, 1.15; 24px under 760px): the four numbers in the figures row and big index values; tabular lining numerals.
- **Headline** (700, 26px, 1.15): home section heads, opened by a 4px ink rule.
- **Title** (700, 20px, 1.2): every section head under its 2px rule.
- **Dek** (400, 19px, 1.45): the muted sentence under a headline, key figures in ink 600; lining proportional numerals; max 68ch (hero dek 62ch).
- **Story** (600, 16px, 1.35): news headlines in lists; risk-factor group heads use 700 16px.
- **Body** (400, 15px, 1.5): running text, capped at 36em inside sections (about 75 characters; measured in em because Plex's zero is much wider than its average letter). Table cells inherit it.
- **Small** (400, 13px): notes, card-head links, byline, chart notes.
- **Label** (700, 11px, 0.05em, uppercase): table headings, figure labels, group rows, status, flags.
- **Nav** (600, 12.5-13px, 0.05em, uppercase): masthead links and section tabs.
- **Wordmark** (700, 23px, -0.01em; 20px under 600px): the masthead nameplate.

### Named Rules
**The Weight Carries the Story Rule.** One family, so hierarchy is size and weight alone. The story (headlines, section heads, the big figures) is bold, tight-tracked and large; deks and body are regular; labels, headings of tables and navigation are small, bold or semibold, uppercase and tracked. Never add a second face, italic display or a decorative weight to make a level stand out.

**The Tabular Numbers Rule.** Every figure, table and key-value uses tabular lining numerals so columns align. Only the dek sets proportional lining numerals, because it is prose.

## Layout

Content sits in a 1280px column (24px gutters, 16px under 600px). On screens 1200px and wider, a 188px sticky index rail sits on the left of a 1600px layout, separated by a hairline. Sections pair a wide main column (flex basis 640px) with a side column (basis 320px); from 1100px the side column is set off by a vertical hairline column rule with 24px padding instead of a gap. Sections stack 28px apart; rows of sections start 32px below the previous. Three-up grids use 24px by 40px gaps and collapse to one column under 760px. The figures row is four columns divided by hairlines, two columns under 760px. Text-heavy multi-group lists flow as newspaper columns (two columns, 380px minimum, 40px gap with a hairline column rule). Tables scroll horizontally on small screens rather than reflowing.

## Elevation & Depth

The page is flat. Depth comes from rules and tinted panels, not shadow. Only floating layers that sit above the page (search suggestions, the watchlist and alert menus, chart and bar tooltips, toasts) lift, each on the light sheet with a 1px ink border and one soft shadow.

### Shadow Vocabulary
- **Floating layer** (`box-shadow: 0 8px 24px rgba(14, 20, 36, .16)`; night `0 8px 24px rgba(0, 0, 0, .55)`): popovers, menus, tooltips, toasts only.

### Named Rules
**The Rules Not Boxes Rule.** A section is a heavy rule and a heading, never a bordered or shadowed card. If it lies on the page, it is flat.

## Shapes

Square by default. Controls, inputs and chips take a barely softened 2px corner; sections, tables, bands, tracks and chart bars take none. Lines do the shaping work: the 3px electric-blue rule under the masthead; 4px ink rules above page titles, home sections and the footer; 2px ink rules above each section; 1px ink rules under table headings, figures rows and section tabs; 1px hairlines between rows. The live status dot is the only circle. The favicon is the same world in miniature: a midnight square, the electric-blue range strip (the bright 68% band inside the deep 95% band) and a paper-white price tick.

## Components

### Buttons
Ruled and plain, filled with ink only when on.
- **Shape:** 2px corner, 1px ink border.
- **Default:** transparent with ink text, 600 weight, 14px, 7px by 14px (small variant 3px by 10px, 13px).
- **Hover / Active:** shaded panel fill on hover; scales to 0.97 on press over 150ms with a quick ease-out.
- **Pressed (aria-pressed):** ink fill with paper text.
- **Focus:** 2px electric-blue outline, offset 2px.

### Toggles
Value toggles (ranges, periods, chart bands) are hairline-bordered boxes, 4px by 11px, 13px 600. Hover darkens the border to ink; on fills with ink and paper text. Disabled drops to 40% opacity.

### Chips
Hairline-bordered, 2px corner, 11.5px 600 uppercase with 0.04em tracking. Linked chips darken their border to ink on hover; the on state fills with ink. Flags in tables are square, 11px 700 uppercase: good in green, watch in faded ink with a hairline border, bad in amber, each with a half-strength border of its own colour.

### Section Tabs
The paper's section names: uppercase, faded ink, no box, 28px apart over a 1px ink rule. The current section turns ink with a 3px ink underline; hover shows a hairline underline. On narrow screens the row scrolls sideways and fades at the right edge.

### Inputs / Fields
- **Style:** light sheet fill, 1px ink border, 2px corner, joined flush to an ink submit button.
- **Focus:** 2px electric-blue outline inset by 2px.
- **Error:** amber border, amber 12px message below.

### Navigation
The masthead is the paper's nameplate: a solid midnight bar with a 700 23px wordmark in paper, uppercase links in masthead-muted that turn paper with a 2px lifted-blue underline when current, ruled off from the page by a 3px electric-blue line. In the masthead the search input sits flush and its submit button wears the signal (electric-blue fill, white text; blue-black text in dark mode). Utility buttons (Watchlist, alerts, theme) are ghost buttons with a 34% paper border. Under 600px the links become a sideways-scrolling row and search drops to its own full-width line; at mid widths the theme toggle shows only its icon.

### Tables
Newspaper agate: uppercase 11px label headings over a 1px ink rule, hairlines between rows, no last-row rule, right-aligned numbers. Sortable headings are bare buttons with a small drawn triangle; the sorted heading turns ink. Group rows are uppercase labels on the shaded panel.

### Charts
The price line is electric blue (2px) because it is what the bands forecast; the 68/95 fan and today's bands are the band tints and sweep open left to right on first show. Every factual series is ink or violet (s1 ink, s2 violet, s3 light violet), never blue: single-series bars in violet, stacked series in s1-s3 order. Direction series take green and red: sparklines and list-page lines by their net move, the drag-to-measure span by its sign, insider buys green and sells red. Bars have square corners. Tooltips are floating layers.

### Headline Block (signature)
The stock page opens like a story: a bold display headline stating the expected move, a muted dek with the key figures set in ink 600, a byline (bold ticker, company name, exchange and index chips, industry, and the watchlist and alert buttons pushed right), then the figures row: four cells (price, close change, expected move, next earnings) under a 1px ink rule, each an uppercase label, a 30px bold figure and a 13px muted note. The expected move is electric blue; the close change is green or red with its triangle and sign. A live price flashes a 22% wash of its direction's colour for 0.6s when it ticks. The block settles in once, top to bottom, over 420ms.

### Range Strip (signature)
A 16px square track under the figures: the 95% band, the 68% band inside it, and a 3px ink mark for the price that slides over 250ms. The 68% ends are labelled above in 12px 600, the 95% ends below in muted 12px.

## Do's and Don'ts

### Do:
- **Do** open every section with a 2px ink rule and a 20px bold title, and page-level breaks with a 4px ink rule.
- **Do** separate rows with 1px hairlines and remove the rule on the last row.
- **Do** fill active and pressed controls with ink and paper text.
- **Do** keep electric blue for the forecast: the expected move, its bands, the price line, focus, selection and the masthead's search and rule.
- **Do** show every rise in green and every fall in red, always with the drawn triangle icon, a sign and screen-reader text.
- **Do** use amber for errors and weak scores, and ink and violet (s1-s3) for every factual chart series.
- **Do** draw icons from the shared 12-unit SVG set (1.6 stroke or solid fill, 0.8em, sitting on the baseline).
- **Do** use the light sheet, a 1px ink border and the floating-layer shadow for anything that floats.
- **Do** cap running text at 36em in sections, the hero dek at 62ch and deks at 68ch.

### Don't:
- **Don't** box sections as rounded, bordered or shadowed white cards.
- **Don't** use blue or any brand accent for controls or factual series; controls are ink, blue is the forecast.
- **Don't** let blue mean up or down, or use green and red for anything but direction and the good end of scores.
- **Don't** use red for errors or warnings; those are amber.
- **Don't** round corners beyond 2px, or round bars, tracks or bands at all.
- **Don't** put shadows on anything that lies on the page.
- **Don't** add a second typeface; hierarchy is size and weight in IBM Plex Sans.
- **Don't** signal direction with colour alone.
