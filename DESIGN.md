# Design

## Brief
1. A loan officer estimates whether an applicant will repay. Primary action: score an applicant.
2. Tone: data-centric professional. Exact, sober, plain-spoken.
3. Memorable: the decision threshold, a double line on the opening chart, the ROC chart and the score dial.
4. Plain HTML, CSS and JavaScript served by Flask. No build step, no web fonts.
5. Reference: a bank ledger and banknotes. Ruled lines, figures in columns, one ink per note.

## Tokens (web/styles.css)
- Colour: paper #f6f6f4, surface #fff, ink #1b1d21, ink-2 #50545c, muted #666a72,
  control #878b93, error #9c2b25. Light theme only.
- One ink per page, cover and accent: Overview and Score #152340 / #1f4b99, Data #0e3b3c / #17706e,
  Models #34214a / #6a449a, Clients #1f3a22 / #3a6b38. Set by the body class.
- Risk: raised #9a5b00, lowered #1d7a55; on a cover #ffc874 and #8fd9b4. Always said in words too.
- On a cover: white, text at 80% white, opening chart columns #5f79ab and #a9c6ff.
- Type: Sitka Heading for headings and large figures, Segoe UI for the rest.
  Weights 400 and 600. Sizes 12, 14, 16, 20, 28, 36, 48, 64. Tabular figures. The figure in the score dial is fluid, 40 to 64.
- Space: 4px grid (6 between chart columns). Every page opens with a band in its cover colour, the
  first panel lifted 48 over its edge. One page per top-bar link; the current one is underlined.
- Radius: 8 for controls, 12 for panels. One soft shadow, under lifted summaries and the score.
- Score: a dial on the cover colour. The arc sweeps to the chance, the double line crosses it at
  the threshold, the figure sits inside and the verdict is a filled strip under it.
- Motion: one curve (--ease). Band and first panel enter once; other graphics draw when scrolled
  to; figures and the score count up, the arc sweeps, reason bars grow; controls answer hover and
  press. After the opening, only graphics may start hidden, never text. All off with reduced motion.
- Charts answer pointer and keyboard: each set of marks is one tab stop, arrows move along it and
  the words for the mark show below. The ROC chart steps 5 points, Home and End jump.
- Background: engraved rosettes (web/guilloche.svg), the fine lines printed on banknotes and loan
  notes, two in every band and two behind the page, turning once in 90s, faint. White panels sit
  above them. A header button pauses them. The only loop besides loading.
- Page loading: ten rising bars in the middle of the page, the ten ranked groups. Still with reduced motion.
- A page under a top-bar page (Score a whole file) keeps that link underlined.
- Touch targets at least 44px. The exception is the ten columns of the opening chart, which are
  240px tall but narrower, with their figure printed above each.
- Secondary buttons are outlined; delete is the same with error-coloured text, and always asks first.
- The client list is ruled rows that stack below 860px.
- Reasons for a score are ruled rows with a short bar, its length the size of the effect, in the
  risk colours above.
- Up to 560px wide the name scrolls away, leaving one fixed row of links and the pause button.

## Rules
- The double line means the threshold and nothing else.
- Groups ranked by the model are labelled by risk, never "score", which reads as credit score.
- Charts: chosen model in the accent, others grey with different dashes, plus a table of values.
- Text on a chart is at least 11px at 390px wide.
- Copy: sentence case, no full stop on labels and headings, no hype.
- Every state has words: loading, no model, bad input, server unreachable.
