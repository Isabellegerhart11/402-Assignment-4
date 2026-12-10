# Add a typed, read-only grounded chatbot

## User request

> Begin working on 1. add a typed, read-only chatbot grounded in...

## Implemented scope

- Add a typed assistant to the chart workstation beside the live voice panel.
- Ground each question in recent market observations, completed-candle SMA
  values and crossover state, the current simulated account, recent orders and
  fills, profit or loss, execution assumptions, and an optional selected saved
  decision.
- Keep the backend endpoint read-only with query-only SQLite connections and no
  access to paper-action or automation functions.
- Use the OpenAI Responses API in normal mode and a deterministic controlled
  provider only inside disposable SmokeTest mode.
- Display a browser-local transcript, example questions, provider/model label,
  grounding source, loading state, validation errors, and provider failures.
- Verify that chat leaves cash, positions, orders, fills, P&L, observations,
  and the database file unchanged.
- Extend the full Playwright SmokeTest and project documentation without adding
  or changing a dependency manifest.
