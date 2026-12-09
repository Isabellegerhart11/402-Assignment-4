# Design pipeline

## Planned data flow

```text
Yahoo Finance WebSocket                 Recorded SAMPLE / SQLite replay
          |                                         |
          v                                         v
  FastAPI market adapter --> observation validation/deduplication
                                      |
                                      v
                         SQLite observations and bars
                                      |
                         +------------+-------------+
                         |                          |
                         v                          v
               SMA/crossover logic        FastAPI WebSocket/API
                         |                          |
                         v                          v
             simulated strategy/account --> Vue workstation
                         |                 chart + volume + status
                         v                          |
               backtest and results               v
                         |                 checked user actions
                         +------------+-------------+
                                      |
                                      v
                       OpenAI decision/chat/vision
                                      |
                             validation and policy
                                      |
                                      v
                         simulated action or skip

Vue microphone/speaker <--> FastAPI session setup <--> realtime audio service
```

## File responsibilities

- `backend/`: Python application logic, data adapters, validation, SQLite,
  indicators, simulation, backtesting, AI service boundaries, and FastAPI routes.
- `frontend/`: Vue components, user input, charts, visible source/age/status,
  simulated-account presentation, chat, vision, and audio controls.
- `data/`: recorded or synthetic fixtures that make local verification possible.
- `docs/`: current architecture, verification commands, and observed evidence.
- `prompts/`: numbered major prompts used to direct the coding agent.
- `handoffs/`: session-ending and session-resumption state.

## What exists today

The project structure, startup documentation, and a three-row synthetic OHLCV
CSV fixture exist. FastAPI exposes `GET /api/health` on port 8010. The Vue/Vite
development server runs on port 5175, forwards `/api` to FastAPI, and displays
the returned connection state. Direct, proxied, unavailable-backend, recovery,
production-build, and browser checks have passed. FastAPI also reads the
backend-owned synthetic CSV with Python's built-in `csv` module, validates the
six-field schema and UTC timestamps, converts prices and volume to JSON numbers,
sorts candles chronologically, and serves them through `GET /api/history`. The
Vue chart adapter converts each ISO timestamp to a shared Lightweight Charts
UTC time value for both a candlestick series and a volume histogram in an
aligned lower pane. A crosshair and explicit minute controls update a readable
OHLCV inspector. A bounded backend checker uses `yfinance` 1.8.0's asynchronous
WebSocket client to open a credential-free `AAPL` subscription and report one
message or a timeout. The connection, subscription, and receipt of actual AAPL
price updates have been verified. Received source messages are now wired to a
SQLite recorder at `backend/data/market.db`. Canonical source-payload hashes
identify exact repeats; changed same-time payloads remain distinct, and an
optional `supersedes_id` links only identified corrections while preserving all
earlier values. Database row IDs retain receipt order independently from source
time. A candle former now reads current observations for one ticker, assigns
them to UTC one-minute intervals by source time, orders OHLC values by source
time, derives volume from cumulative session-volume deltas, and reports minute
completion separately from the exact six-field candle. Late observations
recompute the affected minute, and the current-observation view applies only
explicitly linked corrections. Missing baselines and detected session-volume
resets produce unknown volume rather than an invented value. A shared live
market service now opens the existing credential-free Yahoo subscription when
the first Vue WebSocket client connects, persists each observation, recomputes
the selected backend timeframe, and broadcasts the affected six-field candle
with source, feed, completion, coverage, and volume metadata. The browser's
FastAPI-stream state is intentionally independent from upstream-feed state.
A local paper simulator, a read-only historical SMA backtest, and a checked
decision-proposal boundary now exist; none has a brokerage path. The backtest
replays recorded observations in receipt order, makes crossover decisions only
from completed candles, fills at the next completed candle open, and reports
trades, equity, return, realized and unrealized P&L, drawdown, and win rate.
Grounded chart analysis and voice discussion also exist. The history API can derive `1m`, `5m`, `15m`,
`1h`, or `1d` bars from the same one-minute source. It aligns intraday groups
to the 9:30 a.m. Eastern NYSE core-session open, keeps gaps within their
scheduled group, and makes each daily group one trading session. The published
2026–2028 holiday and early-close dates are explicit; `America/New_York`
timezone conversion supplies the correct UTC open across daylight-saving
changes. Returned OHLCV stays in an exact six-field candle, while completion,
coverage, and volume certainty remain separate metadata.

The Vue workstation defaults to `AAPL` one-minute candles and reconnects the
FastAPI WebSocket when the timeframe changes. Both history and streaming use
the same persisted one-minute observations and aggregation functions. A
same-interval message calls Lightweight Charts' update operation for that
timestamp; a new interval appends a new candle. The UI shows symbol, interval,
source, source-observation age, upstream status, backend-stream status, forming
state, and interval coverage. Recorded verification uses a disposable database
and a conspicuous `RECORDED TEST INPUT` label.

Recorded-session replay is a separate read path. `GET /api/replay/options`
describes saved symbol ranges, and `WS /api/replay` reads the selected rows from
SQLite in autoincrementing ID order through a read-only database connection.
Pre-range observations that were available by the first selected receipt supply
the cumulative-volume baseline and SMA warm-up context without becoming replay
events. As each selected row reaches its original receipt position, the replay
reconstructs the current observation set, applies only corrections whose
`supersedes_id` has arrived, and calls the existing one-minute and derived-
timeframe candle functions. The Vue Live/Replay selector disconnects the live
stream before replay, clears the chart, and merges replayed candle timestamps in
place. It displays replay source time, original receipt time, progress, live-
feed-off status, and a clear empty-selection message. Replay never calls the
observation writer.

`backend/market_indicators.py` is the single SMA and crossover calculator for
history, live streaming, and replay. It validates positive whole-number windows
with `short < long`, consumes the already aggregated symbol/interval candles,
and appends closes only when the candle is complete. Every candle receives a
point so warm-up and forming gaps remain explicit. Once both averages exist,
the first unequal pair establishes a side, ties retain that side, and only a
later side change emits a confirmed upward or downward signal. Python compares
the unrounded values. Live and replay subscriptions carry their selected window
lengths and return the complete indicator snapshot after each update, so a late
observation or revision recomputes the affected lines and signals only when that
row is available.

Vue validates the same window relationship before reconnecting, passes the
applied windows to each endpoint, and renders the backend points as two
Lightweight Charts line series. A marker primitive attaches confirmed arrows to
the candlestick series. The chart inspector and accessible crossover summary
show rounded values and signal times, while forming candles remain visibly
unavailable and cannot create a confirmed marker.

The SMA calculation now also participates in a general indicator registry.
Each registered type publishes its completed-candle inputs, validated setting
schema, units, and per-candle output contract. The generic calculator returns
one value or a named warm-up/forming gap for every candle timestamp. `sma` uses
completed closes; `rolling_range` uses completed highs and lows and returns the
window's highest high minus lowest low. Adding another Python type requires a
new registry definition and calculation branch without changing the persistence
or Vue configuration protocol.

Named instances are scoped by symbol and timeframe in SQLite table
`chart_indicator_configurations`; each row owns its indicator type, display
name, and JSON settings. The additive table does not modify the immutable market
observation rows. FastAPI exposes the registry through `GET
/api/indicators/types`, chart configurations through `GET /api/indicators`, and
validated creation through `POST /api/indicators`. History, live, and replay
look up the current chart's configurations and calculate each independently in
Python. Vue creates one line series per saved instance, restores them when the
chart is reopened, and shows each selected-candle value next to OHLCV and SMA
details. Invalid settings never insert a row or replace valid configurations.

The long-only paper ledger stores one simulated account, positions, idempotent
orders, fills, weighted-average cost, and chronological P&L valuations. Manual
actions and any future automation share `execute_paper_action`, but a newly
accepted order does not fill until the next eligible observed price. Cash and
shares are checked again at fill time, and paper account, fill, position, and
P&L updates commit atomically. `hold` and `wait` create no order. All amounts
remain local and simulated.

`backend/decision_api.py` adds a non-executing boundary in front of that ledger.
Snapshot creation is a separate call: it reconstructs only observations and
linked revisions whose backend receipt time is no later than the decision time,
forms the requested completed candle, calculates the two SMAs and crossover,
and reconstructs cash and the symbol position from fills available by then.
The immutable JSON and indexed facts are saved in `decision_snapshots`; missing
candles or SMA warm-up values make the saved snapshot ineligible.

Only a saved eligible snapshot can reach the provider. The OpenAI request uses
`POST /v1/decisions`, JSON input, and one named `paper_action` choice restricted
to `buy`, `sell`, `hold`, `wait`, and `close`. The provider's typed proposal is
not an instruction: Python checks it against the frozen long-only cash,
position, close, and configured order size. `model_decisions` records provider,
model, proposal, confidence, factual backend explanation, and a distinct status
for validated, rejected, timeout, malformed, missing, ineligible, or provider
failure cases. This path never invokes the paper executor, so producing a
decision cannot mutate cash, shares, orders, or fills.

Prompt 10A adds an image-grounded branch to that same boundary. Vue freezes the
selected completed candle and renders a second chart containing no data after
the cutoff. `takeScreenshot(true)` exports that limited chart as a PNG while
the browser retains a preview and immutable metadata. Python rejects malformed
PNGs or any snapshot ID, symbol, timeframe, range, or cutoff mismatch before a
provider call. The live request carries `input_image` and `input_json` in the
same user message and asks three named choices for action, visual crossover,
and evidence sufficiency.

Python still owns the facts: it reloads SMA/crossover and simulated position
from SQLite, validates action semantics, and compares the visual crossover with
its own calculation. A missing answer, unreadable chart, insufficient evidence,
or conflict cannot be automation-eligible. The PNG hash/reference, frozen chart
context, questions, answers, and comparison are saved in
`decision_chart_analyses` under the model decision ID. The route remains
analysis-only and cannot call the paper executor.

Prompt 11 adds a second, independent categorical call after a valid analyst
answer. The analyst and reviewer have separate instructions, request IDs, and
saved outputs, while sharing one immutable snapshot. The reviewer receives the
analyst's actual choice and named answers plus backend facts; chart reviews also
receive the same frozen PNG. Its verdict is limited to accept or a categorized
rejection.

The reviewer cannot override Python. After both calls, Python checks simulated
cash/position semantics and the completed-candle crossover strategy. Any
reviewer rejection or failure, unaffordable action, unsupported strategy, or
failed chart evidence produces an ineligible final check. `decision_reviews`
stores both role/model records and the backend checks under the existing
decision ID. No path in this review flow invokes the paper executor.

## Initial choices

- Primary live symbol and interval: `AAPL`, one-minute candles
- Fixture symbol: `SAMPLE`
- Charting library: TradingView Lightweight Charts 5.3.0
- Starting indicator: SMA(5)/SMA(20) and their crossover. Only completed
  one-minute candles may cause an automated simulated action. A signal calculated
  from the unfinished rightmost candle must be visibly provisional.
- SMA periods count chart bars: SMA(5) on one-minute candles is not the same as
  one aggregated five-minute candle. Changing the chart interval changes the
  amount of time covered by both averages and requires recalculation.
- AI provider: OpenAI. The Decisions API currently supports `gpt-6-luna`, which
  is therefore the implemented typed-decision model; GPT-5.6 Sol is not a
  supported model for that endpoint. OpenAI will also provide live voice;
  vision and realtime audio model identifiers will be selected when those
  integrations are implemented.
- The project will be maintained in GitHub after repository initialization and
  remote configuration are explicitly performed.

