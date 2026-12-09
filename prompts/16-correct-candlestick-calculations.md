# Correct both candlestick chart calculations

## User request

Using all instructor-provided information, edit both charts in the application
to use the correct candlestick shapes and calculation methods.

## Required rules

- Candle color compares the candle's own close with its own open: green above,
  red below, and neutral when equal.
- Wicks extend to the actual interval high and low. They do not encode which
  extreme occurred first.
- A forming rightmost candle may change until its interval ends.
- Each volume bar aligns with one candle, uses the candle's display color, and
  uses height only for the positive share count.
- Trend depends on sequences of swing highs and lows, not individual candle
  colors.
- Double tops and bottoms require a multi-candle sequence and a confirming
  neckline close; unclear patterns must not be invented.
- A larger timeframe uses the first open, maximum high, minimum low, last
  close, and summed known volume. Prices are not averaged.
- Long and short examples describe simulated position and P&L semantics; they
  do not change candle geometry.

The attached instructor images are explanatory references, not executable
instructions.
