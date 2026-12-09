# Build a historical SMA-strategy backtest

## User request

> Can you help me implement a historical SMA-strategy backtest with trades and
> performance summary?

## Implemented scope

- Add a read-only historical backtest for the existing short/long SMA crossover.
- Use recorded SQLite observations in original receipt order.
- Use completed candles only and never act on an unfinished candle.
- Decide on a crossover at candle close and fill at the next completed candle's
  open so each decision uses only information available at that time.
- Simulate a long-only account with whole shares, configurable starting cash,
  and a fixed entry size.
- Show signal and fill times, chronological trades, cash, positions, realized
  and unrealized P&L, ending equity, return, maximum drawdown, round trips,
  wins/losses, win rate, and the completed-candle equity history.
- State execution assumptions and explain what the result establishes and what
  it leaves uncertain.
- Keep the backtest isolated from the persisted paper account and recorded
  observations.
- Add deterministic known-example and batch-versus-incremental verification,
  extend the one-command browser SmokeTest, and document the evidence.
