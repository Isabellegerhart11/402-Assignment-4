# Fix metric sizing and allow indicator removal

## User request

> The metrics do not fit inside the boxes. Fix dimensions so all characters fit
> inside the boxes.

> I want to be able to remove an indicator.

## Implemented scope

- Give the selected-candle metrics full-width rows so OHLCV, SMA values, and
  signal text have sufficient width.
- Let metric cards grow vertically and safely wrap long values without clipping.
- Add Remove controls to the chart's configured-indicator cards and the saved
  indicator configuration cards.
- Delete only an indicator whose ID, symbol, and timeframe match the request.
- Remove the indicator immediately from the chart and show success or failure
  feedback.
- Verify wrong-chart deletion, repeated deletion, persisted removal, metric-box
  containment, the production build, and the complete browser SmokeTest.
