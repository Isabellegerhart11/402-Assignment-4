# Correct live-chart status explanations

Review the highlighted live Yahoo chart states and correct misleading display
behavior without inventing market data:

- Explain SMA warm-up instead of showing a generic unavailable value.
- Explain why the first cumulative-volume candle has no derived minute volume.
- Distinguish “waiting for both SMAs” and “no new crossover.”
- Keep the microphone off until a saved decision is selected and the user
  explicitly starts voice, but make that prerequisite visible.
- Prevent low-valued non-price indicators such as rolling range from flattening
  the candlestick price scale.

Preserve the instructor candle and volume rules, Yahoo-only production data,
read-only voice boundary, simulated trading, and existing SmokeTest.
