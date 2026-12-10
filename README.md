# Assignment 4 Market Workstation

## Overview

This project is a local AI-assisted market workstation and simulated trading
bot for ETI 402 Assignment 4. It is intended for the student to demonstrate to
the instructor and class. A user should be able to observe live and recorded
market data, interpret candlesticks, volume, and moving-average signals, run a
simulated strategy and backtest, and review checked AI-assisted decisions.

All trading in this project is simulated. No feature may place a real order.

## Goals

- Display Yahoo Finance market observations as candlesticks and volume while
  making source, age, and feed status visible.
- Persist observations in SQLite and replay them when a live feed is unavailable.
- Calculate two simple moving averages and explain completed versus provisional
  crossover signals.
- Track simulated orders, fills, positions, cash, and profit or loss, and
  backtest without look-ahead bias.
- Add checked model decisions, chart-image interpretation, a typed read-only
  workstation chatbot, and a live two-way voice discussion grounded in saved
  simulated activity.
- Keep the system testable from recorded data and explainable from current
  documentation and evidence.

## Planned technology

- Backend: Python 3.14.7, FastAPI, Uvicorn, WebSockets, and SQLite
- Frontend: Vue 3 with Vite
- Interface: Roboto typography with an ivory, very-light baby-blue, and navy
  visual system; green/red remain reserved for market direction and status
  meaning.
- Market data: Yahoo Finance through `yfinance` 1.8.0
- Chart: TradingView Lightweight Charts 5.3.0
- AI provider: OpenAI. The Decisions API currently requires `gpt-6-luna`, so
  that model is used for typed paper-action proposals; the earlier GPT-5.6 Sol
  preference is not a supported Decisions API model. The read-only text
  assistant uses the Responses API with `gpt-6.1-terra` by default, and live
  voice uses `gpt-live-1.1` by default through the browser WebRTC flow.
- Primary live instrument and interval: `AAPL`, one-minute candles
- Confirmed starting strategy: SMA(5)/SMA(20), with automated simulated actions
  based only on completed candles; signals from an unfinished candle are
  provisional.
- Recorded fixture: synthetic symbol `SAMPLE` from `data/sample-candles.csv`
- Source control: [Isabellegerhart11/402-Assignment-4](https://github.com/Isabellegerhart11/402-Assignment-4),
  initialized on `main` at baseline commit `ae54978`.

## Prerequisites found on this computer

- macOS 26.2 (build 25C56)
- Reused Python environment:
  `/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv`
- Python 3.14.7 with FastAPI 0.162.0, Uvicorn 0.54.0, pytest 8.4.2,
  HTTPX 0.28.1, and websockets 17.3 already installed
- Node.js 24.21.0
- npm 11.19.0 and pnpm 11.25.0
- Git 2.50.1

`uv` and Yarn were not found. The backend requirements and frontend manifest are
now recorded in the project; npm created the frontend lockfile. Do not create
another virtual environment by default. Before adding another package or
changing a manifest or lockfile, document its purpose, compatible version,
exact command, installation target, and changed files, then obtain student
approval.

## Current folder map

```text
Assignment 4/
|-- .gitignore
|-- README.md
|-- AGENTS.md
|-- backend/
|   |-- chat_assistant.py
|   |-- data/
|   |   `-- sample-candles.csv
|   |-- decision_api.py
|   |-- indicator_config.py
|   |-- live_market.py
|   |-- main.py
|   |-- market_candles.py
|   |-- market_db.py
|   |-- market_indicators.py
|   |-- market_replay.py
|   |-- market_timeframes.py
|   |-- paper_automation.py
|   |-- paper_trading.py
|   |-- sma_backtest.py
|   |-- voice_session.py
|   |-- requirements.txt
|   `-- scripts/
|       |-- check_yahoo_stream.py
|       |-- verify_chat_assistant.py
|       |-- verify_chart_indicators.py
|       |-- verify_chart_decision.py
|       |-- verify_agent_review.py
|       |-- verify_decision_api.py
|       |-- verify_higher_timeframes.py
|       |-- verify_live_updates.py
|       |-- verify_market_candles.py
|       |-- verify_moving_averages.py
|       |-- verify_market_replay.py
|       |-- verify_observation_recorder.py
|       |-- verify_paper_trading.py
|       |-- verify_profit_and_loss.py
|       |-- verify_reviewed_paper_decision.py
|       |-- verify_sma_backtest.py
|       `-- verify_live_speech.py
|-- frontend/
|   |-- index.html
|   |-- package.json
|   |-- package-lock.json
|   |-- vite.config.js
|   |-- scripts/
|   |   `-- verify-live-speech.mjs
|   `-- src/
|       |-- App.vue
|       |-- components/
|       |   `-- MarketChart.vue
|       |-- main.js
|       `-- voiceConversation.js
|-- data/
|   `-- sample-candles.csv
|-- docs/
|   |-- design-pipeline.md
|   `-- verification.md
|-- prompts/
|   |-- 01-generic-project-startup.md
|   |-- 02-connect-vue-and-fastapi.md
|   |-- 03-load-historical-csv.md
|   |-- 04-integrate-candlestick-chart.md
|   |-- 05-connect-yahoo-finance.md
|   |-- 06-record-observations-in-sqlite.md
|   |-- 07-form-market-candles.md
|   |-- 07a-derive-higher-timeframes.md
|   |-- 08-display-live-updates.md
|   |-- 09-replay-recorded-observations.md
|   |-- 09a-calculate-moving-averages.md
|   |-- 09b-create-chart-indicators.md
|   |-- 09c-build-paper-trading.md
|   |-- 09d-record-profit-and-loss.md
|   |-- 10-add-decision-api.md
|   |-- 10a-ask-about-chart.md
|   |-- 11-add-agent-review.md
|   |-- 12-apply-reviewed-paper-decision.md
|   |-- 13-add-live-speech.md
|   `-- 22-build-sma-backtest.md
`-- handoffs/
    |-- create-handoff.md
    `-- current.md
```

## Install

The reusable Python environment satisfies `backend/requirements.txt`, including
`yfinance==1.8.0`. On a clean checkout, install those requirements into the
intended Python environment with:

```bash
'/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m pip install -r backend/requirements.txt
```

Install the locked frontend dependencies with:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/frontend'
npm install
```

The frontend lockfile includes Vue 3.5.44, Vite 6.4.5, and TradingView
Lightweight Charts 5.3.0.

## Start and stop the local services

The tested ports are 8010 for FastAPI and 5175 for Vite. Ports 8000, 5173, and
5174 were already occupied by unrelated local processes during verification.

Start FastAPI in one terminal:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4'
./scripts/start-live
```

The launcher always sets `MARKET_FEED_MODE=yahoo`, uses the separate ignored
`backend/data/yahoo-live.db`, and inherits the terminal's existing
`OPENAI_API_KEY` without storing it. This overrides an earlier temporary export
of `MARKET_FEED_MODE=off` and ignores a stale generic `MARKET_DATABASE_PATH`,
both of which remain available for replay and controlled checks. Set
`BACKEND_PORT` or the Yahoo-specific `YAHOO_DATABASE_PATH` before the command
only when an intentional live-data override is needed.

Start Vue in a second terminal:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/frontend'
npm run dev
```

Open `http://127.0.0.1:5175/`. The frontend development server forwards
`/api/*` to FastAPI at `http://127.0.0.1:8010`.

Stop each service by pressing `Ctrl+C` in its terminal. These health URLs were
tested directly and through the frontend proxy:

```text
http://127.0.0.1:8010/api/health
http://127.0.0.1:5175/api/health
```

Both return HTTP 200 with `{"status":"ok"}` while FastAPI is running. With
FastAPI stopped, the proxied URL returns HTTP 500; after restart it recovers to
the same HTTP 200 response. Build the frontend with `npm run build` from
`frontend/`. See `docs/verification.md` for complete observations.

FastAPI derives the requested synthetic candle timeframe at:

```text
http://127.0.0.1:8010/api/history?symbol=SAMPLE&timeframe=5m
```

Supported `timeframe` values are `1m`, `5m`, `15m`, `1h`, and `1d`; omitting the
parameter defaults to `1m`. An optional UTC `as_of` value limits replay to
minutes available at that displayed time. The response identifies the requested
symbol, timeframe, and display time, then returns `items`. Each item's nested
`candle` contains exactly `timestamp`, `open`, `high`, `low`, `close`, and
`volume`. Completion, coverage, and volume status stay outside those six fields.

Larger bars are derived from the same one-minute rows on every request. Their
OHLC values use the first open, highest high, lowest low, and last close; their
volume is the sum of available known minute volumes. The NYSE core session
opens at 9:30 a.m. Eastern and normally closes at 4:00 p.m. Eastern. Intraday
groups align to that open, and daily candles use the session open in UTC. The
calendar contains the NYSE-published holidays and early closes for 2026–2028;
`America/New_York` timezone data handles daylight-saving changes. See the
[NYSE trading calendar](https://www.nyse.com/trade/hours-calendars).

The Vue page defaults to live `AAPL` at `1m`. Its selector requests `1m`, `5m`,
`15m`, `1h`, or `1d` history from the same backend aggregation used for live
updates. The chart draws candlesticks and aligned volume bars, updates a forming
interval in place, and appends the next interval. It displays symbol, interval,
source, source-observation age, upstream-feed status, FastAPI-stream status,
completion, and coverage independently.

## Live dashboard stream

Starting FastAPI and Vue with the commands above is sufficient. When the page
opens, Vue connects to:

```text
ws://127.0.0.1:5175/api/stream?symbol=AAPL&timeframe=1m
```

Vite proxies that WebSocket to FastAPI. FastAPI shares one credential-free
Yahoo Finance subscription, stores every received source message before
recomputing candles, and sends a `candle_update` message whose nested `candle`
has the same exact six fields as the CSV. `symbol`, `interval`, `source`,
`feed_status`, source and receipt times, `complete`, `coverage`, and
`volume_status` remain alongside the candle.

The upstream feed and browser-to-FastAPI stream are separate states. A page can
therefore show FastAPI `connected` and Yahoo `disconnected` at the same time.
The repeatable recorded-interface check uses `MARKET_FEED_MODE=recorded-test`
and a disposable `MARKET_DATABASE_PATH`; every such message is labeled
`RECORDED TEST INPUT` and `is_test_data=1`.

## Recorded-session replay

Start FastAPI with the live Yahoo feed explicitly disabled:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/backend'
MARKET_FEED_MODE=off \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/uvicorn' \
  main:app --host 127.0.0.1 --port 8010
```

Start Vue normally, choose `Replay`, select a saved symbol and UTC time range,
then choose a speed and select `Start replay`. The UI labels the chart `Replay`,
shows the current source-observation and original receipt times, and reports
progress through the selected observations. The backend reads SQLite through a
read-only connection and emits rows in original receipt order. It preserves
each source timestamp and applies late arrivals or explicit revisions only when
their stored receipt position is reached. Replay uses the existing one-minute
candle former and higher-timeframe derivation without writing to the recorded
session.

Replay never changes the recorded market observations. It may, however, fill a
pending simulated order in the separate paper-account tables when the next
replayed observation arrives.

`GET /api/replay/options` lists saved symbols, row counts, and source-time
bounds. `WS /api/replay` accepts `symbol`, `start`, `end`, `timeframe`, and
`speed`. An empty range reports `This selection has no recorded observations.`
The default database contains an actual AAPL capture, so no test database is
needed for the required recorded-session comparison.

## Simple moving averages and crossovers

Python calculates the short and long SMA for every symbol and chart interval;
Vue only renders the returned values. The page defaults to the approved
SMA(5)/SMA(20) and lets the user enter two positive whole-number windows. The
short window must be smaller than the long one. The same validated query
parameters are used by history, live WebSocket, and replay WebSocket requests.

Only completed candles enter an average. Each line therefore remains
unavailable during its warm-up and does not extend onto an unfinished candle.
The first full-precision comparison establishes whether the short average is
above or below. A tie retains that last side; only a later side change creates
an upward or downward confirmed crossover. Vue draws both lines, adds arrow
markers to the candlestick series, and lists the marker time and values below
the chart. Display values are rounded to two decimals only after Python has
made the full-precision comparison.

Run the deterministic reference and replay check with a fresh database path:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_moving_averages --database /tmp/sma-reference.db
```

## Historical SMA strategy backtest

The `SMA backtest` page evaluates a long-only crossover strategy against a
selected range of recorded SQLite observations. The user chooses a symbol,
timeframe, UTC bounds, short and long SMA windows, starting cash, and a fixed
whole-share entry size. An upward crossover while flat schedules a buy; a
downward crossover while long schedules a full close. Each decision uses only
the completed candle available at that time, and the simulated fill occurs at
the next completed candle's open. If the range ends before that candle exists,
the final signal is shown as unfilled rather than assigned a guessed price.

The result includes chronological fills, signal and fill times, cash after each
fill, realized and unrealized P&L, ending position, ending equity, total return,
maximum drawdown, round trips, wins, losses, win rate, and a completed-candle
equity history. The page also states what the run establishes and what remains
uncertain. It does not include fees, spread, slippage, taxes, dividends,
interest, borrow costs, fractional shares, or market impact, so it is a
deterministic comparison under those assumptions rather than a prediction of
live performance.

The backtest replays observations in original receipt order and applies a late
revision only when that revision would have been known. It is read-only: it
does not change the recorded observations or the separate persisted paper
account. Run the known-example, completed-candle, batch-versus-incremental,
read-only, and performance-math verifier with a fresh database path:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_sma_backtest --database /tmp/sma-backtest.db
```

## Extensible named chart indicators

`backend/market_indicators.py` contains a registry that describes every Python
indicator's completed-candle inputs, validated settings, units, and per-candle
output. `GET /api/indicators/types` exposes that catalog to Vue. The existing
SMA uses this registry's `sma` calculation, and `rolling_range` demonstrates a
second type: over N completed candles it subtracts the lowest low from the
highest high. Both return one price-unit value or an explicit warm-up/forming
gap at each candle time.

The dashboard lets the user select a type, provide a name, and set a separate
window for each instance. `POST /api/indicators` validates and saves the
configuration; `GET /api/indicators?symbol=...&timeframe=...` restores the
named instances for that chart. A Remove button on both the chart value card
and saved-configuration card calls scoped
`DELETE /api/indicators/{id}?symbol=...&timeframe=...`; the backend refuses to
delete an ID that does not belong to that exact chart. SQLite table
`chart_indicator_configurations` stores the symbol, timeframe, type, name, and
JSON settings without changing any recorded market observation. History, live,
and replay responses calculate every saved instance in Python. Vue renders each
as its own line and shows the selected candle's value and warm-up status.

The selected-candle inspector gives OHLCV its own full-width metric row and the
SMA/signal values a second row. Metric boxes grow vertically and use safe text
wrapping, so multi-digit volumes and longer availability messages remain inside
their borders at workstation widths.

Run the extension and persistence check with two fresh database paths:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_chart_indicators \
  --database /tmp/chart-indicators.db \
  --browser-database /tmp/chart-indicators-browser.db
```

## Local long-only paper trading

The dashboard shows a local simulated account, cash, shares held for the
selected symbol, and persisted order history. It can buy a positive whole
number of shares, sell part of a holding, or close the entire position. `Hold`
keeps the current position and `Wait` stays in cash; neither creates an order.
All paths remain simulated, with no brokerage connection or real-order path.

`POST /api/paper/actions` routes manual actions through
`execute_paper_action()` in `backend/paper_trading.py`, the same Python function
a later decision agent can call. Each order-producing action uses a stable
request ID. Retrying an identical ID returns its existing order and fill;
reusing it for a different request returns a conflict. Invalid quantities and
sales above the current holding are stored as rejected orders with a reason.

The fill rule is: an accepted order stays `pending` until the next eligible
observed price after submission, then fills at that observed price with zero
fees. Replay prices become eligible only when their messages arrive. At fill
time Python rechecks cash and shares. The linked fill, account cash, and
position quantity commit in one SQLite transaction. Account balances use
integer cents, while the exact observed fill price is retained with the linked
market-observation ID and execution time.

The first dashboard access creates the account with $1,000 unless
`PAPER_STARTING_CASH` supplies a different non-negative amount. Existing state
is never reset on restart. Run the deterministic accounting and persistence
check with fresh database paths:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_paper_trading \
  --database /tmp/paper-trading.db \
  --browser-database /tmp/paper-trading-browser.db
```

## Realized and unrealized profit and loss

Every simulated fill adds an immutable P&L history row. While a position is
open, each newly completed candle adds an independent valuation row before any
order using the same arriving observation is filled. Processed candle event
keys and fill IDs are unique, so replaying or retrying an event preserves one
row. Earlier rows remain visible after later valuations and after the position
closes.

Long positions use weighted average purchase cost. A partial sale realizes the
sold quantity times fill price minus average cost, while the unsold shares keep
the same average. Unrealized P&L is the remaining quantity times valuation
price minus average cost; total P&L is cumulative realized plus unrealized.
SQLite stores those monetary results in integer cents and retains the exact
price, symbol, event reference, event time, price source, fill, and triggering
market observation. A completed candle without a usable price creates an
`unavailable` valuation instead of guessing a value.

The Vue paper-account card renders the history as a chronological table with
event, time, price source, price, cash, shares, average cost, realized,
unrealized, and total P&L. Run the deterministic example, weighted-average,
unavailable-price, idempotency, and persistence checks with fresh paths:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_profit_and_loss \
  --database /tmp/profit-and-loss.db \
  --browser-database /tmp/profit-and-loss-browser.db
```

## Checked completed-candle decisions

The dashboard separates an immutable backend snapshot from the model call.
`POST /api/decision-snapshots` saves one completed candle, its two SMA values
and crossover, and the reconstructed simulated cash and position at the
decision time. Receipt-time filtering happens before linked revisions are
resolved, so a historical replay snapshot cannot see a correction that had not
arrived yet. An unavailable candle or SMA is saved as `ineligible` and is never
submitted to the provider.

`POST /api/decisions` accepts a saved `snapshot_id`. Python sends that snapshot
to OpenAI `POST /v1/decisions` as JSON with the named `paper_action` choice:
`buy`, `sell`, `hold`, `wait`, or `close`. The backend checks the returned choice
against long-only cash, position, and configured order-size rules, then builds a
factual explanation. Snapshot, provider/model, proposal, explanation, and
validation status stay in SQLite under separate snapshot and decision IDs.
Timeout, malformed answer, missing input, provider configuration, ineligible
snapshot, backend rejection, and validated proposal are distinct statuses.

This endpoint never calls the paper executor: it records a proposal only.
`PAPER_ORDER_SIZE` sets the positive whole-share decision size and defaults to
`1`. The production provider reads `OPENAI_API_KEY` only from the backend
environment and requires `gpt-6-luna`; no credential is written to code, logs,
SQLite, or browser storage. No new Python dependency was needed because the
provider request uses the standard-library HTTPS client.

Run the fixed-snapshot, future-revision, controlled-provider, failure-status,
FastAPI, persistence, and account-untouched checks with:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4'
PYTHONPATH=backend \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  backend/scripts/verify_decision_api.py
```

For a live model call, export the key only in the backend terminal before
starting FastAPI, save an eligible snapshot in the dashboard, and select
`Request model proposal`:

```bash
export OPENAI_API_KEY="replace-with-your-project-key"
export OPENAI_DECISION_MODEL="gpt-6-luna"
```

The [OpenAI Decisions guide](https://developers.openai.com/api/docs/guides/decisions)
documents the typed choice request and the only currently supported model.

### Ask about a frozen chart

Select any completed candle in the chart and choose `Ask about chart`. Vue
copies only the candles, volume, SMA lines, crossover markers, and configured
indicator lines through that cutoff into an off-screen Lightweight Charts
instance, then uses `takeScreenshot(true)` to produce a PNG. The frozen preview
stays visible with its symbol, interval, range, candle count, and cutoff even if
new live updates arrive.

The same `POST /api/decisions` route accepts that PNG as `chart_image` plus a
matching `chart_context` and saved `snapshot_id`. Python validates the PNG and
requires snapshot ID, symbol, timeframe, and cutoff to match the immutable
SQLite snapshot. The live OpenAI request places the actual
`data:image/png;base64,...` image and snapshot `input_json` in one user message
and asks three named choices: `action`, `crossover`, and `evidence`. Missing
answers, unreadable evidence, and a visual/Python
crossover conflict are ineligible.

SQLite table `decision_chart_analyses` retains the local PNG reference and
hash, chart context, questions, answers, evidence status, and comparison under
the decision ID. `GET /api/decisions/{decision_id}/chart.png` retrieves the
saved capture. This remains an analysis-only path and never invokes the paper
executor.

Run the deterministic PNG, mismatch, named-answer, conflict, persistence, HTTP,
and zero-order checks with:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4'
PYTHONPATH=backend PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  backend/scripts/verify_chart_decision.py
```

The implementation follows the official [OpenAI Decisions create reference](https://developers.openai.com/api/reference/resources/decisions/methods/create)
and [Lightweight Charts screenshot example](https://tradingview.github.io/lightweight-charts/examples/data/screenshot).

### Independent agent review

Every eligible analyst proposal now receives one separate reviewer call through
the same provider client. Both roles receive the exact same immutable snapshot.
The reviewer also receives the analyst's actual action, named answers, and
Python facts; a chart review receives the same frozen PNG. The reviewer returns
one typed `review_verdict`: accept or a categorized rejection for cash, signal,
account state, or insufficient evidence.

Python remains the final authority even when the reviewer accepts. It checks
the simulated cash and position, then applies the completed-candle crossover
strategy: upward supports buy; downward supports sell/close when long or wait
when flat; no crossover supports hold when long or wait when flat. Reviewer
rejection, timeout, malformed output, account failure, strategy failure, and
chart-evidence failure all remain ineligible. This route never calls the paper
executor.

SQLite table `decision_reviews` stores both roles' visible outputs, provider
and model names, the common snapshot ID, reviewer status, account and strategy
checks, and final eligibility under the existing decision ID. The dashboard
shows analyst, reviewer, both Python checks, and the final result separately.

Run the deterministic two-role verification with:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4'
PYTHONPATH=backend PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  backend/scripts/verify_agent_review.py
```

### Reviewed paper automation

`Start paper automation` handles each newly completed candle once. Vue freezes
that exact chart cutoff, submits a fresh PNG, and waits for the separate analyst
and reviewer results. The backend applies only a chart-eligible decision with an
accepted review and a passing Python account/strategy check for the active
account, symbol, and interval. `buy` and `sell` use `PAPER_ORDER_SIZE`, `close`
uses the whole current position, and `hold`/`wait` create no order.

SQLite deduplicates by account, strategy, symbol, interval, and candle even
after restart. Immediately before an automated order fills, the simulator
rechecks decision age, session state, prior handling, cash, and shares. The
fill, resulting balances, P&L row, and decision ID are linked in the same
transaction. The dashboard shows that full trace under its decision ID.
`Stop paper automation` invalidates late model replies and cancels an unfilled
automated order. `Ask about chart` remains analysis-only.

Recorded test input is blocked from the normal account. The deterministic
verifier opts into `PAPER_AUTOMATION_TEST_MODE=1` only for its disposable
database. Run the known-$1,000 balance, duplicate-decision, veto, Stop, and
atomic-link checks with:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_reviewed_paper_decision
```

### Typed read-only workstation assistant

The chart page includes a text assistant beside the chart and voice controls.
Each question receives a fresh bounded context containing recent candles, the
two completed-candle SMA values and last confirmed crossover, the current
simulated account, recent orders and fills, current/recent P&L, execution
assumptions, and the currently selected saved decision when one exists. The
browser retains the visible conversation; the backend does not persist chat
messages.

`POST /api/chat` is physically separated from paper action and automation
functions. Its SQLite connections use read-only/query-only mode, it exposes no
order tool to the model, and its instructions explicitly prohibit placing,
changing, or cancelling even a simulated order. Missing facts are reported as
unavailable instead of guessed. Provider failures return a visible error while
the question remains in the transcript.

The typed assistant uses the existing backend `OPENAI_API_KEY`; no separate key
is required. Its model and timeout can be changed without editing source:

```bash
export OPENAI_CHAT_MODEL="gpt-6.1-terra"
export OPENAI_CHAT_TIMEOUT_SECONDS="30"
```

Run its deterministic grounding, timeout, malformed-output, and database
immutability verification from `backend/`:

```bash
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_chat_assistant
```

The disposable browser SmokeTest sets `CHAT_PROVIDER_MODE=controlled-test`.
That provider is rejected outside `SMOKE_TEST_MODE=1`; normal application mode
uses the live OpenAI Responses API.

### Read-only live voice discussion

Each saved model decision and automation trace can be selected for voice. The
dashboard shows the chosen decision, analyst proposal, reviewer verdict,
Python result, recorded paper outcome, and resulting account before microphone
access is requested. `Start voice` then asks for browser microphone permission
and creates one WebRTC conversation in which a follow-up can refer to the same
selected decision. Incoming speech plays through the page's audio control, the
microphone badge shows whether capture is active, and `End voice` closes the
session and stops every microphone track.

FastAPI opens SQLite in read-only/query-only mode for the selected record. It
sends the decision summary and the browser SDP offer to OpenAI
`POST /v1/live/sessions`, then returns only the WebRTC answer to Vue. The live
instructions prohibit trading, prohibit invented fills, and require the voice
assistant to name missing evidence instead of guessing. The API key remains in
the backend process and is never sent to the browser.

Use the same project API key already used by the decision endpoints. Export it
in the terminal that starts Uvicorn; no new key is required. The live model can
be changed explicitly, but otherwise defaults to `gpt-live-1.1`:

```bash
export OPENAI_API_KEY="replace-with-your-project-key"
export OPENAI_LIVE_MODEL="gpt-live-1.1"
```

Open `http://127.0.0.1:5175/`, select a saved decision, choose `Start voice`,
and allow microphone access. Localhost is required for this implementation and
is also a browser-secure context for microphone permission. The OpenAI project
behind the key must have access to GPT-Live. A denied permission, failed
provider exchange, disconnect, and End all run the same microphone cleanup.

Run the deterministic SQLite/provider and browser connection-state checks with:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_live_speech

cd '../frontend'
node scripts/verify-live-speech.mjs
```

The provider SDP exchange, microphone stream, and connection failure are mocked
in those repeatable checks. The instructor's required audible microphone and
speaker result must be recorded separately in `docs/verification.md` after a
person speaks both listed questions and compares the replies with the visible
SQLite-backed summary.

## One-command offline workstation SmokeTest

Run the complete browser and SQLite check from the project root:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4'
./scripts/smoke-test
```

The command chooses unused localhost ports, creates a new temporary SQLite
database with $1,000 simulated cash and zero fees, starts FastAPI and Vue,
opens a real Chromium-family browser, and runs the recorded-chart, model-boundary,
typed-chat, reviewed-paper-automation, and SQLite checks. Yahoo, OpenAI, and
voice are not contacted. It closes its browser and both services on success or
failure and returns a nonzero status for any missing expected result. Set
`SMOKE_KEEP_ARTIFACTS=1` only when a passing run's temporary evidence should be
retained.

The smoke-only control routes exist only while `SMOKE_TEST_MODE=1`; normal
application mode returns HTTP 404 for them. `.github/workflows/smoke-test.yml`
runs the same command for every GitHub push with offline fixtures and CI
Chromium. Live Yahoo, live OpenAI image decisions, and live two-way voice remain
separate checks in `docs/verification.md`.

## Yahoo Finance bounded check

Run the credential-free `AAPL` WebSocket check from `backend/`:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/backend'
'/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.check_yahoo_stream --symbol AAPL --timeout 20 \
  --database data/market.db
```

The checker reports whether the WebSocket opened and whether a price message was
received. For a received update it records ticker, price, raw and UTC source
time, detected epoch unit, backend receipt time, exchange, market-hours code,
`day_volume`, and `last_size`. Values at or above `10^12` are interpreted as
milliseconds since the Unix epoch; smaller epoch values are interpreted as
seconds. For an equity, `day_volume` represents cumulative shares traded during
the current trading day, while `last_size` is the size of the last reported
trade/update when provided.

The 2026-12-02 check opened and subscribed without receiving a message. A new
check during regular trading on 2026-12-03 received and stored a real `AAPL`
update: source time `18:00:07Z`, price 345.52, cumulative day volume 17,544,122,
and a milliseconds-since-epoch source timestamp. The dashboard then continued
receiving live observations. The first historical attempt exposed a missing
macOS Python CA path; the checker and live service explicitly use certifi's
trusted CA bundle while keeping certificate verification enabled.

## SQLite observation database

The local database path is:

```text
/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/backend/data/market.db
```

Initialize or reopen it idempotently from `backend/`:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/backend'
'/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m market_db init --database data/market.db
```

The database and its SQLite sidecar files are ignored by Git. Each stored row
retains the canonical source message, ticker, raw and UTC source time, source
time unit, backend receipt time, price and available volume fields. The
autoincrementing `id` preserves receipt order even when source times arrive late.

An exact repeat has the same ticker, source time, and SHA-256 hash of the
canonical source payload. It does not create another observation row; instead,
the original row's `duplicate_count` and `last_repeat_receipt_time` are updated.
Readers therefore count that row once. A changed payload at the same source time
gets a new row. If the feed explicitly identifies it as a correction, the new
row links to the earlier one through `supersedes_id`, while the earlier values
remain stored. Without that evidence both rows remain independent. The
`current_market_observations` view omits only rows explicitly superseded and
keeps ambiguous same-time messages.

Run the repeatable disposable-database verification with a new path:

```bash
'/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_observation_recorder --database /tmp/observations.db
```

The verification script labels every constructed message as test data. Use a
fresh disposable path each run.

## Forming one-minute candles

`backend/market_candles.py` forms candles for one ticker from the current,
non-superseded SQLite observations. It assigns an observation to the UTC minute
that begins at the observation's source time and orders prices by source time,
not receipt order. The first, maximum, minimum, and last ordered prices become
open, high, low, and close. Each candle dictionary contains exactly
`timestamp`, `open`, `high`, `low`, `close`, and `volume`; whether its minute has
ended is returned separately as `complete`.

Minute volume is the final cumulative session volume in the minute minus the
latest cumulative volume before the minute. It is `null` with an explanatory
`volume_status` when that baseline is unavailable, a required cumulative value
is missing, or the running session total resets. A late observation causes the
affected candle to be recomputed in source-time order. An explicitly linked
correction replaces its superseded value through the database's current view;
the earlier row remains stored for traceability. Unmarked same-time values stay
independent because the source has not identified a correction.

Run the deterministic verification from `backend/` with a fresh disposable
database path:

```bash
'/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_market_candles --database /tmp/candles.db
```

Inspect formed candles from an existing database with:

```bash
'/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m market_candles --database data/market.db --ticker AAPL \
  --as-of 2026-12-02T23:59:59Z
```

The default database now contains 64 real `AAPL` observations from the
2026-12-03 live dashboard check and no test rows. See `docs/verification.md` for
the live trace and the separate disposable constructed-data results.

## Data note

The supplied CSV contains three one-minute synthetic OHLCV rows and no market
symbol. It is treated as `SAMPLE`, not as evidence of live Yahoo Finance data.
An identical backend-owned copy at `backend/data/sample-candles.csv` is the
current source for `/api/history`; SHA-256 comparison verifies both copies are
identical. It is suitable for parsing and API checks but too short for the
confirmed SMA strategy. At least 20 completed bars initialize both averages,
and at least 21 are needed to compare consecutive valid states and confirm the
first crossover.

