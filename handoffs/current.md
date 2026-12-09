# Current handoff

Date: 2026-12-09

## Current state

The Vue dashboard defaults to live `AAPL` one-minute candles and offers `1m`,
`5m`, `15m`, `1h`, and `1d`. FastAPI exposes health, multi-timeframe history,
and `/api/stream`; Vite proxies both HTTP and WebSocket `/api` traffic. One
shared credential-free yfinance upstream stores every observation before using
the same backend aggregation for history and streaming. Vue updates a forming
candle in place and appends the next interval while independently displaying
source-observation age, Yahoo feed state, FastAPI stream state, completion, and
coverage. A real AAPL update arrived and the browser trace passed. The default
database contains 64 real observations and zero test rows. Both local services
are stopped. A read-only `/api/replay` WebSocket now replays a selected saved
symbol and time range in original receipt order with Yahoo explicitly off. The
Vue Live/Replay selector shows the replay source time, receipt time, progress,
and empty-range message. Repeating the actual 18:01 AAPL range produced the
same C=345.53 and V=22,389 while the database stayed at 64 rows. A backend
candle former groups one ticker's current
observations into UTC one-minute OHLCV candles using source-time order and
reports completion separately. Its deterministic constructed-data verification
passed for minute completion, late arrival, identified correction, unknown
baseline, and cumulative-volume reset. The project is still not a Git
repository. Larger timeframe verification passed for session-open alignment,
gaps, revisions, replay availability, known and unknown volume, DST, and the
2026 NYSE early close. Python now calculates validated short/long SMAs from
completed candles for history, live, and replay. Vue defaults to SMA(5)/SMA(20),
accepts any positive whole-number pair with short below long, draws both lines,
and marks confirmed full-precision side changes. The seven-close SMA(2)/SMA(3)
reference matched all warm-ups, ties, values, and signals both all at once and
incrementally. Browser verification showed the upward 16/13 marker and downward
4/9 marker while the trailing forming candle produced no signal. A general
Python indicator registry now documents type inputs, validated settings, units,
and value-or-gap output. Named per-symbol/timeframe instances persist in SQLite
without changing market observations. SMA reuses the registry; rolling range is
the first extension. Browser verification created Range 2 and Range 3, showed 5
and 6 at the third fixture candle, restored both after refresh, and rejected a
zero window without losing either valid configuration.
The dashboard now also exposes a local long-only paper account with $1,000
default starting cash, whole-share buy and partial-sell controls, close, hold,
wait, cash, holdings, and persisted order history. One reusable Python executor
backs the FastAPI action route. Stable request IDs make retries idempotent;
accepted orders wait for the next arriving live or replay observation, and a
single SQLite transaction links each fill while updating cash and shares.
Browser verification produced $600/4 shares at $100, $710/3 at $110, and
$1,025/0 at $105, rejected a sale from the empty account, and retained exactly
three fills after FastAPI restarted. The default database has the additive
paper schema but no default account or order activity yet, and still contains
64 real observations with zero test rows.
Each simulated fill now records a chronological P&L row using weighted average
purchase cost. A newly completed candle records a separate valuation before an
order using that same arriving observation fills. Rows retain cash, shares,
average cost, cumulative realized, unrealized, total P&L, event time, price
source, fill, and market-observation links. Processed event keys make replay
idempotent, and unusable prices are explicitly unavailable. The Vue table and
direct SQLite query matched the required five rows through $25 final realized
P&L, including after FastAPI restarted. The default database has the additive
P&L schema with zero P&L rows and still contains 64 real observations with no
test rows.
FastAPI now also freezes completed-candle decision snapshots independently from
model calls. Each snapshot records symbol/timeframe, candle close, two SMAs,
crossover, simulated cash/position, configured order size, receipt-time
observation boundary, data label, and eligibility. Replay snapshots resolve
only revisions received by the decision time. `POST /api/decisions` sends an
eligible JSON snapshot to OpenAI's Decisions API as a named `paper_action`
choice and accepts only buy, sell, hold, wait, or close. Python validates the
proposal against frozen long-only rules, builds a factual explanation, and
saves the provider/model/proposal/status without calling the paper executor. A
controlled browser run visibly saved an eligible recorded-test snapshot,
proposed BUY, validated it, and left cash at $1,000 with zero orders and fills.
OpenAI currently requires `gpt-6-luna` for this endpoint. A live Decisions API
call then evaluated the same `RECORDED TEST INPUT`, proposed WAIT with 0.93
confidence, and passed backend validation. The returned decision exactly
matched its SQLite row; cash remained $1,000 with zero orders and fills. The
credential stayed only in the student's backend Terminal environment.
The chart now has an `Ask about chart` workflow. It freezes the selected
completed-candle range, exports a chart-only PNG, shows the frozen preview, and
sends the PNG plus matching snapshot through the existing decision route. The
backend validates image/snapshot identity, asks three named action/crossover/
evidence questions, compares the visual crossover with Python/SQLite, and saves
the PNG reference/hash and answers under the decision ID. A recorded upward
crossover browser run showed BUY/UPWARD/SUFFICIENT, exact PNG hash equality,
and zero orders. Unreadable, insufficient, malformed, bad-image, mismatched,
and conflicting cases all passed. A separate live OpenAI image request returned
BUY/0.91, UPWARD/0.95, and INSUFFICIENT/0.60. Python also calculated upward,
but the insufficient-evidence answer correctly made the result
`chart_ineligible` and not automation-eligible. The live row and PNG hash
matched read-back; orders and fills remained zero.
Prompt 11 adds a separate reviewer model call after the analyst. Both roles use
one immutable snapshot; chart reviews also reuse the same PNG and analyst named
answers. The reviewer returns a typed categorical verdict, but Python still
enforces cash, position, completed-candle crossover strategy, and chart evidence.
The dashboard shows both roles and the final checks. Fixed accepted, rejected,
unaffordable-accepted, timeout, and chart cases passed with one call per role.
The recorded browser showed Analyst BUY, Reviewer ACCEPT, both checks passing,
and zero orders/fills. A separate live two-call example returned analyst
BUY/0.68, UPWARD/0.95, and INSUFFICIENT/0.60; the reviewer returned
REJECT_INSUFFICIENT_EVIDENCE/0.30. Python's cash and strategy checks passed,
but the reviewer rejection correctly made the result ineligible. SQLite,
FastAPI read-back, and the PNG hash matched; orders and fills remained zero.
Prompt 13 adds a read-only GPT-Live voice discussion for one selected saved
decision. Vue shows the analyst, reviewer, Python result, recorded paper
outcome, resulting account, microphone state, incoming audio, transcript, and
Start/End controls. FastAPI opens the selected SQLite record query-only and
exchanges the browser SDP at `/v1/live/sessions`; the API key never enters the
browser. Deterministic filled and analysis-only summaries, mocked provider
exchange, successful WebRTC setup, denied microphone, failed connection, End
cleanup, production build, Prompt 11/12 regressions, and browser no-key state
all passed.
The first real voice startup then reached OpenAI but returned HTTP 400. The
backend had stripped the browser SDP before forwarding it, unlike the provider
guide's byte-for-byte exchange. The backend now preserves the exact SDP,
including its terminating CRLF, and safely surfaces a bounded provider error
message if another rejection occurs. Backend, mocked WebRTC cleanup, syntax,
and production-build checks passed; Uvicorn still needs a restart and the live
voice attempt must be repeated.
The corrected live session subsequently connected. For decision
`decision_10c5f8c3ded4439f8562198435b6a78e`, the first required spoken answer
accurately reported analyst BUY, reviewer rejection for insufficient evidence,
the matching upward crossover, final ineligibility, analysis-only status, and
no paper execution. The second spoken answer also matched SQLite: no linked
execution meant no simulated-account change. Only End voice and microphone
release confirmation remained at that point. The session was then ended; a
browser audit showed Microphone inactive, the released status, Start enabled,
End disabled, paused audio, no attached media stream, and no tracks. Prompt 13
is fully verified and complete.

A historical SMA strategy backtest is now available as a third hash-addressable
page. It replays recorded SQLite observations in original receipt order, uses
only completed candles for SMA crossover decisions, and fills on the next
completed candle's open. The read-only run reports chronological trades,
realized and unrealized P&L, ending equity, return, maximum drawdown, round
trips, win rate, and an equity history without changing the persisted paper
account. The constructed SMA(2)/SMA(3) verifier matched batch and incremental
results and ended at $1,030 from $1,000 with 3.00% return, $30 realized P&L,
and 6.00% maximum drawdown. The full browser SmokeTest passed with three fills,
$1,075 ending equity, 7.50% return, one unfilled final signal, and the separate
paper account unchanged at $1,025 cash and zero shares.

## Files created

- `README.md`
- `.gitignore`
- `backend/decision_api.py`
- `backend/indicator_config.py`
- `backend/main.py`
- `backend/live_market.py`
- `backend/market_candles.py`
- `backend/market_db.py`
- `backend/market_indicators.py`
- `backend/market_replay.py`
- `backend/market_timeframes.py`
- `backend/paper_trading.py`
- `backend/sma_backtest.py`
- `backend/voice_session.py`
- `backend/requirements.txt`
- `backend/data/sample-candles.csv`
- `backend/scripts/check_yahoo_stream.py`
- `backend/scripts/verify_chart_indicators.py`
- `backend/scripts/verify_chart_decision.py`
- `backend/scripts/verify_agent_review.py`
- `backend/scripts/verify_decision_api.py`
- `backend/scripts/verify_higher_timeframes.py`
- `backend/scripts/verify_live_updates.py`
- `backend/scripts/verify_market_candles.py`
- `backend/scripts/verify_moving_averages.py`
- `backend/scripts/verify_market_replay.py`
- `backend/scripts/verify_observation_recorder.py`
- `backend/scripts/verify_paper_trading.py`
- `backend/scripts/verify_profit_and_loss.py`
- `backend/scripts/verify_sma_backtest.py`
- `backend/scripts/verify_live_speech.py`
- `frontend/index.html`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/vite.config.js`
- `frontend/src/App.vue`
- `frontend/src/components/MarketChart.vue`
- `frontend/src/main.js`
- `frontend/src/voiceConversation.js`
- `frontend/scripts/verify-live-speech.mjs`
- `docs/design-pipeline.md`
- `docs/verification.md`
- `prompts/02-connect-vue-and-fastapi.md`
- `prompts/03-load-historical-csv.md`
- `prompts/04-integrate-candlestick-chart.md`
- `prompts/05-connect-yahoo-finance.md`
- `prompts/06-record-observations-in-sqlite.md`
- `prompts/07-form-market-candles.md`
- `prompts/07a-derive-higher-timeframes.md`
- `prompts/08-display-live-updates.md`
- `prompts/09-replay-recorded-observations.md`
- `prompts/09a-calculate-moving-averages.md`
- `prompts/09b-create-chart-indicators.md`
- `prompts/09c-build-paper-trading.md`
- `prompts/09d-record-profit-and-loss.md`
- `prompts/10-add-decision-api.md`
- `prompts/10a-ask-about-chart.md`
- `prompts/11-add-agent-review.md`
- `prompts/12-apply-reviewed-paper-decision.md`
- `prompts/13-add-live-speech.md`
- `prompts/22-build-sma-backtest.md`
- `handoffs/current.md`

The startup prompt and sample candle fixture remain unchanged.

## Checks performed

- Verified the FastAPI application imports in the reused Python environment.
- Verified the exact top-level npm dependencies and zero reported vulnerabilities.
- Passed the Vite production build.
- Passed direct and proxied HTTP 200 health checks with identical JSON.
- Stopped FastAPI and observed HTTP 500 through the frontend proxy.
- Restarted FastAPI and confirmed both endpoints recovered to HTTP 200.
- In a browser, observed `Connected` with `{"status":"ok"}` and confirmed the
  `Check again` operation preserves the visible result.
- Stopped both Assignment 4 services.
- Verified the CSV loader returns exactly six fields in chronological order.
- Matched all six values of the required 14:31 candle.
- Received HTTP 200 with the three-row JSON array from `/api/history` and
  observed the same response in a browser.
- Verified the backend fixture and Prompt 3 copies by SHA-256.
- Installed and resolved `lightweight-charts@5.3.0`; npm reported zero
  vulnerabilities.
- Passed the production build with the chart adapter.
- Observed three separate one-minute candles with aligned volume bars.
- Selected 14:31 UTC and matched close 101.00 and volume 850 shares, along with
  the remaining source fields.
- Verified the TradingView attribution and documentation links.
- Verified the Prompt 4 copy by SHA-256 and stopped both services.
- Installed and imported `yfinance==1.8.0` in the reused Python environment.
- Recorded the initial TLS CA-path failure and corrected it by using certifi's
  trusted bundle without disabling certificate verification.
- Opened and subscribed to the credential-free Yahoo Finance `AAPL` stream.
- Recorded that no message arrived within 20 seconds; ticker payload fields,
  source time, and volume remain unverified from a live observation.
- Verified the bounded script syntax, time-unit conversion branches, and Prompt
  5 copy.
- Initialized the ignored default SQLite database at `backend/data/market.db`.
- Verified exact-repeat detection, ambiguous same-time retention, linked revision
  preservation, and late-arrival receipt ordering with constructed test data.
- Closed and reopened the disposable database, then read the same four rows from
  a separate Python process.
- Confirmed the live receiver reports the configured database path; its earlier
  two-second pre-Prompt-8 check received no message, before live rows were added.
- Verified the Prompt 6 copy by SHA-256.
- Formed the required 15:00 UTC candle as O=100, H=103, L=100, C=101,
  V=11 both before and after minute completion.
- Delivered the 15:00:20 observation late and confirmed source-time
  recomputation restores the same final candle.
- Applied an identified correction and confirmed the current candle changes
  while the superseded observation remains stored.
- Confirmed unavailable cumulative-volume baselines and detected session-total
  resets return unknown volume rather than a guessed value.
- Parsed both new Python modules, checked disposable SQLite integrity and 20
  retained test rows, and confirmed that the then-empty default AAPL database
  returned no candles before Prompt 8.
- Verified the Prompt 7 copy by SHA-256.
- Derived and matched the required 14:30 five-minute candle: O=100, H=105,
  L=99, C=104, V=3550, with three of five minutes covered.
- Verified the history endpoint defaults to `1m` and returns HTTP 200 for
  `1m`, `5m`, `15m`, `1h`, and `1d` while retaining the request timeframe.
- Confirmed a 14:35 minute starts a second five-minute group but remains in the
  same daily session; the next session starts a second daily candle.
- Confirmed replay excludes future revisions, then replaces a minute once its
  revision is available without increasing coverage count.
- Distinguished unknown volume from a known zero and kept both separate from
  incomplete coverage.
- Verified the 2026 DST UTC-open shift and the 210-minute November 27 NYSE
  early-close session.
- Recorded the restricted-context Vite `EPERM`, reran with normal project write
  permission, and passed the 19-module production build.
- Passed the browser SmokeTest through Vite and FastAPI; selecting 14:31 UTC
  showed O=102, H=104, L=100, C=101, and V=850 through the new response shape.
- Verified valid Python syntax, stopped both temporary services, and matched
  the Prompt 7A copy by SHA-256.
- Received a real AAPL Yahoo message at source time 18:00:07 UTC and stored
  price 345.52 with cumulative day volume 17,544,122.
- Traced stored row 24 to the browser at 18:01:10 UTC: O=345.49, H=345.55,
  L=345.48, C=345.55, V=3,636, still forming.
- Verified live one-minute updates, the next interval, and selector changes to
  five minutes and daily through the actual FastAPI WebSocket.
- Verified labeled recorded same-interval and next-interval updates in a
  disposable database, then observed Yahoo `Disconnected` while FastAPI stayed
  `connected` in the browser.
- Passed the production build, deterministic live-update verifier, SQLite
  integrity check, Prompt 8 hash comparison, and final port shutdown checks.
- Replayed the actual AAPL `18:01:00Z`–`18:01:48Z` range twice with Yahoo off;
  both runs ended at C=345.53 and V=22,389 with 50/50 observations.
- Confirmed the replay is read-only by comparing the stored count of 64 before
  and after both browser runs.
- Verified the exact empty-range message and constructed late-arrival/revision
  visibility in a separate test database.
- Passed the Prompt 9 hash comparison, production build, backend checks, browser
  SmokeTest, and final port shutdown checks.
- Matched the seven-close SMA(2)/SMA(3) hand calculation all at once and at each
  incremental replay step, including unavailable warm-up values and retained
  sides across ties.
- Confirmed that forming candles do not enter an SMA or create a marker, and
  that comparisons use full precision before two-decimal display rounding.
- Verified future linked revisions do not affect earlier replay states, then
  recompute values and signal timing when their receipt step is reached.
- In the browser, rejected invalid 3/3 windows and inspected the two visual
  crossover markers: upward at 14:34 (16/13) and downward at 14:36 (4/9).
- Passed the Prompt 9A hash comparison, production build, replay/live/timeframe
  regressions, browser SmokeTest, and final port shutdown checks.
- Verified the indicator registry publishes SMA and rolling-range inputs,
  positive-integer settings, price units, and value-or-warm-up output.
- Matched Range 2 values `unavailable, 6, 5` and Range 3 values
  `unavailable, unavailable, 6` on the three-candle fixture.
- Persisted Range 2/window 2 and Range 3/window 3 independently, reopened both
  from SQLite after a browser refresh, and confirmed the market row count did
  not change.
- Rejected a zero window in Python, FastAPI, and Vue while retaining both valid
  configurations; passed the dynamic-line browser SmokeTest and regressions.
- Applied the additive default-database schema with 64 real observations, zero
  test rows, zero saved default indicators, and `PRAGMA integrity_check=ok`.
- Passed the Prompt 9B hash comparison, production build, and final port checks.
- Verified hold and wait return without creating an order.
- Verified accepted buy, sell, and close orders remain pending until the next
  eligible observation, then link their fill to the exact observation.
- Matched the required browser sequence: $600/4 shares after buying 4 at $100,
  $710/3 after selling 1 at $110, and $1,025/0 after closing 3 at $105.
- Retried the buy request ID and confirmed it returned the existing order and
  fill without adding a duplicate.
- Rejected a zero quantity and a one-share sale from an empty account with
  persisted reasons and no fill.
- Proved fill-time rechecks on an isolated account: the second of two $800 buys
  was rejected after cash fell to $200, and the second of two 8-share sales was
  rejected after the holding fell to zero.
- Compared the Vue account with SQLite, restarted FastAPI, and confirmed the
  same $1,025 balance, zero-share position, four orders, and exactly three fills.
- Applied the additive paper schema to the default database without changing
  its 64 real observations or adding test rows, accounts, orders, or fills.
- Passed the Prompt 9C hash comparison, production build, paper-trading
  verifier, existing regressions, integrity checks, and final port checks.
- Matched all five required cash, share, realized, unrealized, and total P&L
  rows in both Vue and a direct SQLite query.
- Verified completed-candle valuations are recorded before a fill using the
  same arriving observation, with earlier rows retained after later prices and
  close.
- Reprocessed the same completed-candle event and retained one row.
- Verified weighted average cost: two shares at $100 plus two at $120 kept a
  $110 basis; selling one at $130 realized $20 while the remaining unrealized
  P&L was $60.
- Stored an explicit unavailable valuation when an open position had no usable
  price.
- Restarted FastAPI and confirmed the same five-row P&L table and SQLite values.
- Added the empty P&L schema to the default database while preserving its 64
  real observations and zero test rows.
- Passed the Prompt 9D hash comparison, production build, accounting verifier,
  paper/live/SMA/timeframe regressions, integrity checks, and port shutdown.
- Verified an immutable fixed decision snapshot, receipt-time visibility of a
  future linked revision, controlled valid and invalid actions, timeout,
  malformed answer, missing input, FastAPI persistence, and zero paper-account
  side effects.
- In the browser, saved an eligible recorded-test snapshot with close 90,
  SMA(5) 105.4, and SMA(20) 109.6; received a clearly labeled controlled BUY
  proposal and validated it while retaining zero orders and fills.
- Applied the additive decision schema to the default database without changing
  its 64 real observations or adding test, snapshot, decision, or order rows.
- Passed all existing deterministic regressions, the final 19-module production
  build, Prompt 10 hash comparison, SQLite checks, and final port shutdown.
- Completed one live OpenAI `gpt-6-luna` decision request against the explicitly
  labeled recorded-test snapshot; the returned WAIT/0.93 result matched SQLite
  and left the paper account unchanged.
- Passed Prompt 10A deterministic PNG/named-answer/conflict checks and the
  production build.
- In a real browser, froze the recorded 14:30–14:51 chart, displayed
  BUY/UPWARD/SUFFICIENT, matched visual upward to Python upward, saved a
  2356×1040 PNG with exact SQLite/filesystem SHA-256 equality, and retained zero
  paper orders.
- Completed the separate live Prompt 10A image request. OpenAI returned
  BUY/0.91, UPWARD/0.95, and INSUFFICIENT/0.60; Python matched the crossover,
  marked the result chart-ineligible, and retained zero orders and fills.
- Passed Prompt 11 fixed accepted, reviewer-rejected, unaffordable-accepted,
  reviewer-timeout, same-chart, persistence, and zero-side-effect checks.
- Browser SmokeTest visibly separated Analyst BUY from Reviewer ACCEPT and
  matched the saved account, strategy, final eligibility, PNG hash, and zero
  order/fill counts.
- Verified the historical SMA backtest against a known two-trade example,
  matched batch and incremental receipt-order calculations, ignored an
  unfinished candle, and preserved the observation count and paper account.
- Passed the updated one-command browser SmokeTest with three backtest fills,
  $1,075 ending equity, 7.50% return, an unfilled final signal, and SQLite
  integrity `ok`.
- Completed the live Prompt 11 two-call example. The analyst returned
  BUY/UPWARD/INSUFFICIENT; the reviewer rejected insufficient evidence; Python
  recorded both outputs and retained zero orders and fills.

The initial default ports were already occupied; existing listeners were
preserved and the project was configured for ports 8010 and 5175 instead.
Detailed commands and results are in `docs/verification.md`.

## Outstanding questions and permissions

- Obtain explicit approval before initializing Git, creating or selecting the
  GitHub repository, committing, or pushing.
- Obtain approval for each future dependency change after presenting its exact
  purpose, version, command, target, and affected files.

## Next task

Use the next approved prompt to build on the verified live multi-timeframe and
checked-decision dashboard. Keep real SQLite observations for traceability and
use only explicitly labeled disposable data for deterministic interface checks.

