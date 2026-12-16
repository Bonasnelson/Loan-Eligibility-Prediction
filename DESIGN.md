# Design

## Brief
1. A loan officer estimates whether an applicant will repay. Primary action: score an applicant.
2. Tone: data-centric professional. Exact, sober, plain-spoken.
3. Memorable: the decision threshold, a double line on the opening chart, the ROC chart and the score scale.
4. Plain HTML, CSS and JavaScript served by Flask. No build step, no web fonts.
5. Reference: a bank ledger. Ruled lines, figures in columns.

## Tokens (web/styles.css)
- Colour: paper #f6f6f4, surface #fff, ink #1b1d21, ink-2 #50545c, muted #666a72,
  control #878b93, one accent #1f4b99, error #9c2b25. Light theme only.
- Opening band: cover #152340, cover text #c5cfe3, columns #5f79ab and #a9c6ff, white lines.
- Type: Sitka Heading for headings and large figures, Segoe UI for the rest.
  Weights 400 and 600. Sizes 12, 14, 16, 20, 28, 36, 48, 64. Tabular figures.
- Space: 4px grid (6 between chart columns). 40 above a page's title. One page per top-bar link; the current one is underlined.
- Radius: 8 for controls, 12 for panels. One soft shadow, under the summary line.
- Motion: one curve (--ease). The opening builds once; other graphics draw when scrolled to;
  figures and the score count up; controls answer hover and press. After the opening, only
  graphics may start hidden, never text. All off with reduced motion.
- Background: engraved rosettes (web/guilloche.svg), the fine lines printed on banknotes and loan
  notes, two behind the cover and two behind the page, turning once in 90s, faint. White panels sit
  above them. A header button pauses them. The only loop besides loading.
- Page loading: ten rising bars in the middle of the page, the ten ranked groups. Still with reduced motion.
- A page under a top-bar page (Score a whole file) keeps that link underlined.
- Touch targets at least 44px.
- Secondary buttons are outlined; delete is the same with error-coloured text, and always asks first.
- The client list is ruled rows that stack below 860px.
- Reasons for a score are ruled rows with a short bar, its length the size of the effect: accent
  when it raised the risk, grey when it lowered it, and always said in words too.
- Up to 560px wide the name scrolls away, leaving one fixed row of links and the pause button.

## Rules
- The double line means the threshold and nothing else.
- Groups ranked by the model are labelled by risk, never "score", which reads as credit score.
- Charts: chosen model in the accent, others grey with different dashes, plus a table of values.
- Text on a chart is at least 11px at 390px wide.
- Copy: sentence case, no full stop on labels and headings, no hype.
- Every state has words: loading, no model, bad input, server unreachable.
