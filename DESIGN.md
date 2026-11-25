---
name: Expected Move
description: A calm, modern product UI for reading how far a stock is likely to move. White sheets float on bright paper under a midnight top bar; space and soft shade do the separating, electric blue belongs to the forecast alone, vivid green and red carry direction.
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
    fontSize: "clamp(30px, 4vw, 48px)"
    fontWeight: 600
    lineHeight: 1.08
    letterSpacing: "-0.02em"
  page-title:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "30px"
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: "-0.02em"
  figure:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "28px"
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: "-0.015em"
    fontFeature: "tnum, lnum"
  title:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "18px"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "-0.01em"
  dek:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "18px"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "lnum, pnum"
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
    fontSize: "13px"
    fontWeight: 500
    lineHeight: 1.4
  nav:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "14px"
    fontWeight: 500
    lineHeight: 1.4
  wordmark:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "18px"
    fontWeight: 600
    lineHeight: 1
    letterSpacing: "-0.015em"
rounded:
  control: "8px"
  surface: "12px"
  pill: "9999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  2xl: "32px"
  3xl: "48px"
components:
  sheet:
    backgroundColor: "{colors.sheet}"
    rounded: "{rounded.surface}"
    padding: "24px"
  segmented:
    backgroundColor: "{colors.tinted-panel}"
    rounded: "{rounded.pill}"
    padding: "3px"
  segmented-item:
    backgroundColor: "transparent"
    textColor: "{colors.muted-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "5px 14px"
  segmented-item-on:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
  ghost-button:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "6px 12px"
  ghost-button-hover:
    backgroundColor: "{colors.tinted-panel}"
  icon-button:
    backgroundColor: "transparent"
    rounded: "{rounded.control}"
    size: "32px"
  chip:
    backgroundColor: "{colors.tinted-panel}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "2px 10px"
  input:
    backgroundColor: "{colors.tinted-panel}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
  top-bar:
    backgroundColor: "{colors.masthead}"
    textColor: "{colors.paper}"
    padding: "10px 24px"
  nav-link:
    textColor: "{colors.masthead-muted}"
    typography: "{typography.nav}"
    rounded: "{rounded.control}"
    padding: "6px 12px"
  figure:
    textColor: "{colors.ink}"
    typography: "{typography.figure}"
---

# Design System: Expected Move

## Overview

**Creative North Star: "A Calm Instrument"**

The site is a quiet, precise instrument for one question: how far is this stock likely to move? It is built to the polish of the best product dashboards (Linear, Stripe, Robinhood): content sits on white sheets that float on bright paper, separated by space and soft shade instead of lines. Nothing shouts. Type is regular until it has to carry a title or a key figure; controls recede until touched; charts are smooth lines over a soft wash of colour with no axis furniture.

Calm is not grey. The palette stays at full strength where it means something: electric blue for the forecast, vivid green and red for direction, amber for attention. Because everything around them is quiet, those few colours read at once.

Dark mode is a deep blue-black where the same sheets sit a shade above the page and the colours glow.

**Key Characteristics:**
- Sheets on paper: white 12px-cornered surfaces on bright paper, 24 to 32px inside, 24px apart.
- No rules: no section rules, column rules or row hairlines. Long tables alone keep one faint hairline between rows.
- One top bar, midnight, holding the wordmark, pages, search, Alerts, Watchlist and theme. No navigation rail; the only side column is Browse's content rail at 1600px and wider.
- Controls are soft: one segmented pill control for filters and ranges, ghost and icon buttons for actions, filled inputs. No outlined boxes.
- Weights 400 / 500 / 600: body, labels, titles and key figures. Sentence case everywhere; no uppercase tracking.
- Charts are smooth monotone lines with a gradient wash fading to transparent, faint gridlines, no axis lines, muted labels.
- Electric blue belongs to the forecast. Green and red belong to direction, always with an arrow.
- One subtle shadow, 150ms ease-out transitions.

## Colors

The "Electric" palette, unchanged: midnight ink for type, electric blue for the forecast, vivid green and red for direction, amber for attention, ink and violet for factual series. Every text colour clears 4.5:1 on the page, the sheets and the shaded panel. Measured WCAG contrast on the page, light / dark: ink 17.3 / 16.9, muted 6.7 / 9.0, blue 5.5 / 6.8, rise 4.7 (4.6 on the tint) / 10.9, fall 4.9 / 5.9, amber 4.9, violet 5.1.

### Primary
- **Midnight Ink** (ink): body type, titles, key figures, the price mark on the range strip, the first factual chart series (s1).

### Secondary
- **Electric Blue** (electric-blue): the forecast and only the forecast. The expected-move figure wherever it is stated, the 68/95 bands (as its tints), the price line the bands forecast, the focus ring and text selection (26% mix).
- **Forecast Bands** (band-68, band-95): blue tints for the 68% and 95% ranges in the range strip and the chart's forecast fan.

### Direction
- **Rise** (rise) and **Fall** (fall): green up, red down. Change figures, index and sparkline lines and their gradient wash, the drag-to-measure span, insider buys and sells, the live tick wash (a 22% mix), the live status dot, good flags and the good end of score zones.

### Tertiary
- **Amber** (amber): what needs attention. Error text, invalid inputs, bad flags, the bad and watch ends of score zones.

### Neutral
- **Paper** (paper): the page.
- **Sheet** (sheet): every surface that holds content, plus menus, tooltips and toasts, and the on-state of a segmented control.
- **Shaded Panel** (tinted-panel): the track of a segmented control, filled inputs, chips, hover fills on ghost buttons and rows, split-bar tracks.
- **Hairline** (hairline): only the faint row line in long tables (at 60% strength) and the edge of floating layers.
- **Faded Ink** (muted-ink): secondary text, labels, table headings, axis labels, notes.
- **Top Bar** (masthead, masthead-muted, masthead-accent): the midnight bar, its resting links, its focus ring. In dark mode it sits a step below the page (night-masthead).
- **Factual Series** (ink, violet, light-violet as s1-s3): factual chart series in that order; single-series bars use violet.

### Surface steps
Light: paper #F7F8FC, sheet #FFFFFF, shaded panel #ECF0F8. Dark: night-masthead #060914, night-paper #0B1020, night-sheet #141B2E, night-tint #1A2238, and night-hairline #2A3550 as the raised on-state of a segmented control (a sheet-coloured thumb would sit below its track there).

### Named Rules
**The Signal Rule.** Ink carries text and controls; electric blue carries the forecast; green and red carry direction; amber carries what needs attention; ink and violet carry factual series. Blue on anything that is not the forecast dilutes the one thing the page is for, and because it is blue it can never be mistaken for a move. No other hue appears.

**The Arrow Rule.** Direction is colour plus shape, never colour alone: every rise is green and every fall red, each carried by the drawn up or down triangle and the sign (+ or −), with screen-reader text. A live tick flashes a 22% wash of its direction's colour.

**The Night Edition Rule.** Dark mode swaps every role for its night-* token, never reinvents roles. The ground is a deep blue-black, not true black, with top bar, page and sheets on distinct steps; blue, green, red, amber and violet brighten; bands deepen so they still read apart.

## Typography

**Font:** IBM Plex Sans (self-hosted variable woff2, weights 100-700, latin and latin-ext subsets in web/src/assets/fonts), with system-ui, Segoe UI.

**Character:** One technical grotesk set quietly. Most text is regular; medium marks what you scan or operate; semibold is rationed to titles and the numbers that answer the question. Sentence case throughout.

### Hierarchy
- **Display** (600, clamp 30-48px, 1.08, -0.02em): the stock headline that states the expected move; the home hero. Max 24ch.
- **Page title** (600, 30px, 1.15, -0.02em): list and browse pages.
- **Figure** (600, 28px, 1.15; 24px under 760px): key figures (price, today's change, expected move, index levels); tabular lining numerals.
- **Title** (600, 18px, 1.3): the head of every sheet.
- **Dek** (400, 18px, 1.5, muted): the sentence under a headline; key figures in it set in ink 500. Max 68ch.
- **Body** (400, 15px, 1.5): running text, capped at 36em (about 75 characters; Plex's zero is wide, so measure in em). Table cells inherit it.
- **Small** (400, 13px): notes, captions, secondary facts beside a title.
- **Label** (500, 13px, sentence case): table headings, figure labels, segmented items, buttons, chips, tickers in lists.
- **Nav** (500, 14px, sentence case): top-bar links.
- **Wordmark** (600, 18px, -0.015em).

No uppercase, no letter-spaced labels. Bold (700) is not used.

### Named Rules
**The Tabular Numbers Rule.** Every figure, table and key-value uses tabular lining numerals so columns align. Only the dek sets proportional lining numerals, because it is prose.

**The Three Weights Rule.** 400 reads, 500 labels and operates, 600 names a section or states a key figure. Nothing else earns 600; nothing is bold.

## Layout

One centred 1280px column under the top bar (24px gutters, 16px under 600px). The page title sits 32px below the bar; its controls 16px under it; sheets start 24px after the controls. Sheets sit in a grid with 24px gaps: two up from 1000px for peers (index families), one wide column for a long list. Inside a sheet, 24px padding (32px for a lone wide sheet from 1000px, 20px under 600px); title row to content 16px; groups inside a sheet are separated by 24px of space, never a line. A 4-up link grid inside a sheet uses 4px by 24px gaps. Tables scroll sideways on small screens rather than reflow.

At 1600px and wider, Browse widens to 1624px (the top bar widens with it, so the wordmark keeps lining up with the title): the 1280px main column plus a 24px gap and a 320px content rail of sheets. Below 1600px the rail is not rendered at all, so it costs no requests.

### Named Rules
**The Space Not Lines Rule.** Content is separated by space first and a shade step second. Never by a rule: no section rules, column rules, heading underlines or row hairlines. The one exception is a faint hairline (60% hairline) between rows of a long table (more than about 12 rows), where the eye needs a guide across the row.

## Elevation & Depth

Depth is a shade step: paper, then sheet, then floating layer. One shadow level exists and it is subtle.

### Shadow Vocabulary
- **Raise** (`0 1px 2px rgba(14, 20, 36, .04), 0 4px 16px -4px rgba(14, 20, 36, .08)`; night `0 1px 2px rgba(0, 0, 0, .3), 0 8px 24px -8px rgba(0, 0, 0, .5)`): sheets, the on-state of a segmented control, menus, suggestion lists, tooltips, toasts. Floating layers add a 1px hairline edge so a sheet over a sheet still reads.

### Named Rules
**The One Shadow Rule.** There is one shadow and it whispers. No second, heavier level, no coloured glows, no hard offsets.

## Shapes

Soft, consistent corners: 12px on surfaces (sheets, menus, toasts, tooltips 8px), 8px on controls (buttons, inputs, nav links, icon buttons), full pill on segmented controls and chips. Chart bars, bands and tracks take a 2px corner at most so values stay exact. The live status dot is a circle. The favicon is the same world in miniature: a midnight square, the electric-blue range strip and a paper-white price tick.

## Components

### Sheet
The container for every section: sheet fill, 12px corner, the raise shadow, 24px padding. Head row: an 18px 600 title on the left, a 13px muted fact or link on the right, baseline-aligned, 16px above the content. Sheets never nest and never carry a border.

### Segmented Control
The one control for filters and ranges. A pill track in the shaded panel with 3px inset; items are 13px 500 muted pills, 5px by 14px; the on item is ink on a sheet-coloured thumb with the raise shadow. The thumb slides between items over 150ms ease-out (instant under reduced motion). On narrow screens the track scrolls sideways. Keyboard: each item is a button with aria-pressed inside a labelled group.

### Buttons
- **Ghost:** transparent, ink 13-14px 500, 8px corner, 6px by 12px; hover fills with the shaded panel; press scales to 0.97 over 150ms ease-out. On the top bar, ghost buttons use paper text and a 12% paper hover fill.
- **Primary:** the one filled button, for the main action of a page (the hero search submit): ink fill, paper text, 15px 500, 8px corner, sitting inside its field. At most one per page.
- **Icon:** a 32px square ghost button with a drawn icon and an aria-label (the theme toggle).
- **Counts** (Alerts, Watchlist) sit in a small pill after the label: 12px 500, 14% paper fill on the top bar.
- **Disabled:** 40% opacity, no hover.
- **Focus:** 2px electric-blue outline, offset 2px (masthead-accent on the top bar).

### Chips
Full pill, shaded panel fill, 12-13px 500 ink, 2px by 10px. Linked chips darken their fill on hover.

### Inputs
Filled, never outlined: shaded panel fill, no border, 8px corner, 8px by 12px. Focus adds the 2px blue ring. Error: amber 1px inset ring and an amber 12px message below. In the top bar the search field is a 10% paper fill with paper text and its submit button a ghost inside the same field.

### Navigation
One top bar, nothing else: a midnight bar (no rule beneath) with the 600 18px wordmark, sentence-case 14px 500 links in masthead-muted that turn paper with a 12% paper fill when current or hovered, the search field, then Alerts and Watchlist as ghost buttons and the theme as an icon button. It aligns to the 1280px content column. Under 600px the links become a sideways-scrolling row and search drops to its own line.

### Tables
Sentence-case 13px 500 muted headings with no rule under them, 10px by 12px cells, right-aligned numbers, tabular numerals. No row lines in short tables; long tables take the faint row hairline and a sticky heading row on the sheet. Rows take a shaded-panel hover fill. Sortable headings are bare buttons with a small drawn triangle; the sorted heading turns ink.

### Charts
Smooth monotone lines (2px) over a gradient wash of the line's own colour, 18% at the line fading to transparent at the base. No axis lines and no tick marks; faint horizontal gridlines only (#E4E9F2 light, night-tint dark); axis labels in muted 12px. The hover cursor is a faint vertical line and the active point a 4px dot ringed in the sheet colour. The price line and the 68/95 fan are electric blue; index and list-page lines take green or red by their net move; factual series are ink and violet. Tooltips are floating layers.

### Index Tile
One per headline index (S&P 500, Dow Jones, Nasdaq Composite, NYSE Composite, from Yahoo): the index name in 13px 500 muted, the level in points (never a dollar sign) as a 24px 600 figure, the day's change in points and percent with its triangle, and today's smooth sparkline in its direction's colour. On Browse each tile is its own linked sheet, four up (two up under 1000px); on Home they sit as soft cards inside the Markets today sheet.

### Content Rail
Browse only, 1600px and wider: a 320px column of sheets (20px padding) beside the main column. Top movers across every family (5 gainers, 5 losers), the next 7 days' earnings with each earnings-day move in blue, and the watchlist. Rows are 14px links on a 52px ticker column with a muted name that truncates, figures right-aligned, a shaded-panel hover fill.

### Key Figure Block
Above a chart: a 13px 500 muted label (what the number is), the 28px 600 figure, and the move beside it with its arrow, sign and period in muted text.

### Headline Block (signature)
The stock page opens with the display headline stating the expected move, a muted dek, a byline (ticker, company, exchange and index chips, Watchlist and Alerts ghost buttons), then the key figures (price, close change, expected move, next earnings) spaced on the sheet without dividers. The expected move is electric blue; the close change is green or red with its triangle and sign.

### Range Strip (signature)
A 12px track with 2px corners under the figures: the 95% band, the 68% band inside it, and a 3px ink mark for the price that slides over 250ms. The 68% ends are labelled above in 12px 500, the 95% ends below in muted 12px.

## Motion

150ms ease-out (`cubic-bezier(0.23, 1, 0.32, 1)`) for hover fills, presses and the segmented thumb; only colour, opacity and transform animate. Popovers rise 4px and fade in from their trigger. Nothing animates on keyboard actions. Under reduced motion, transitions and movement are off.

## Do's and Don'ts

### Do:
- **Do** put every section on a sheet: 12px corners, the raise shadow, 24 to 32px padding, 24px between sheets.
- **Do** separate groups inside a sheet with space (24px) and, when needed, a shade step.
- **Do** use the segmented pill control for every filter and range, and ghost or icon buttons for actions.
- **Do** fill inputs with the shaded panel instead of outlining them.
- **Do** keep weights to 400 body, 500 labels and nav, 600 for titles and key figures, all in sentence case.
- **Do** draw charts as smooth monotone lines with a gradient wash, faint horizontal gridlines and muted axis labels.
- **Do** keep electric blue for the forecast: the expected move, its bands, the price line, focus and selection.
- **Do** show every rise in green and every fall in red, always with the drawn triangle, a sign and screen-reader text.
- **Do** use amber for errors and weak scores, and ink and violet (s1-s3) for every factual chart series.
- **Do** draw icons from the shared 12-unit SVG set (1.6 stroke or solid fill).
- **Do** transition at 150ms ease-out, on colour, opacity and transform only.

### Don't:
- **Don't** draw section rules, column rules, heading underlines or row hairlines; only long tables keep one faint row line.
- **Don't** outline controls: no bordered toggles, buttons or inputs.
- **Don't** add a navigation rail or a second navigation; the top bar is the only one. Browse's content rail (1600px and wider) holds evidence, not links to pages.
- **Don't** use uppercase or letter-spaced labels, or bold (700) anywhere.
- **Don't** stack shadows or add a heavier level; one subtle shadow only.
- **Don't** nest sheets or border them.
- **Don't** draw axis lines, tick marks or vertical gridlines on charts, or jagged straight-segment lines.
- **Don't** use blue for controls, links or factual series, or let blue mean up or down.
- **Don't** use green and red for anything but direction and the good end of scores, or red for errors (those are amber).
- **Don't** signal direction with colour alone.
- **Don't** add a second typeface.
