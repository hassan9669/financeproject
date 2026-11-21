---
name: Expected Move
description: Each stock page reads like tomorrow's market report, set on salmon newsprint with ruled columns.
colors:
  newsprint: "#FFF1E5"
  sheet: "#FFF8F1"
  tinted-panel: "#F2DFCE"
  hairline: "#DCCBBB"
  ink: "#33302E"
  muted-ink: "#66605B"
  teal-rise: "#0D7680"
  claret-fall: "#990F3D"
  ochre: "#C4762B"
  band-68: "#EFC7AA"
  band-95: "#F8DFCB"
  evening-paper: "#1C1917"
  evening-sheet: "#26221F"
  evening-tint: "#2C2622"
  evening-hairline: "#433A33"
  evening-ink: "#F3E9DF"
  evening-rule: "#E9DDD1"
  evening-muted: "#BCAE9F"
  evening-teal: "#4DB6BC"
  evening-claret: "#DB5874"
  evening-ochre: "#E3A35F"
  evening-band-68: "#7D5B43"
  evening-band-95: "#45362B"
typography:
  display:
    fontFamily: "Source Serif 4, Georgia, Times New Roman, serif"
    fontSize: "clamp(30px, 4vw, 50px)"
    fontWeight: 700
    lineHeight: 1.06
    letterSpacing: "-0.015em"
  page-title:
    fontFamily: "Source Serif 4, Georgia, Times New Roman, serif"
    fontSize: "40px"
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: "-0.015em"
  figure:
    fontFamily: "Source Serif 4, Georgia, Times New Roman, serif"
    fontSize: "30px"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.01em"
    fontFeature: "tnum, lnum"
  headline:
    fontFamily: "Source Serif 4, Georgia, Times New Roman, serif"
    fontSize: "26px"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Source Serif 4, Georgia, Times New Roman, serif"
    fontSize: "20px"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.005em"
  dek:
    fontFamily: "Source Serif 4, Georgia, Times New Roman, serif"
    fontSize: "19px"
    fontWeight: 400
    lineHeight: 1.45
  story:
    fontFamily: "Source Serif 4, Georgia, Times New Roman, serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.35
  body:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
  small:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "11px"
    fontWeight: 700
    letterSpacing: "0.05em"
  nav:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "12.5px"
    fontWeight: 600
    letterSpacing: "0.05em"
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
    textColor: "{colors.newsprint}"
  toggle:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "4px 11px"
  toggle-on:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.newsprint}"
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
    textColor: "{colors.newsprint}"
    padding: "8px 16px"
  figure-cell:
    textColor: "{colors.ink}"
    typography: "{typography.figure}"
    padding: "8px 16px 0 16px"
---

# Design System: Expected Move

## Overview

**Creative North Star: "Tomorrow's Market Report"**

Every stock page is set as a financial newspaper's report on that stock: the expected move is the headline sentence, a serif dek explains it in plain words, a byline names the company, and the evidence follows in dense, ruled columns. The paper is salmon newsprint; ink, teal and claret do all the talking. Structure comes from rules, not boxes: a heavy ink line opens every section, hairlines separate rows, and a thin column rule divides the main column from the side column on wide screens.

Density is a newspaper's density. Tables are agate-small with uppercase grotesk headings, figures are big serif numerals in a ruled row, and white space is spent on rhythm between sections rather than padding inside cards. The world rejects the category's grid of identical white rounded cards with a single blue accent.

Dark mode is the evening edition: warm near-black paper, the same roles, teal and claret lifted so they hold contrast.

**Key Characteristics:**
- Salmon newsprint ground with ink text; teal for rises, claret for falls.
- Serif (Source Serif 4) for headlines, deks and big figures; grotesk (Libre Franklin) for labels, tables, controls.
- Heavy ink rules open sections; hairlines between rows; no card boxes.
- Corners are square or barely softened (2px); shadows only on floating layers.
- Up and down always carry a drawn triangle, never colour alone.

## Colors

A three-ink palette on newsprint: ink for type and furniture, teal and claret reserved for direction.

### Primary
- **Press Ink** (ink): body type, every heavy rule, and the fill of every pressed or active control. Controls are ink, like the paper's furniture, never a brand hue.

### Secondary
- **Market Teal** (teal-rise): rises, the price line, the live dot, the focus ring and text selection tint.
- **Claret** (claret-fall): falls, errors, invalid inputs, the bad end of score zones.

### Tertiary
- **Ochre** (ochre): the second chart series only (comparison lines, Congress bars). Never text, never a control.

### Neutral
- **Salmon Newsprint** (newsprint): the page itself, including the masthead.
- **Light Sheet** (sheet): a lighter sheet laid on the page for inputs, menus, suggestion lists and tooltips.
- **Shaded Panel** (tinted-panel): table group rows, hover and current-row fills, split-bar tracks, the rail's current link.
- **Hairline** (hairline): rules between rows, column rules, chip and toggle borders.
- **Faded Ink** (muted-ink): secondary text, labels, table headings, deks (5.7:1 on newsprint).
- **Forecast Bands** (band-68, band-95): the 68% and 95% ranges in the range strip and the chart's forecast fan; band-68 also marks the watch zone.

### Named Rules
**The Three Inks Rule.** Ink carries text and controls, teal carries rises, claret carries falls. No other hue appears outside a chart series.

**The Arrow Rule.** Teal or claret never stands alone: every direction carries the drawn up or down triangle and a sign, with screen-reader text.

**The Evening Edition Rule.** Dark mode swaps every role for its evening-* token, never reinvents roles. Bands deepen so they still read apart on the dark paper.

## Typography

**Display Font:** Source Serif 4 (with Georgia, Times New Roman)
**Body Font:** Libre Franklin (with system-ui, Segoe UI)

**Character:** A newspaper pairing: a sturdy text serif for the story and its numbers, a workmanlike grotesk for everything a reader operates or scans.

### Hierarchy
- **Display** (700, clamp 30-50px, 1.06): the stock headline that states the expected move; max 24ch. The home hero uses the same voice at clamp 30-48px.
- **Page title** (700, 40px, 1.1): list pages, over a 4px ink rule.
- **Figure** (700, 30px, 1.15; 24px under 760px): the four numbers in the figures row and big index values; tabular lining numerals.
- **Headline** (700, 26px, 1.15): home section heads, opened by a 4px ink rule.
- **Title** (700, 20px, 1.2): every section head under its 2px rule.
- **Dek** (400, 19px, 1.45): the muted serif sentence under a headline, with ink-bold key figures; oldstyle numerals; max 68ch.
- **Story** (600, 16px, 1.35): news headlines in lists; risk-factor group heads use 700 16px.
- **Body** (400, 15px, 1.5): running text, capped at 62ch inside sections. Table cells inherit it.
- **Small** (400, 13px): notes, card-head links, byline, chart notes.
- **Label** (700, 11px, 0.05em, uppercase): table headings, figure labels, group rows, status, flags.
- **Nav** (600, 12.5-13px, 0.05em, uppercase): masthead links and section tabs.

### Named Rules
**The Serif Carries the Story Rule.** Headlines, deks, section heads and the big figures are serif. Labels, tables, controls and navigation are grotesk. A number that is the point of a block is serif; a number in a table is grotesk with tabular figures.

**The Tabular Numbers Rule.** Every figure, table and key-value uses tabular lining numerals so columns align.

## Layout

Content sits in a 1280px column (24px gutters, 16px under 600px). On screens 1200px and wider, a 188px sticky index rail sits on the left of a 1600px layout, separated by a hairline. Sections pair a wide main column (flex basis 640px) with a side column (basis 320px); from 1100px the side column is set off by a vertical hairline column rule with 24px padding instead of a gap. Sections stack 28px apart; rows of sections start 32px below the previous. Three-up grids use 24px by 40px gaps and collapse to one column under 760px. The figures row is four columns divided by hairlines, two columns under 760px. Text-heavy multi-group lists flow as newspaper columns (two columns, 380px minimum, 40px gap with a hairline column rule). Tables scroll horizontally on small screens rather than reflowing.

## Elevation & Depth

The page is flat. Depth comes from rules and tinted panels, not shadow. Only floating layers that sit above the page (search suggestions, the watchlist menu, chart and bar tooltips) lift, each on the light sheet with a 1px ink border and one soft shadow.

### Shadow Vocabulary
- **Floating layer** (`box-shadow: 0 6px 20px rgba(51, 48, 46, .16)`; evening `0 6px 20px rgba(0, 0, 0, .5)`): popovers, menus, tooltips only.

### Named Rules
**The Rules Not Boxes Rule.** A section is a heavy rule and a heading, never a bordered or shadowed card. If it lies on the page, it is flat.

## Shapes

Square by default. Controls, inputs and chips take a barely softened 2px corner; sections, tables, bands and bars take none. Lines do the shaping work: 4px ink rules under the masthead and above page titles, home sections and the footer; 2px ink rules above each section; 1px ink rules under table headings, figures rows and section tabs; 1px hairlines between rows. Dots (the live status dot) are the only circles.

## Components

### Buttons
Ruled and plain, filled with ink only when on.
- **Shape:** 2px corner, 1px ink border.
- **Default:** transparent with ink text, 600 weight, 14px, 7px by 14px (small variant 3px by 10px, 13px).
- **Hover / Active:** shaded panel fill on hover; scales to 0.97 on press over 150ms with a quick ease-out.
- **Pressed (aria-pressed):** ink fill with newsprint text.

### Toggles
Value toggles (ranges, periods, chart bands) are hairline-bordered boxes, 4px by 11px, 13px 600. Hover darkens the border to ink; on fills with ink and newsprint text. Disabled drops to 40% opacity.

### Chips
Hairline-bordered, 2px corner, 11.5px 600 uppercase with 0.04em tracking. Linked chips darken their border to ink on hover; the on state fills with ink. Flags in tables are the same shape coloured teal, faded ink or claret, with a half-strength border of their own hue.

### Section Tabs
The paper's section names: uppercase grotesk, faded ink, no box, 28px apart over a 1px ink rule. The current section turns ink with a 3px ink underline; hover shows a hairline underline. On narrow screens the row scrolls sideways and fades at the right edge.

### Inputs / Fields
- **Style:** light sheet fill, 1px ink border, 2px corner, joined flush to an ink submit button.
- **Focus:** 2px teal outline inset by 2px.
- **Error:** claret border, claret 12px message below.

### Navigation
The masthead is the paper's nameplate: newsprint ground, a 700 23px serif wordmark, uppercase grotesk links in faded ink that turn ink with a 2px ink underline when current, ruled off from the page by a 4px ink line. Utility buttons (Watchlist, theme) are ink-bordered ghost buttons. Under 600px the links become a sideways-scrolling row and search drops to its own full-width line.

### Tables
Newspaper agate: uppercase 11px label headings over a 1px ink rule, hairlines between rows, no last-row rule, right-aligned numbers. Sortable headings are bare buttons with a small drawn triangle; the sorted heading turns ink. Group rows are uppercase labels on the shaded panel.

### Headline Block (signature)
The stock page opens like a story: a serif display headline stating the expected move, a muted serif dek with the key figures set in ink-bold, a byline (bold ticker, company name, exchange and index chips, industry, and the watchlist button pushed right), then the figures row: four cells (price, close change, expected move, next earnings) under a 1px ink rule, each an uppercase label, a 30px serif figure and a 13px muted note. A live price flashes a teal or claret wash for 0.6s when it ticks.

### Range Strip (signature)
A 16px track under the figures: the 95% band, the 68% band inside it, and a 3px ink mark for the price that slides over 250ms. The 68% ends are labelled above in 12px 600, the 95% ends below in muted 12px.

## Do's and Don'ts

### Do:
- **Do** open every section with a 2px ink rule and a 20px serif title, and page-level breaks with a 4px ink rule.
- **Do** separate rows with 1px hairlines and remove the rule on the last row.
- **Do** fill active and pressed controls with ink and newsprint text; keep teal and claret for direction.
- **Do** pair every rise or fall with the drawn triangle icon, a sign and screen-reader text.
- **Do** draw icons from the shared 12-unit SVG set (1.6 stroke or solid fill, 0.8em, sitting on the baseline).
- **Do** use the light sheet, a 1px ink border and the floating-layer shadow for anything that floats.
- **Do** cap running text at 62ch and deks at 68ch.

### Don't:
- **Don't** box sections as rounded, bordered or shadowed white cards.
- **Don't** introduce a blue or any brand accent for controls; controls are ink.
- **Don't** round corners beyond 2px, or put pill shapes on bars and tracks.
- **Don't** put shadows on anything that lies on the page.
- **Don't** set headlines, deks or the big figures in the grotesk, or tables and controls in the serif.
- **Don't** signal direction with colour alone.
