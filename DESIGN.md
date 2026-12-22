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

<!-- impeccable:design-map -->
Name: Expected Move
Colors: primary: engraving-blue #14224F; secondary: forecast-blue #2456E8; tertiary: certificate-violet #6B3FD1; neutral: bond-paper #F2F3EE; direction: rise-green #047048; primary: night-ink #F1F3F6 (+30 more in the sidecar)
Fonts: Bodoni Moda (denomination, display, hero, headline, figure, title, wordmark); Schibsted Grotesk (dek, body, label, table-head, tab)
Spacing: xs 6px, sm 12px, md 24px, lg 36px, panel 24px, cert-x 40px
Radius: inner-rule 2px, surface 4px, control 4px, hairline-control 3px, pill 9999px
North Star: "The Share Certificate"
Rules:
- The Forecast Rule. Forecast blue states the expected move and what is drawn from it, the bands and the price line, and nothing else.
- The Triangle Rule. Green and red are direction only and always travel with a drawn triangle, a sign (+ or minus) and screen-reader text.
- The Night Edition Rule. Night swaps each role for its night token and invents no new roles.
- The Lining Figures Rule. Figures are proportional and lining everywhere (`lining-nums proportional-nums`), including tables and key-value rows.
- The Two Faces Rule. Didone for names and key figures only.
- The Printed Depth Rule. A panel is a frame plus an inner rule 5px inside (`rgba` ink at 16%), never a shadow.
Elevation:
- Pop: 0 8px 24px -8px rgba(20, 34, 79, .22)
- Raise: 0 1px 0 rgba(20, 34, 79, .05)
Don't:
- Don't explain how the site, a chart or a forecast works in running copy.
- Don't write in the first person: no we, us, our or my.
- Don't put a soft shadow on a panel or a control.
- Don't use forecast blue on links, controls or factual series.
- Don't signal direction with colour alone, and don't use green or red for anything but direction.
- Don't use tabular numerals.
- Don't set controls, tables or running text in the didone.
- Don't use a stamp for decoration or without a state to print.
- Don't reach for the category default of soft white cards with a blue accent and a system sans.
- Don't add a second accent: stamp gold is for stamps, amber is for errors.
Do:
- Do frame every panel with a 1px Panel Frame and an inner rule 5px inside; use 4px corners.
- Do set headlines, panel titles and key figures in Bodoni Moda 600 and everything operated in Schibsted Grotesk.
- (+10 more)
Full: .impeccable/design-full.md (read a section when you need its detail)
