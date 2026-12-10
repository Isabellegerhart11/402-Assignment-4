# Organize the Watchlist agents dashboard

## User request

Make the Watchlist agents page closely match the supplied reference: a clean
monitor control panel, a scanner watchlist on the left, the chart assessment
directly beside it, and a general activity log across the bottom.

## Implemented layout

- Added a compact monitor card with separate paper-order and agent-review
  controls plus cash, shares, fills, and source status.
- Added the five-column scanner table from the reference: Ticker, Close 1,
  Close 2, Change, and Scanner.
- The selected ticker uses the two latest completed candle closes. Additional
  configured watchlist tickers remain explicitly marked `Not loaded` and
  `Missing`; the interface does not invent prices.
- Added the adjacent chart-assessment card with action, confidence, validation,
  crossover, frozen chart evidence, reviewer result, Python check, and voice
  handoff.
- Added a full-width activity log combining automation, decisions, reviewer and
  Python results, chart evidence, and recent paper-account events.
- Moved the previous verbose account and decision records into a collapsed
  details section so all prior evidence remains available without dominating
  the page.

## Verification plan

- Assert the five scanner column labels and five visible ticker rows.
- Assert the scanner and assessment share one row, with the activity log below.
- Capture and visually inspect the populated dashboard.
- Run the production build and full isolated workstation SmokeTest.
