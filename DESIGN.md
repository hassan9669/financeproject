---
name: Expected Move
description: Each stock page reads like tomorrow's market report, printed in black ink on white paper under a black masthead, with red reserved for the forecast.
colors:
  paper: "#F5F5F3"
  sheet: "#FFFFFF"
  tinted-panel: "#EAEAE6"
  hairline: "#D9D9D4"
  ink: "#111111"
  muted-ink: "#5B5B57"
  masthead: "#0A0A0A"
  masthead-muted: "#A8A8A3"
  masthead-accent: "#FF4D5E"
  signal-red: "#C8102E"
  band-68: "#EFB3BC"
  band-95: "#F8DDE1"
  amber: "#9A4F00"
  series-2: "#7A7A75"
  series-3: "#BDBDB7"
  night-paper: "#0A0A0A"
  night-sheet: "#161616"
  night-tint: "#1C1C1C"
  night-hairline: "#2C2C2B"
  night-ink: "#EDEDEA"
  night-muted: "#A3A39E"
  night-masthead: "#000000"
  night-signal-red: "#FF4D5E"
  night-band-68: "#5C1A24"
  night-band-95: "#2E1015"
  night-amber: "#F2A84B"
  night-series-2: "#8F8F8A"
  night-series-3: "#4A4A47"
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
    backgroundColor: "{colors.signal-red}"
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
    backgroundColor: "{colors.series-2}"
    rounded: "{rounded.none}"
---

# Design System: Expected Move

## Overview

**Creative North Star: "Tomorrow's Market Report"**

Every stock page is set as a financial newspaper's report on that stock: the expected move is the headline sentence, a dek explains it in plain words, a byline names the company, and the evidence follows in dense, ruled columns. The world is "Red Line": black ink on white paper, a solid black masthead ruled off from the page by a 3px red line, and red reserved for the forecast alone. Structure comes from rules, not boxes: a heavy ink line opens every section, hairlines separate rows, and a thin column rule divides the main column from the side column on wide screens.

Density is a newspaper's density. Tables are agate-small with uppercase headings, figures are big bold numerals in a ruled row, and white space is spent on rhythm between sections rather than padding inside cards. One family, IBM Plex Sans, sets everything; hierarchy is size and weight. The world rejects the category's grid of identical white rounded cards with a single blue accent, and it rejects green-up, red-down colouring.

Dark mode is the night edition: true black ground, the masthead pure black, the same roles; red lifted to a brighter coral and the bands deepened so they still read apart.

**Key Characteristics:**
- White paper, black ink, a black masthead edged with a 3px red rule.
- Red (the signal) belongs to the forecast alone: the expected-move figure, the 68/95 bands, the price line, focus, selection, the masthead's search button and rule.
- Direction is ink: a drawn triangle and a sign, never a colour.
- Amber marks what needs attention: errors, insider sells, analyst sell share, weak scores.
- Factual chart series are greys; bars are square.
- IBM Plex Sans throughout, hierarchy by size and weight; tabular lining numerals in data.
- Heavy ink rules open sections; hairlines between rows; no card boxes.
- Corners are square or barely softened (2px); shadows only on floating layers.

## Colors

"Red Line": black ink for type, controls and furniture; red for the forecast; amber for warnings; greys for facts.

### Primary
- **Press Ink** (ink): near-black. Body type, every heavy rule, the fill of every pressed or active control, rises and falls, the live dot, the price mark on the range strip, and the first factual chart series (s1). Controls are ink, like the paper's furniture, never a brand hue.

### Secondary
- **Signal Red** (signal-red): the forecast and only the forecast. The expected-move figure wherever it is stated, the 68/95 bands (as its tints), the price line the bands forecast, the focus ring, text selection (26% mix), and the masthead's search button and bottom rule. On the black masthead the current-link underline and focus ring use the lifted red (masthead-accent) so they show.
- **Forecast Bands** (band-68, band-95): red tints for the 68% and 95% ranges in the range strip and the chart's forecast fan.

### Tertiary
- **Amber** (amber): what needs attention. Error text, invalid-input borders, insider sells, analyst sell share, bad flags and the bad and watch ends of score zones. 5.5:1 on the paper.

### Neutral
- **Paper** (paper): the page itself.
- **Masthead** (masthead): a solid black bar with paper text, masthead-muted links and a 3px signal-red rule beneath.
- **Light Sheet** (sheet): inputs, menus, suggestion lists, tooltips, toasts.
- **Shaded Panel** (tinted-panel): table group rows, hover and current-row fills, split-bar tracks, the rail's current link.
- **Hairline** (hairline): rules between rows, column rules, chip and toggle borders.
- **Faded Ink** (muted-ink): secondary text, labels, table headings, deks (6.4:1 on the paper).
- **Series Greys** (ink, series-2, series-3): factual chart series, darkest first. Single-series bars use series-2.

### Named Rules
**The Signal Rule.** Ink carries text, controls and direction; red carries the forecast; amber carries what needs attention; greys carry factual series. Red on anything that is not the forecast dilutes the one thing the page is for, and red can never mean "fell". No other hue appears.

**The Arrow Rule.** Direction is never a colour: every rise or fall is ink, carried by the drawn up or down triangle and the sign (+ or −), with screen-reader text. A live tick flashes a 22% ink wash either way.

**The Night Edition Rule.** Dark mode swaps every role for its night-* token, never reinvents roles. Red brightens, amber lightens, bands deepen so they still read apart on black.

**Why not the newsprint.** The site used to sit on salmon newsprint with teal and claret: the Financial Times' own house colours, so it read as borrowed branding rather than its own product. A neutral grey pass followed and read as generic (warm off-white plus serif is the default AI-product look), so the palette became Signal Violet the same day (2026-11-22). The editorial structure (ruled columns, no cards) stayed throughout.

**Why not violet, why not green-red.** Signal Violet (blue-black ink, violet forecast, green rises, coral-red falls) was replaced on 2026-11-24 at the owner's request for black and red. Once red is the forecast it cannot also mean "fell", so direction moved to ink plus triangles and signs, and amber took over warnings and the bad end of scores. The serif pairing (Source Serif 4 with Libre Franklin) went at the same time for one sans family.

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
- **Floating layer** (`box-shadow: 0 8px 24px rgba(0, 0, 0, .14)`; night `0 8px 24px rgba(0, 0, 0, .6)`): popovers, menus, tooltips, toasts only.

### Named Rules
**The Rules Not Boxes Rule.** A section is a heavy rule and a heading, never a bordered or shadowed card. If it lies on the page, it is flat.

## Shapes

Square by default. Controls, inputs and chips take a barely softened 2px corner; sections, tables, bands, tracks and chart bars take none. Lines do the shaping work: the 3px red rule under the masthead; 4px ink rules above page titles, home sections and the footer; 2px ink rules above each section; 1px ink rules under table headings, figures rows and section tabs; 1px hairlines between rows. The live status dot is the only circle. The favicon is the same world in miniature: a black square, the red range strip (68% band inside the deep 95% band) and a white price tick.

## Components

### Buttons
Ruled and plain, filled with ink only when on.
- **Shape:** 2px corner, 1px ink border.
- **Default:** transparent with ink text, 600 weight, 14px, 7px by 14px (small variant 3px by 10px, 13px).
- **Hover / Active:** shaded panel fill on hover; scales to 0.97 on press over 150ms with a quick ease-out.
- **Pressed (aria-pressed):** ink fill with paper text.
- **Focus:** 2px signal-red outline, offset 2px.

### Toggles
Value toggles (ranges, periods, chart bands) are hairline-bordered boxes, 4px by 11px, 13px 600. Hover darkens the border to ink; on fills with ink and paper text. Disabled drops to 40% opacity.

### Chips
Hairline-bordered, 2px corner, 11.5px 600 uppercase with 0.04em tracking. Linked chips darken their border to ink on hover; the on state fills with ink. Flags in tables are square, 11px 700 uppercase: good in ink, watch in faded ink with a hairline border, bad in amber, each with a half-strength border of its own colour.

### Section Tabs
The paper's section names: uppercase, faded ink, no box, 28px apart over a 1px ink rule. The current section turns ink with a 3px ink underline; hover shows a hairline underline. On narrow screens the row scrolls sideways and fades at the right edge.

### Inputs / Fields
- **Style:** light sheet fill, 1px ink border, 2px corner, joined flush to an ink submit button.
- **Focus:** 2px signal-red outline inset by 2px.
- **Error:** amber border, amber 12px message below.

### Navigation
The masthead is the paper's nameplate: a solid black bar with a 700 23px wordmark in paper, uppercase links in masthead-muted that turn paper with a 2px lifted-red underline when current, ruled off from the page by a 3px signal-red line. In the masthead the search input sits flush and its submit button wears the signal (red fill, white text). Utility buttons (Watchlist, alerts, theme) are ghost buttons with a 34% paper border. Under 600px the links become a sideways-scrolling row and search drops to its own full-width line; at mid widths the theme toggle shows only its icon.

### Tables
Newspaper agate: uppercase 11px label headings over a 1px ink rule, hairlines between rows, no last-row rule, right-aligned numbers. Sortable headings are bare buttons with a small drawn triangle; the sorted heading turns ink. Group rows are uppercase labels on the shaded panel.

### Charts
The price line is signal red (2px) because it is what the bands forecast; the 68/95 fan and today's bands are the band tints and sweep open left to right on first show. Every factual series is a grey from s1 to s3, never red: single-series bars in series-2, stacked series darkest first. Insider buys are ink, sells amber. Bars have square corners. Tooltips are floating layers.

### Headline Block (signature)
The stock page opens like a story: a bold display headline stating the expected move, a muted dek with the key figures set in ink 600, a byline (bold ticker, company name, exchange and index chips, industry, and the watchlist and alert buttons pushed right), then the figures row: four cells (price, close change, expected move, next earnings) under a 1px ink rule, each an uppercase label, a 30px bold figure and a 13px muted note. The expected move is red; the close change is ink with its triangle and sign. A live price flashes a 22% ink wash for 0.6s when it ticks. The block settles in once, top to bottom, over 420ms.

### Range Strip (signature)
A 16px square track under the figures: the 95% band, the 68% band inside it, and a 3px ink mark for the price that slides over 250ms. The 68% ends are labelled above in 12px 600, the 95% ends below in muted 12px.

## Do's and Don'ts

### Do:
- **Do** open every section with a 2px ink rule and a 20px bold title, and page-level breaks with a 4px ink rule.
- **Do** separate rows with 1px hairlines and remove the rule on the last row.
- **Do** fill active and pressed controls with ink and paper text.
- **Do** keep red for the forecast: the expected move, its bands, the price line, focus, selection and the masthead's search and rule.
- **Do** show every rise or fall in ink with the drawn triangle icon, a sign and screen-reader text.
- **Do** use amber for errors, sells and weak scores, and greys (s1-s3) for every factual chart series.
- **Do** draw icons from the shared 12-unit SVG set (1.6 stroke or solid fill, 0.8em, sitting on the baseline).
- **Do** use the light sheet, a 1px ink border and the floating-layer shadow for anything that floats.
- **Do** cap running text at 36em in sections, the hero dek at 62ch and deks at 68ch.

### Don't:
- **Don't** box sections as rounded, bordered or shadowed white cards.
- **Don't** introduce a blue or any brand accent for controls; controls are ink.
- **Don't** colour a rise green or a fall red; direction is ink plus triangle and sign.
- **Don't** use red for errors, warnings or a factual chart series.
- **Don't** round corners beyond 2px, or round bars, tracks or bands at all.
- **Don't** put shadows on anything that lies on the page.
- **Don't** add a second typeface; hierarchy is size and weight in IBM Plex Sans.
- **Don't** signal direction with colour alone.
