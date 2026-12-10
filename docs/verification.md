# Verification log

## 2026-12-01 — project startup

| Check | Expected | Observed | Status |
|---|---|---|---|
| `sw_vers` | Identify the operating system | macOS 26.2, build 25C56 | Pass |
| `python3 --version` | Identify the active system Python | Python 3.14.7 | Pass |
| `'/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' --version` | Confirm the previous assignment environment is reusable | Python 3.14.7 | Pass |
| Reused environment: `python -m pip list --format=freeze` | Inventory existing Python packages without changing them | FastAPI 0.162.0, Uvicorn 0.54.0, pytest 8.4.2, HTTPX 0.28.1, websockets 17.3, and supporting packages are installed | Pass |
| `node --version` | Find Node.js | v24.21.0 | Pass |
| `npm --version` | Find npm | 11.19.0 | Pass |
| `pnpm --version` | Find pnpm | 11.25.0 | Pass |
| `uv --version` | Determine whether uv is available | Command not found | Not available |
| `yarn --version` | Determine whether Yarn is available | Command not found | Not available |
| `git --version` | Find Git | 2.50.1 (Apple Git-155) | Pass |
| Search the requested parent for dependency files and lockfiles | Identify existing project dependency state | No dependency manifest or lockfile found | Pass |
| `git -C '/Users/isabellegerhart/ETI 402 Assignments' rev-parse --show-toplevel` | Determine whether the destination inherits a Git repository | Parent is not a Git repository | Pass |
| Inspect `data/sample-candles.csv` | Confirm usable OHLCV fixture content | Header plus three one-minute UTC OHLCV rows; no symbol column | Pass |
| SHA-256 compare of the startup prompt source and project copy | Copied file is byte-for-byte identical | Both hashes are `30d53901b02f2bb246043441da6c3b2aacfe9161b3482b21cc078bdf8b6eb239` | Pass |
| SHA-256 compare of the candle CSV source and project copy | Copied file is byte-for-byte identical | Both hashes are `331afdd6729190444595cb8df1a02d3c213e16fc7521400797a110503df2dfa8` | Pass |
| `find . -print` from the project root | Show the created folder tree | All documented files and directories are present | Pass |
| `git status --short` from the project root | Inspect Git state | Command reports that the new project is not a Git repository | Expected; initialization requires approval |

The pip inventory emitted a cache warning because the cache directory was not
writable in the restricted environment. The package inventory still completed;
no installation or environment change occurred.

## 2026-12-01 — approved indicator decision

The student approved `AAPL` one-minute candles with SMA(5)/SMA(20). This choice
matches the instructor's candle activity: interpret OHLCV per interval, keep the
rightmost unfinished candle provisional, and do not confuse a five-period SMA
with one aggregated five-minute candle. Automated simulated decisions will use
completed candles only. A deterministic indicator fixture must contain at least
21 completed candles to establish both valid averages on consecutive bars and
test the first confirmed crossover.

## 2026-12-02 — Vue–FastAPI connection

Approved dependency changes:

- Reused FastAPI 0.162.0 and Uvicorn 0.54.0 from the existing Assignment 3
  Python environment and recorded them in `backend/requirements.txt`.
- Installed Vue 3.5.44, Vite 6.4.5, and `@vitejs/plugin-vue` 5.2.4 with npm.
  npm created `frontend/package-lock.json`, installed 35 packages, and reported
  zero vulnerabilities. npm deferred install scripts for esbuild and fsevents;
  no approval was needed because the production build passed without them.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Import `app` with the reused Python executable | FastAPI application imports in the intended environment | Printed `Assignment 4 Market Workstation` | Pass |
| `npm ls --depth=0` | Show the approved direct frontend dependencies | Vue 3.5.44, Vite 6.4.5, and plugin-vue 5.2.4 | Pass |
| `npm run build` | Produce a deployable frontend bundle | Vite transformed 11 modules and completed in 340 ms | Pass |
| Start on ports 8000 and 5173 | Start the initial local services | Both ports were already occupied by unrelated Python and Node processes | Expected failure; preserved existing processes |
| Start Vite on port 5174 | Find a free alternate frontend port | Port 5174 was also occupied | Expected failure; selected 5175 |
| Start FastAPI on `127.0.0.1:8010` and Vite on `127.0.0.1:5175` | Both services start without disturbing existing listeners | Both services started; Vite proxy targeted port 8010 | Pass |
| Sandboxed curl to both services | Reach the services | HTTP 000 because the sandbox could not reach the separately approved local execution context | Environment-bound failure; reran in matching context |
| `GET http://127.0.0.1:8010/api/health` | Direct backend response is HTTP 200 and `{"status":"ok"}` | HTTP 200 and `{"status":"ok"}` | Pass |
| `GET http://127.0.0.1:5175/api/health` | Frontend proxy returns the same response | HTTP 200 and `{"status":"ok"}` | Pass |
| Stop FastAPI, then repeat the proxied request | Prove the frontend response depends on FastAPI | HTTP 500 with the backend stopped | Pass |
| Restart FastAPI and repeat both requests | Direct and proxied routes recover | Both returned HTTP 200 and `{"status":"ok"}` | Pass |
| Browser SmokeTest at `http://127.0.0.1:5175/` | UI visibly reports the backend response and refresh works | UI showed `Connected` and `{"status":"ok"}`; selecting `Check again` preserved the connected result | Pass |
| Stop both services with `Ctrl+C` | Leave no Assignment 4 development service running | FastAPI shut down cleanly; Vite stopped after logging the expected backend-unavailable proxy event | Pass |
| SHA-256 compare of Prompt 2 source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `395c990c25f9d1383a3f9b53da66b23e9acde55572d261c7137fcac6519aca97` | Pass |
| Check listeners on ports 8010 and 5175 after shutdown | Neither Assignment 4 service remains running | No listener was found on either port | Pass |

The tested start and stop commands are recorded in `README.md`. Prompt 2 is
saved at `prompts/02-connect-vue-and-fastapi.md`.

## 2026-12-02 — historical CSV endpoint

No dependency or manifest change was required. `backend/main.py` uses Python's
built-in `csv` module and a backend-owned copy of the supplied fixture.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Call `load_history()` in the reused Python environment | Read three rows, retain exactly six fields, convert values to numeric types, and sort by timestamp | Three ordered rows returned; all rows had exactly the required fields | Pass |
| Compare the `2026-11-09T14:31:00Z` row | `open=102`, `high=104`, `low=100`, `close=101`, `volume=850` | `open=102.0`, `high=104.0`, `low=100.0`, `close=101.0`, `volume=850` | Pass |
| `GET http://127.0.0.1:8010/api/history` | HTTP 200 with the ordered three-row JSON array | HTTP 200; returned all three rows in source timestamp order | Pass |
| Open `/api/history` in a browser | Browser visibly shows the same JSON response | All three rows were visible with the required second row | Pass |
| SHA-256 compare of root and backend candle fixtures | Backend copy is byte-for-byte identical to the supplied fixture | Both hashes are `331afdd6729190444595cb8df1a02d3c213e16fc7521400797a110503df2dfa8` | Pass |
| SHA-256 compare of Prompt 3 source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `39f4fde5f46922ed1f3fe842468b352d27a90234d6fc51916baa88ebcf63c14d` | Pass |
| Stop FastAPI and inspect port 8010 | No Assignment 4 backend remains running | No listener was found | Pass |

FastAPI logged an expected `404 Not Found` for the browser's automatic
`/favicon.ico` request; this does not affect `/api/history`.

## 2026-12-02 — candlestick and volume chart

The student approved `lightweight-charts@5.3.0`. The exact package was installed
in `frontend/`; npm updated `package.json` and `package-lock.json`, added two
packages, audited 37 packages, and reported zero vulnerabilities.

| Check | Expected | Observed | Status |
|---|---|---|---|
| `npm ls lightweight-charts --depth=0` | Resolve the approved chart package | `lightweight-charts@5.3.0` | Pass |
| `npm run build` | Compile the chart adapter and production frontend | Vite transformed 19 modules and built successfully in 514 ms | Pass |
| Open `http://127.0.0.1:5175/` with both services running | Display the synthetic one-minute market view | Browser showed API connected, SAMPLE, one-minute interval, UTC, and recorded CSV source | Pass |
| Inspect the chart and volume pane | Each timestamp has a distinct candle and aligned volume bar | Three separate adjacent candles and three aligned volume bars were visible at 14:30, 14:31, and 14:32 | Pass |
| Select `14:31 UTC` | Inspector matches the source row | November 9, 2026 at 14:31:00 UTC; open 102.00, high 104.00, low 100.00, close 101.00, volume 850 shares | Pass |
| Inspect attribution | TradingView attribution notice and links are available | Built-in TradingView logo plus explicit TradingView Lightweight Charts and documentation links were visible | Pass |
| SHA-256 compare of Prompt 4 source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `5dcfff06bb165b7ee439c0efbef1b7346703536f143d481d63779d8a61361b1c` | Pass |
| Stop both services and inspect ports 8010 and 5175 | No Assignment 4 service remains running | No listener was found on either port | Pass |

The chart uses the same integer UTC timestamp for both the candlestick and volume
series. The accessible minute controls supplement canvas crosshair inspection
and make the exact verification values repeatable.

## 2026-12-02 — Yahoo Finance WebSocket check

The student approved `yfinance==1.8.0` for the reused Python 3.14 environment.
The package-index dry run resolved compatible macOS/Python 3.14 wheels. Installing
`backend/requirements.txt` added yfinance and its required packages without
changing FastAPI or Uvicorn.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Import yfinance in the reused interpreter | Import succeeds and both WebSocket clients are available | yfinance 1.8.0; `WebSocket=True`; `AsyncWebSocket=True` | Pass |
| First bounded `AAPL` subscription | Open TLS WebSocket with certificate verification | `SSLCertVerificationError`; the python.org macOS framework had no default CA file | Failed; corrected safely |
| Configure `SSL_CERT_FILE` with the installed certifi bundle | Keep TLS verification enabled with a trusted CA file | Connection and credential-free `AAPL` subscription opened | Pass |
| Wait up to 20 seconds for one `AAPL` message | Receive ticker, price, source time, receipt time, and volume fields, or report timeout | Connection opened; no message arrived before timeout | Receipt unverified |
| Decode source timestamp units | Report milliseconds or seconds since Unix epoch from the received magnitude | Both conversion paths passed deterministic checks; no live source timestamp was received | Logic passed; live unit unverified |
| Identify volume fields | `day_volume` is cumulative current-day shares for an equity; `last_size` is the latest reported trade/update size when supplied | No live message was received, so neither field value was observed | Semantics documented; values unverified |
| Compile the bounded checker | Script has valid Python syntax | Sandboxed compile could not create `scripts/__pycache__`; rerun in the approved write context passed | Pass after environment correction |
| SHA-256 compare of Prompt 5 source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `3524ffcdecf3c5516684b1e75c86f972b1fff6da42ef6f7fe1a58e244df4654e` | Pass |

Command executed at approximately `2026-12-02T23:43:34Z`:

```bash
'/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  scripts/check_yahoo_stream.py --symbol AAPL --timeout 20
```

Observed result:

```json
{"event":"subscription_opened","ticker":"AAPL","connection_opened":true,"credentials_used":false}
{"event":"receipt_timeout","ticker":"AAPL","connection_opened":true,"timeout_seconds":20.0,"receipt_verified":false}
```

The connection evidence establishes transport and subscription only. It does
not establish current price availability, source time, latency, or volume.

## 2026-12-02 — SQLite observation recorder

No dependency change was required; the recorder uses Python's built-in
`sqlite3`, `json`, and `hashlib` modules. The live Yahoo handler now records a
received source message before reporting it.

Default database initialization command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
'/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m market_db init --database data/market.db
```

Observed default path:

```text
/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend/data/market.db
```

| Check | Expected | Observed | Status |
|---|---|---|---|
| Initialize the default database | Create the schema idempotently without credentials | `market_observations` table and `current_market_observations` view exist; row count is 0 | Pass |
| Record one constructed observation twice | Store one row and recognize the second message as an exact repeat | Both writes returned row ID 1; row 1 has `duplicate_count=1` and the second receipt time | Pass |
| Send an unmarked changed payload at the same source time | Retain it as a distinct observation because correction status is unknown | Stored row ID 2 with price 101.25 alongside row 1 | Pass |
| Send an identified revision | Preserve the earlier value and link the new value to it | Stored row ID 3 with price 101.50 and `supersedes_id=2`; row 2 remains stored | Pass |
| Read current observations | Avoid counting exact repeats or explicitly superseded rows as current | View returned row IDs 1, 3, and 4; exact repeat created no row and row 2 was explicitly superseded | Pass |
| Send a late observation | Preserve both its earlier source time and later receipt order | Source time 18:29 UTC was stored as row ID 4 after the 18:30 messages | Pass |
| Close and reopen the database in the verifier | Records persist across recorder restart | Four rows before and after reopen were identical | Pass |
| Read the same database from a separate Python process | Records persist across backend process restart | Separate `python -m market_db list` returned the same four full rows | Pass |
| Run the live receiver against the default database for two seconds | Connection uses the configured database and stores any received message | Subscription opened and reported the default database path; no message arrived, so the default row count remained 0 | Connection pass; receipt unverified |
| SHA-256 compare of Prompt 6 source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `bea20de08404ea0be47e8d2d3d65553b16e14deb3d9cbfc32a06dd1750b46353` | Pass |

The final disposable database was:

```text
/private/var/folders/lq/wcq9s_7j7nzc4k6zvq2bzl0r0000gn/T/tmp.WpTCY6qRqv/observations.db
```

All four constructed messages included an explicit `CONSTRUCTED TEST DATA`
label and `is_test_data=1`. A reader avoids counting the exact repeat twice
because only one row exists for its source-payload hash. It can use
`current_market_observations` to exclude explicitly superseded values while
retaining distinct same-time messages whose correction relationship is unknown.

## 2026-12-02 — one-minute candle formation

No dependency change was required; the candle former uses Python's built-in
date/time, JSON, SQLite, and collection modules. Every constructed source
message is labeled test data and is written to a disposable database.

Aggregation rules:

- Filter current observations to one ticker and require a UTC source time.
- Floor source time to the start of its UTC minute for `timestamp`.
- Order prices by source time, using row ID only as a deterministic tie-breaker.
- Set open, high, low, and close from that source-time order.
- Return exactly `timestamp`, `open`, `high`, `low`, `close`, and `volume` in
  the candle; report `complete` separately by comparing `as_of` with the next
  minute boundary.
- Compute volume as the last cumulative session total in the minute minus the
  latest total before it. Report unknown volume when the baseline is absent, a
  cumulative value is missing, or the session total decreases.
- Recompute a minute when an observation arrives late. Read the database's
  current view so an explicitly identified correction replaces the superseded
  value without deleting history; keep unmarked same-time observations because
  their correction relationship is unknown.

Verification command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
'/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_market_candles \
  --database /private/var/folders/lq/wcq9s_7j7nzc4k6zvq2bzl0r0000gn/T/tmp.R3w2AMZpf6/candles.db
```

The required 15:00 UTC input has a cumulative-volume baseline of 1000 at
14:59:59, followed by prices 100, 103, and 101 with final cumulative volume
1011. The expected candle was therefore:

```json
{"timestamp":"2026-11-09T15:00:00Z","open":100.0,"high":103.0,"low":100.0,"close":101.0,"volume":11}
```

| Check | Expected | Observed | Status |
|---|---|---|---|
| Evaluate at 15:00:55 UTC | Required six candle values; minute not ended | Exact expected candle; `complete=false`; volume status `known` | Pass |
| Evaluate at 15:01:00 UTC | Same values; minute ended | Exact expected candle; `complete=true`; volume status `known` | Pass |
| Omit 15:00:20 initially | High reflects only values received so far | O=100, H=101, L=100, C=101, V=11 | Pass |
| Deliver 15:00:20 observation late | Recompute by source time and restore final values | Exact expected candle with H=103 and V=11 | Pass |
| Explicitly correct the middle price | Use replacement without deleting prior row | Candle recomputed with H=104; earlier observation remains stored | Pass |
| Form a minute without a prior cumulative baseline | Do not invent volume | `volume=null`; status says baseline unavailable | Pass |
| Decrease the cumulative session total | Treat volume delta as unknowable after reset | `volume=null`; status identifies session-volume reset | Pass |
| Read the initialized default AAPL database | No candle without live observations | CLI returned `[]` | Pass |
| Parse both new Python modules | Valid Python syntax | `syntax ok` | Pass |
| Check the disposable database | Healthy database with constructed evidence | `PRAGMA integrity_check` returned `ok`; 20 rows retained | Pass |
| SHA-256 compare Prompt 7 source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `7a8871fe4229f5f1eeb956ff57bdaa6515d3ae0287ccce0b61d90beb128e07e8` | Pass |

The disposable verification database is:

```text
/private/var/folders/lq/wcq9s_7j7nzc4k6zvq2bzl0r0000gn/T/tmp.R3w2AMZpf6/candles.db
```

## 2026-12-03 — higher-timeframe derivation

No dependency or manifest changed. `backend/market_timeframes.py` uses Python's
built-in date/time and `zoneinfo` modules. Its regular-session schedule uses the
NYSE-published holidays and early closes for 2026–2028; the source calendar is
<https://www.nyse.com/trade/hours-calendars>. Intraday groups align to the
9:30 a.m. Eastern session open, and daylight-saving changes are converted with
`America/New_York` rather than a fixed UTC offset.

Verification command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_higher_timeframes
```

The endpoint request keeps `symbol` and `timeframe` in the query, for example:

```text
GET /api/history?symbol=SAMPLE&timeframe=5m
```

The response keeps each exact six-field candle under `candle`; `complete`,
`coverage`, and `volume_status` are sibling metadata. The optional `as_of`
query limits replay to one-minute entries whose availability time is not later
than the display time. A later available entry at the same minute timestamp
replaces the earlier revision in the calculation.

Required expected candle:

```json
{"timestamp":"2026-11-09T14:30:00Z","open":100.0,"high":105.0,"low":99.0,"close":104.0,"volume":3550}
```

| Check | Expected | Observed | Status |
|---|---|---|---|
| Derive five minutes from the three supplied rows | Exact required OHLCV at 14:30 UTC | Exact expected candle; known volume 3550 | Pass |
| Report five-minute coverage at displayed time 14:33 UTC | Three of five minutes; interval not ended | `observed_minutes=3`, `expected_minutes=5`, `missing_minutes=2`, `coverage.status=incomplete`, `complete=false` | Pass |
| Derive 15-minute, hourly, and daily bars | Same available OHLCV, with interval-specific coverage | Expected minutes were 15, 60, and 390; all retained the exact six candle fields | Pass |
| Add a minute at 14:35 UTC | Start a second five-minute group in the same session | Starts were 14:30 and 14:35; first group complete and second provisional at 14:36 | Pass |
| Aggregate the 14:35 minute daily | A gap does not split one trading session | November 9 remained one daily candle with four observed of 390 scheduled minutes | Pass |
| Add 14:30 UTC from November 10 | Start a new daily candle | Daily starts were November 9 at 14:30 UTC and November 10 at 14:30 UTC | Pass |
| Supply a revision available at 14:34 | Exclude it at 14:33, then replace the same minute at 14:34 | High changed from 105 to 110, volume from 3550 to 3600, and observed-minute count remained 3 | Pass |
| Include an unknown minute volume | Aggregate volume is explicitly unknown | `volume=null` with an `unknown` volume status | Pass |
| Include a known zero-volume minute | Preserve zero separately from coverage | `volume=0` with `known` status while coverage remained `incomplete` | Pass |
| Check UTC opens around the 2026 fall time change | Follow Eastern time rather than a fixed UTC offset | October 30 opened 13:30 UTC; November 2 opened 14:30 UTC | Pass |
| Check the 2026 day after Thanksgiving | Close at the published 1:00 p.m. Eastern early close | November 27 closed 18:00 UTC with 210 scheduled minutes | Pass |
| Call real HTTP route for `1m`, `5m`, `15m`, `1h`, and `1d` | HTTP 200 with requested timeframe retained | All five requests returned HTTP 200 and the requested timeframe | Pass |
| Build the updated Vue client in the restricted context | Compile the new response adapter | Vite could not write `node_modules/.vite-temp` and returned `EPERM` | Environment-bound failure |
| Rerun the unchanged Vue build with normal project write permission | Production build succeeds | Vite transformed 19 modules and built in 514 ms | Pass after permission correction |
| Parse the three changed Python files | Valid Python syntax | `syntax ok` | Pass |
| Browser SmokeTest through Vite and FastAPI | Default one-minute chart remains usable after the response-envelope change | UI showed API connected and all three candle controls; selecting 14:31 UTC showed O=102, H=104, L=100, C=101, V=850 | Pass |
| Stop both temporary services | No Assignment 4 listener remains on ports 8010 or 5175 | No listener found on either port | Pass |
| SHA-256 compare Prompt 7A source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `6f13a50a7dc53f7f51548a5db7f23905fff6969a71a64f4cf54b218c2a1613c2` | Pass |

## 2026-12-03 — live dashboard updates

No dependency or manifest change was required. FastAPI/Uvicorn already provide
the downstream WebSocket, yfinance 1.8.0 provides the credential-free upstream
subscription, and Vite already supports WebSocket proxying. `ws: true` was
enabled on the existing `/api` proxy.

The path traced before editing was:

```text
yfinance AsyncWebSocket message
  -> ObservationRecorder.record(...)
  -> SQLite current_market_observations
  -> form_one_minute_candles(...)
  -> derive_timeframe_candles(...)
  -> FastAPI /api/stream candle_update
  -> Vue merge by candle timestamp
  -> Lightweight Charts series.update(...)
```

Deterministic command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_live_updates \
  --database /private/var/folders/lq/wcq9s_7j7nzc4k6zvq2bzl0r0000gn/T/tmp.TtJHp2iDiE/live.db
```

| Check | Expected | Observed | Status |
|---|---|---|---|
| Receive an actual Yahoo update during the regular session | Credential-free source message is stored | At 13:00 ET, AAPL source `18:00:07Z`, price 345.52, cumulative volume 17,544,122, last size 40, exchange NMS, and millisecond epoch time were stored as row 1 | Pass |
| Open the real dashboard at one minute | Show live symbol, interval, source, age, feed, and forming state | UI showed AAPL, 1 minute, Yahoo Finance live, two-second age, upstream `Live`, FastAPI stream `connected`, and a forming 18:00 candle | Pass |
| Trace the first stored observation to the screen | Source time and price match | Row 1 source `18:00:07Z` and price 345.52 appeared in the 18:00 candle as O=H=L=C=345.52; volume was correctly unknown because no prior-minute baseline existed | Pass |
| Trace a later exact browser state to storage | Reproduce visible OHLCV from rows available at that receipt time | At `as_of=18:01:10Z`, last visible row was ID 24: source `18:01:09Z`, receipt `18:01:09.687350Z`, price 345.55, cumulative volume 17,567,977. The derived/browser candle was O=345.49, H=345.55, L=345.48, C=345.55, V=3,636 | Pass |
| Begin the next live interval | Append a new candle instead of replacing 18:00 | Browser added the 18:01 control and selected a forming 18:01 candle with known volume | Pass |
| Switch to five minutes | Reload and stream the matching backend aggregation | UI showed `AAPL · 5 minutes · UTC`, forming status, and coverage 2/5 minutes | Pass |
| Switch to daily | Include daily among supported live selections | UI showed `AAPL · Daily · UTC`, session-open timestamp 14:30 UTC, forming status, and coverage 2/390 minutes | Pass |
| Deterministic same-interval replay | Update the same six-field candle in place | Labeled 14:30 test candle finished at O=100, H=103, L=100, C=101, V=11 | Pass |
| Deterministic next-interval replay | Add a new candle | Labeled 14:31 candle appeared at O=H=L=C=102, V=4 and remained forming | Pass |
| Deterministic five-minute replay | Use the same backend aggregation | Labeled 5-minute candle was O=100, H=103, L=100, C=102, V=15 | Pass |
| Disconnect recorded upstream while browser remains open | Feed changes independently from downstream WebSocket | UI showed upstream `Disconnected` while FastAPI stream remained `connected`; source stayed `Recorded test input` | Pass |
| Keep constructed input out of the live database | Test records are isolated and labeled | Disposable database retained five rows with `is_test_data=1`; default database integrity was `ok` with 64 rows and `SUM(is_test_data)=0` | Pass |
| Production build | Compile selector, status display, and live chart updates | Vite transformed 19 modules and built successfully in 579 ms | Pass |
| Parse changed Python modules | Valid Python syntax | `syntax ok` | Pass |
| Stop both local services | No Assignment 4 listeners remain | No listener on ports 8010 or 5175 | Pass |
| SHA-256 compare Prompt 8 source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `5bd9ba79d08bfd0aa385150f3ede6bcc6b2d07dd2a7af95af7952611ba9e5278` | Pass |

The real-live requirement is complete, not pending. The recorded mode was used
only to make the upstream-disconnect state deterministic and was conspicuously
labeled in the interface and isolated database.

## 2026-12-03 — recorded SQLite session replay

No dependency or manifest changed. The actual default database supplied the
required capture: 64 AAPL observations, zero test rows, with source times from
`18:00:07Z` through `18:01:48Z`. FastAPI was started with
`MARKET_FEED_MODE=off`, so Yahoo did not open during replay.

Deterministic command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_market_replay \
  --database data/market.db \
  --constructed-database /tmp/constructed-replay.db
```

For the selected actual range `18:01:00Z`–`18:01:48Z`, the final cumulative
volume was 17,586,730 and the preceding baseline was 17,564,341. SQLite
therefore gives interval volume 22,389. The replayed forming one-minute candle
was O=345.49, H=345.55, L=345.44, C=345.53, V=22,389.

| Check | Expected | Observed | Status |
|---|---|---|---|
| List actual saved replay options | AAPL capture is available without test substitution | AAPL reported 64 observations and the expected source-time bounds | Pass |
| Replay selected actual range in receipt order | 50 updates ending at source `18:01:48Z` | Completed at 50/50 and preserved original receipt time | Pass |
| Compare SQLite close and volume with chart | C=345.53 and V=22,389 | Browser Replay inspector showed C=345.53 and 22,389 shares | Pass |
| Keep the live feed disconnected | Replay does not open Yahoo | UI showed `Live Feed Off — Replay` | Pass |
| Repeat the identical selection | Same messages and candle result | Automated messages were identical; browser showed the same OHLCV | Pass |
| Compare stored count before and after both browser runs | Replay remains read-only at 64 rows | Counts were 64, 64, and 64 | Pass |
| Select an empty range | Explain that no rows exist | UI showed `This selection has no recorded observations.` | Pass |
| Construct late arrival and linked revision separately | Make both changes visible at their receipt positions | High progressed 100, 101, 103, then 104; five source rows remained stored | Pass |
| Production build | Compile Live/Replay controls and chart labels | Vite transformed 19 modules and built successfully in 591 ms | Pass |
| Import changed backend modules with feed off | Valid Python and no Yahoo connection | Import and syntax checks passed | Pass |
| Stop both temporary services | No Assignment 4 listeners remain | No listener on ports 8010 or 5175 | Pass |
| SHA-256 compare Prompt 9 source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `7e4cea78498d47ffccdee90dabcf6e1b22a19176dd2d0a65a1345d7d0e747c68` | Pass |

The constructed late-arrival and revision check uses a clearly labeled separate
database only to exercise cases not present in the actual capture. No required
check remains dependent on a future live capture.

## 2026-12-03 — SMA calculation and crossover display

No dependency or manifest changed. Python's built-in `math.fsum` performs the
rolling sums, and the installed Lightweight Charts 5.3.0 package already
provides line series and series markers. SMA(5)/SMA(20) remains the default;
the deterministic reference uses SMA(2)/SMA(3).

Deterministic command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_moving_averages \
  --database /private/tmp/assignment4-sma-final.xTng2r/sma.db \
  --browser-database /private/tmp/assignment4-sma-final.xTng2r/browser.db
```

Checked reference values:

| Completed candle | Close | SMA(2) | SMA(3) | Retained side | Signal |
|---:|---:|---:|---:|---|---|
| 1 | 13 | unavailable | unavailable | none | none |
| 2 | 10 | 11.5 | unavailable | none | none |
| 3 | 7 | 8.5 | 10 | below | none; first comparable pair |
| 4 | 13 | 10 | 10 | below | none; tie retains below |
| 5 | 19 | 16 | 13 | above | upward |
| 6 | 7 | 13 | 13 | above | none; tie retains above |
| 7 | 1 | 4 | 9 | below | downward |

| Check | Expected | Observed | Status |
|---|---|---|---|
| Calculate all seven candles together | Exact hand-calculated warm-ups, values, ties, and signals | Every row matched the table above | Pass |
| Reveal one completed candle at a time | Every prefix equals the same prefix of the all-at-once result | All seven incremental states matched | Pass |
| Keep the seventh candle unfinished | No confirmed downward crossover | SMA values were unavailable on the forming candle; only the earlier upward signal remained | Pass |
| Compare before rounding | Detect a side change even when both display values round to 1.00 | Full-precision test emitted the expected upward signal | Pass |
| Validate windows in Python | Reject zero, negative, equal, and reversed windows | All invalid pairs raised validation errors | Pass |
| Validate windows in Vue | Disable Apply when short is not smaller than long | Browser showed the exact validation message for 3/3 and disabled the button | Pass |
| Replay in original receipt order | Completed-candle counts progress from zero through seven | Counts were `0,1,2,3,4,5,6,7` | Pass |
| Keep a future revision unavailable | Original fifth-candle SMA(2) remains 16 until the revision arrives | Pre-revision replay retained 16 | Pass |
| Apply the linked revision at its receipt step | Recompute affected values and signals at that point only | Fifth SMA changed to 15 and long SMA to 12.333333333333334; the downward marker moved to candle 6 | Pass |
| Browser SmokeTest with isolated labeled data | Draw both lines and two confirmed markers | Visible arrows and summary showed upward at 14:34 with 16.00/13.00 and downward at 14:36 with 4.00/9.00 | Pass |
| Inspect both marked candles | Inspector agrees with marker values and direction | 14:34 showed confirmed upward; 14:36 showed confirmed downward | Pass |
| Show the trailing unfinished candle | No confirmed marker at 14:37 | UI labeled the latest candle forming and retained exactly two markers | Pass |
| Run replay, live-update, and higher-timeframe regression scripts | Existing behavior remains valid with indicator payloads | All three scripts passed | Pass |
| Build Vue in the restricted context | Compile without source changes | Vite temp write returned `EPERM` | Environment-bound failure |
| Rerun the unchanged production build with normal project permission | Build succeeds | Vite transformed 19 modules and built in 604 ms | Pass after permission correction |
| Stop both temporary services | No Assignment 4 listeners remain | No listener on ports 8010 or 5175 | Pass |
| SHA-256 compare Prompt 9A source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `82d2f9039cb5e79f19e85aaaf2eb9dceb10cfef79a146a03baa03add0c63d5e0` | Pass |

AutoLoop cycle 1 initially expected the linked revision to preserve the
downward marker on candle 7. Inspection showed the corrected fifth close also
made candle 6's SMA(2)=12 fall below SMA(3)=12.333333333333334. The test
expectation was corrected to the mathematically valid candle-6 signal and the
same deterministic command then passed. No production-code correction was
needed for that failure.

## 2026-12-03 — extensible configured chart indicators

No dependency or manifest changed. The existing Python standard library,
FastAPI, SQLite, Vue, and Lightweight Charts provide the registry, persistence,
routes, controls, and dynamic line series. The default database received only
the additive `chart_indicator_configurations` schema: its market-observation
count remained 64 with zero test rows, and it contains zero saved indicators.

Deterministic command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_chart_indicators \
  --database /private/tmp/assignment4-indicators-ui.5yt9s8/verify.db \
  --browser-database /private/tmp/assignment4-indicators-ui.5yt9s8/browser.db
```

Reference rolling-range values:

| Candle | High | Low | Range 2 | Range 3 |
|---:|---:|---:|---:|---:|
| 1 | 12 | 9 | unavailable | unavailable |
| 2 | 15 | 10 | 6 | unavailable |
| 3 | 13 | 11 | 5 | 6 |

| Check | Expected | Observed | Status |
|---|---|---|---|
| Inspect FastAPI indicator catalog | Types document completed-candle inputs, positive-integer window, price units, and value-or-gap output | `sma` and `rolling_range` returned all required metadata | Pass |
| Reuse SMA through the generic interface | Window-2 completed closes produce warm-up, 12.5, and 13 | Values were `null, 12.5, 13.0` | Pass |
| Calculate Range 2 | Warm-up, 6, then 5 | Values were `null, 6.0, 5.0` | Pass |
| Calculate Range 3 | Two warm-ups, then 6 | Values were `null, null, 6.0` | Pass |
| Supply an unfinished third candle | Do not calculate a confirmed value | Value stayed unavailable with status `forming` | Pass |
| Persist independent instances | Range 2 keeps window 2 and Range 3 keeps window 3 | SQLite reopened both names and their distinct JSON settings | Pass |
| Reject window zero | Explain the positive-whole-number rule and keep valid rows | Exact error was `indicator window must be a positive whole number`; stored count stayed 2 | Pass |
| Browser add Range 2 and Range 3 | Save both against the labeled fixture and replay them | Both POST requests returned 201 and replay completed | Pass |
| Inspect the third fixture candle in the browser | Range 2=5 and Range 3=6 | Selected 14:32 UTC showed 5.00 and 6.00 beside the candle | Pass |
| Refresh the page and reopen Replay | Both configurations return from SQLite | UI reported two saved indicators and listed Range 2/window 2 and Range 3/window 3 | Pass |
| Try zero in the browser | Show error without losing either valid indicator | UI showed the validation error plus `Existing valid indicators were kept`; both saved cards remained | Pass |
| Inspect browser fixture storage | Exactly two configuration rows and unchanged eight fixture observations | SQLite contained Range 2 and Range 3; market row count remained 8 | Pass |
| Run SMA, replay, live-update, and higher-timeframe regressions | Existing calculation and stream behavior remains valid | All regression scripts passed after migration correction | Pass |
| Production build | Compile dynamic controls, lines, legends, and inspector values | Vite transformed 19 modules and built in 721 ms | Pass |
| Stop both temporary services | No Assignment 4 listeners remain | No listener on ports 8010 or 5175 | Pass |
| SHA-256 compare Prompt 9B source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `0f0d008445a26f177801359d669a789a215c86ea2e567b87d4206fd7c3beb5da` | Pass |

AutoLoop cycle 1 exposed an older-database migration edge: read-only replay
encountered `no such table` before the new configuration schema existed, and a
restricted regression process could not apply the schema. The smallest fix made
configuration reads return an empty list for a pre-9B database, then applied the
additive schema through the normal database initializer with project write
permission. Market rows stayed unchanged, and the failed replay and timeframe
checks both passed on rerun.

## 2026-12-04 — local long-only paper trading

No dependency or manifest changed. The implementation uses Python's existing
SQLite and decimal support, FastAPI, Vue, and the current market-observation
pipeline. All orders are simulated; there is no brokerage connection or path
to a real order.

Deterministic SmokeTest command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_paper_trading \
  --database /private/tmp/assignment4-paper.WZBylQ/verify.db \
  --browser-database /private/tmp/assignment4-paper.WZBylQ/browser.db
```

The verifier starts at $1,000, confirms `hold` and `wait` create no order,
submits each accepted order before its eligible observation, reopens the
database, and creates the separate labeled browser fixture. Its final account
was $1,025 with zero shares; it found exactly three fills at $100, $110, and
$105 and reported `PRAGMA integrity_check=ok`. A separate isolated account
also proved fill-time rechecks: the first of two eight-share buys at $100 left
$200, so the second was rejected for insufficient cash; the first of two
eight-share sales at $110 closed the holding, so the second was rejected rather
than allowing a negative position. Fresh database paths are required per run.

Browser services used the disposable fixture with Yahoo disabled:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
MARKET_DATABASE_PATH=/private/tmp/assignment4-paper.WZBylQ/browser.db \
MARKET_FEED_MODE=off PAPER_STARTING_CASH=1000 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/uvicorn' \
  main:app --host 127.0.0.1 --port 8010
```

Vue ran normally on port 5175. The browser selected Replay at 1x. A labeled
$90 observation established the initial replay position; orders were then
submitted before the known $100, $110, and $105 observations arrived.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Initial disposable account | $1,000 cash, zero shares, no orders | Dashboard showed $1,000.00, 0 shares, 0 fills, and no order history | Pass |
| Hold and wait | Neither action creates an order | Deterministic verifier returned `no_order` for both and order count stayed zero | Pass |
| Buy 4 before $100 | Order stays pending, then cash $600 and 4 shares | Browser advanced to $100 and showed $600.00, 4 shares, and fill linked to observation 2 | Pass |
| Retry the buy request | Return order 1 without a second order or fill | Vue reported the existing order and no duplicate; SQLite retained one buy order/fill | Pass |
| Sell 1 before $110 | Cash $710 and 3 shares | Dashboard and SQLite matched $710.00 and 3 | Pass |
| Close before $105 | Sell all 3; cash $1,025 and zero shares | Dashboard and SQLite matched $1,025.00 and 0 | Pass |
| Sell 1 from empty account | Reject immediately with a recorded reason | Vue and SQLite showed `Cannot sell 1 share; position holds 0.` and no fill | Pass |
| Invalid quantity zero | Reject and retain the reason | Verifier stored `Quantity must be a positive whole number.` with no fill | Pass |
| Compare dashboard to SQLite | Same balance, position, order statuses, fill prices, and observation links | SQLite held cash 102,500 cents, position 0, three filled orders at 100/110/105 linked to observations 2/3/4, and one rejected empty sale | Pass |
| Restart FastAPI | Exactly three fills and final account remain | After stopping and restarting FastAPI, Refresh data still showed $1,025.00, 0 shares, 3 fills, and the same four-row history | Pass |
| Transaction and integrity check | Fill plus cash/shares commit together; valid database | Each fill path uses one `BEGIN IMMEDIATE` transaction; post-run count was 3 and integrity was `ok` | Pass |
| Recheck cash and shares when filling | Concurrent pending orders cannot overspend or create a negative holding | Isolated verifier rejected the second $800 buy after cash fell to $200 and the second 8-share sale after shares fell to 0 | Pass |
| Migrate default database additively | Preserve 64 real observations and add empty paper tables | Default database stayed at 64 observations, 0 test rows, 0 paper accounts/orders/fills, integrity `ok` | Pass |
| SMA, replay, live-update, and higher-timeframe regressions | Existing behavior remains valid | All passed; the higher-timeframe check passed on its disposable writable database after the environment correction below | Pass |
| Production build | Compile paper controls, balances, history, and existing chart | Vite transformed 19 modules and built in 640 ms | Pass |
| Stop both temporary services | No Assignment 4 listeners remain | No listener remained on ports 8010 or 5175 | Pass |
| SHA-256 compare Prompt 9C source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `b6c532807b647f3bf8263ad22de58a8138e2b335fd212de33df7ca3366b62c08` | Pass |

AutoLoop cycle 1: the unchanged higher-timeframe verifier initially imported
the default database from a restricted process and SQLite reported `attempt to
write a readonly database` while applying the new additive schema. No source
correction was required. Setting `MARKET_DATABASE_PATH` to a disposable
writable database isolated the regression as intended, and the rerun passed.

## 2026-12-04 — realized and unrealized profit and loss

No dependency or manifest changed. Python `Decimal` and integer SQLite cents
provide the weighted-average and P&L arithmetic. The account remains local,
long-only, zero-fee, and fully simulated.

Deterministic SmokeTest command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_profit_and_loss \
  --database /private/tmp/assignment4-pnl.1Gc5pc/verify.db \
  --browser-database /private/tmp/assignment4-pnl.1Gc5pc/browser.db
```

The command matched five expected rows, reopened the database with the same
history, reprocessed one valuation event without adding a row, verified a
weighted average of $110 after buying two shares at $100 and two at $120, and
verified that a completed candle with no usable price is labeled
`unavailable`. It reported `PRAGMA integrity_check=ok`.

Browser services ran against the labeled disposable browser database with
Yahoo disabled and $1,000 starting cash. Replay used six observations at 1x:
the buy was submitted before $100; the sale after the forming candle reached
$110 and before the next $110 observation completed it; and close after the
forming candle reached $95 and before the next $105 observation completed it.
Completed-candle valuation therefore occurred before the fill sharing that
arriving observation.

| Event | Expected cash | Expected shares | Expected realized | Expected unrealized | Expected total | Vue and SQLite |
|---|---:|---:|---:|---:|---:|---|
| Buy 4 at $100 | $600 | 4 | $0 | $0 | $0 | Exact match |
| Completed 1m candle at $110 | $600 | 4 | $0 | $40 | $40 | Exact match |
| Sell 1 at $110 | $710 | 3 | $10 | $30 | $40 | Exact match |
| Completed 1m candle at $95 | $710 | 3 | $10 | −$15 | −$5 | Exact match |
| Close 3 at $105 | $1,025 | 0 | $25 | $0 | $25 | Exact match |

| Check | Expected | Observed | Status |
|---|---|---|---|
| Fill history | Add one linked P&L row after each fill | Buy, partial sale, and close produced three rows linked to fill IDs and observations 2, 4, and 6 | Pass |
| Completed-candle history | Add a valuation only while a position is open | 14:30/$110 and 14:31/$95 added two rows with source `Completed 1m candle close` | Pass |
| Same arriving observation | Record completed-candle valuation before its pending fill | Browser showed the $110 valuation before the $110 sale and the $95 valuation before the $105 close | Pass |
| Idempotent event | Reprocessing the same candle preserves one entry | Calling the $110 valuation twice returned the same row ID; history stayed at five rows | Pass |
| Weighted average | Two at $100 plus two at $120 gives $110; sell one at $130 realizes $20 | Remaining 3 shares kept $110 average, realized $20, unrealized $60, total $80 | Pass |
| Partial sale basis | Remaining shares keep the $100 average | Sale row and later $95 valuation both retained $100 average cost | Pass |
| Unavailable valuation | Do not invent P&L without a usable completed-candle price | Separate open-position fixture stored `unavailable` with null price, unrealized, and total | Pass |
| Preserve earlier rows | Later prices and close do not replace history | Vue retained all five rows in chronological order after close | Pass |
| Direct SQLite comparison before restart | Five rows exactly match Vue | Query returned cents `0/0/0`, `0/4000/4000`, `1000/3000/4000`, `1000/-1500/-500`, and `2500/0/2500` | Pass |
| Restart FastAPI and refresh Vue | Same five rows remain | Vue displayed the identical table after restart | Pass |
| Direct SQLite comparison after restart | Row count and values stay unchanged | Count remained 5, the final row stayed cash 102,500 cents and total P&L 2,500 cents, integrity `ok` | Pass |
| Default database migration | Preserve real observations and add empty P&L tables | Default stayed at 64 observations, 0 test rows, 0 P&L/accounting/processed-event rows, integrity `ok` | Pass |
| Paper, live-update, SMA, and higher-timeframe regressions | Existing behavior remains valid | All four deterministic scripts passed | Pass |
| Production build | Compile the chronological P&L table | Vite transformed 19 modules and built in 695 ms | Pass |
| Stop temporary services | No Assignment 4 listeners remain | No listener remained on ports 8010 or 5175 | Pass |
| SHA-256 compare Prompt 9D source and project copy | Saved prompt is byte-for-byte identical | Both hashes are `7f670ed28ec2c58db7c580fd9b4b757301b583d69ea90909f2951bba949ddedc` | Pass |

No discrepancy was found between the required example, the Vue table, and the
direct SQLite queries before or after restart. No AutoLoop correction was
needed.

## Outstanding checks

- The repository is initialized and connected to
  `https://github.com/Isabellegerhart11/402-Assignment-4.git`; baseline commit
  `ae54978` passed the GitHub Actions SmokeTest. The typed-chat changes in the
  current working tree have not been committed or pushed because this task did
  not authorize a commit.

## Prompt 11 · Second-agent decision review

Date implemented: 2026-12-07

No dependency, manifest, or lockfile changed. `POST /api/decisions` now gives
the analyst and reviewer separate instructions and makes at most one provider
call per role. Both receive the same immutable snapshot. A chart review also
receives the same PNG and the analyst's actual three named answers. SQLite
table `decision_reviews` stores both outputs/models and Python's final checks
under the existing decision ID.

Deterministic command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4'
PYTHONPATH=backend PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  backend/scripts/verify_agent_review.py
```

| Case | Expected | Observed | Status |
|---|---|---|---|
| Agreed eligible buy | Analyst BUY, reviewer ACCEPT, account/strategy pass | `validated`, eligible; one call per role | Pass |
| Reviewer rejection | Any categorical rejection blocks eligibility | `reject_unsupported_signal` produced `reviewer_rejected` | Pass |
| Unaffordable buy accepted by both | Python must override acceptance | 100 shares at $130 versus $1,000 cash produced `rejected_by_backend` | Pass |
| Reviewer timeout | Ineligible without a retry or order | `reviewer_timeout`, final eligible false | Pass |
| Chart review | Same snapshot, PNG, and named analyst answers reach reviewer | Analyst/reviewer PNG hashes matched; `action`, `crossover`, `evidence` present | Pass |
| Persistence | Both roles and final checks share one decision ID | Five `decision_reviews` rows matched returned results | Pass |
| Side effects | Account remains read-only | Zero accounts, positions, orders, and fills | Pass |
| SQLite | Healthy database | Integrity `ok` | Pass |
| Production build | Vue compiles | 19 modules transformed in 665 ms | Pass |

### Browser SmokeTest

FastAPI used Yahoo-off `RECORDED TEST INPUT` with fixed analyst BUY and reviewer
ACCEPT. In the browser, the selected 14:51 UTC candle showed close 130,
SMA(5)=113.40, SMA(20)=111.60, and upward crossover. `Ask about chart` froze 22
candles through that cutoff. The dashboard visibly separated Analyst BUY and
Reviewer ACCEPT, showed both model names, passed the cash and upward-crossover
strategy checks, and displayed final Python status `validated`/eligible.

SQLite decision `decision_967fa296a49842ad912282821d1ca825` linked the same
snapshot and stored both role models, reviewer verdict, account/strategy checks,
and final eligibility. The saved PNG hash matched the filesystem. Paper orders
and fills remained zero; integrity was `ok`. Both test services were stopped.

### Live two-call example

The student exported the existing `OPENAI_API_KEY` only in the backend Terminal
and started the Yahoo-off recorded-test server with the live provider. The
verification process did not read or print the key. One request used snapshot
`snapshot_ebfdfe5f0bfc4b2e86291577d1eeb628` and the same saved chart PNG for
two separate live `gpt-6-luna` calls.

The live analyst returned:

- `action=buy`, confidence 0.68;
- `crossover=upward`, confidence 0.95; and
- `evidence=insufficient`, confidence 0.60.

The independent live reviewer received that actual output and returned
`reject_insufficient_evidence` with confidence 0.30. Python independently
confirmed that $1,000 cash covered one share at the $130 close and that the
upward crossover supported BUY. The reviewer rejection nevertheless produced
final status `reviewer_rejected`, `eligible=false`, and no execution.

Decision `decision_10c5f8c3ded4439f8562198435b6a78e` matched the FastAPI
read-back and SQLite role/model/output records. The 1440×1040, 89,768-byte PNG
retained SHA-256
`d8435647aaab0fed84647aee1bbab5a37574dd0254d13b3a20c3ef74c9cc9531`,
matching the saved file. The disposable database contained two decisions and
two reviews—one controlled and one live—with zero paper orders, zero fills, and
integrity `ok`. This completes the required live two-call example.

## Prompt 10A · Ask the Decisions API about a chart screenshot

Date implemented: 2026-12-06

No dependency, manifest, or lockfile changed. The backend uses standard-library
base64, hashing, PNG-header parsing, HTTPS, and SQLite. The frontend uses the
existing Lightweight Charts 5.3.0 `takeScreenshot(true)` export.

Deterministic verification command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4'
PYTHONPATH=backend PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  backend/scripts/verify_chart_decision.py
```

| Check | Observed | Status |
|---|---|---|
| Selected-candle time | Explicit 14:51 candle produced a 14:52 decision time and eligible upward SMA(5)/SMA(20) crossover | Pass |
| Actual PNG handoff | Controlled provider decoded the 640×360 PNG; its SHA-256 matched both SQLite and the saved file | Pass |
| Three named choices | `action=buy`, `crossover=upward`, and `evidence=sufficient` were restored by name | Pass |
| Visual/Python match | Upward matched upward and returned `validated` | Pass |
| Conflict | Downward visual answer against upward Python returned `conflicting_signal` and ineligible | Pass |
| Unreadable/insufficient | Both returned `chart_ineligible` | Pass |
| Missing named answer | Returned `malformed_answer` | Pass |
| Bad PNG or mismatched symbol | Returned `chart_input_invalid` before provider use | Pass |
| HTTP image retrieval | Saved PNG route returned HTTP 200 `image/png` with byte equality | Pass |
| Side effects | Eight chart analyses and zero paper orders; SQLite integrity `ok` | Pass |
| Production build | Vite transformed 19 modules successfully | Pass |

### Browser SmokeTest

FastAPI used Yahoo-off recorded input and the controlled provider; Vue ran at
port 5175. The 14:51 UTC candle visibly showed close 130, SMA(5) 113.40,
SMA(20) 111.60, and a confirmed upward crossover. Selecting `Ask about chart`
showed a frozen AAPL 1m preview from 14:30 through 14:51 with 22 candles. The
three displayed answers were BUY, UPWARD, and SUFFICIENT, each confidence 1.00.
The comparison visibly reported visual upward, Python/SQLite upward, match.

SQLite decision `decision_0d9f08e359004bc497ce061f0c546ed5` recorded the
same choices. The browser-generated PNG was 2356×1040; its SQLite hash
`cb68d7825da2093719b7375fbd07c4d475d9e771bf5a2985603df71710cac3df`
exactly matched the local file. The paper order count remained zero. Both test
services were stopped.

### Live image request

The student exported the existing `OPENAI_API_KEY` only in the backend Terminal
and started FastAPI with `DECISION_PROVIDER_MODE=openai`, Yahoo off, and the
same recorded-test database. The verification process did not read or print the
key. It submitted the previously saved 2356×1040 browser PNG and immutable
snapshot `snapshot_71a082f48f8549feadb4cd899329ac03` through the local route.

OpenAI `gpt-6-luna` returned these three actual named answers, recorded
separately from the controlled answers above:

- `action=buy`, confidence 0.91;
- `crossover=upward`, confidence 0.95; and
- `evidence=insufficient`, confidence 0.60.

Python independently calculated `upward`, so the crossover comparison was
`match`. The evidence answer made the final status `chart_ineligible` and
`automation_eligible=false`; the BUY proposal was recorded but could not be
used for automation. Decision `decision_0149fbd2f69c4f18a37e7da7c9485ac5`
was returned by the live route and matched the FastAPI read-back and SQLite row.

The new saved PNG was 120,046 bytes and retained SHA-256
`cb68d7825da2093719b7375fbd07c4d475d9e771bf5a2985603df71710cac3df`,
exactly matching the original browser capture and the new local file. The
database contained two decisions total—one controlled and one live—with zero
paper orders, zero fills, and integrity `ok`. This completes the required live
image request without executing a paper trade.

## Prompt 12 · Apply a reviewed decision to the paper account

Date implemented: 2026-12-07

No dependency, manifest, or lockfile changed. Paper automation is simulated
only. The default database remained at 64 real observations, zero orders, zero
fills, zero decisions, and zero reviews with integrity `ok` during the
disposable verification.

Deterministic verification command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_reviewed_paper_decision
```

| Check | Expected | Observed | Status |
|---|---|---|---|
| Disposable starting account | Known $1,000 balance, no position, no fill | $1,000 cash, zero AAPL shares, zero fills | Pass |
| Approved chart decision | Upward crossover → BUY → reviewer accept → Python validated | Controlled analyst/reviewer produced the expected trace; provider mode recorded as `controlled-test` (mocked) | Pass |
| First application | One pending simulator order, no premature balance change | One order, zero fills, zero P&L rows; $1,000 cash and zero shares | Pass |
| Same decision before fill | Return the existing execution | Same execution ID; counts unchanged | Pass |
| Eligible fill | Recheck at fill and atomically link fill, balances, P&L, and decision | One share filled at $140; $860 cash, one share, one fill, one P&L row; decision/fill/P&L IDs joined | Pass |
| Same decision after fill | No second order or fill, including after reopening SQLite | Existing `filled` result returned; one order and one fill remained | Pass |
| Reviewer veto | Record a skip and preserve account | `reviewer_rejected` became `skipped`; cash stayed $860 and position stayed one share | Pass |
| Reply after Stop | Late reviewed result cannot execute | Recorded `skipped` with stopped-session reason; fill count stayed one | Pass |
| SQLite structure | All durable links remain valid | `PRAGMA integrity_check` returned `ok` | Pass |
| Prompt copy | Saved prompt matches the supplied source | Both SHA-256 values were `e83adfc0d44edfce8e9eb84066639297ae3bfac41de8423d045befa662ed81a6` | Pass |

The existing agent-review and chart-decision verifiers passed unchanged. The
first combined regression command invoked the paper-trading, P&L, and
live-update scripts without their required disposable database arguments, so
those three commands exited with argparse usage errors. AutoLoop reran each
with explicit fresh `/tmp` paths: paper trading, weighted P&L, and live updates
all passed with SQLite integrity `ok`. The live-update result also exposed the
new `completed_candle` field needed by automation. Python compilation passed.

The first frontend build could not write Vite's temporary config file from the
restricted process (`EPERM`). AutoLoop reran the same existing `npm run build`
with permission to write its normal temporary/build outputs. Vite transformed
19 modules and completed successfully in 712 ms. The final build after the
queued-work Stop guard also transformed 19 modules and passed in 783 ms.
The final compile command was first launched from the project root with
backend-relative filenames omitted, so it reported `paper_automation.py` not
found. Rerunning the same compile from `backend/` passed for every changed
Python module and the new verifier.

### Browser SmokeTest

The visible UI test used a disposable database, Yahoo off, and the controlled
test provider. FastAPI ran temporarily at port 8011 and Vue at 5176, leaving
the student's existing port-8010 Uvicorn process untouched. Vue's test proxy
target was selected with `VITE_BACKEND_TARGET=http://127.0.0.1:8011`.

In Replay mode, the page visibly began with $1,000 cash, zero AAPL shares, and
zero fills. `Start paper automation` changed the status to On. A newly
completed 14:51 candle rendered a fresh frozen chart and displayed this trace:

- decision `decision_1ba8003f89694507b60ea2b99122cfe7`;
- crossover `upward`;
- analyst proposal `BUY`;
- reviewer verdict `accept`;
- Python check `validated`; and
- controlled-test provider mode.

The first replay left order #1 pending with $1,000 cash and zero shares. A
second replay supplied the next eligible observed price and visibly changed
the same trace to `FILLED` at $130. The paper account then showed $870 cash,
one AAPL share, one persisted fill, and one matching P&L row. SQLite matched
the UI: one order, one fill, one P&L row, cash 87,000 cents, one share, and
integrity `ok`. Replaying the completed candle again did not create another
execution or fill.

`Stop paper automation` visibly changed the status to Off and stated that late
model replies and unfilled automated orders cannot execute. Selecting the
14:51 candle and using the separate manual `Ask about chart` control saved a
new analysis and visibly reported `No order was created`; the account still
showed one order and one fill. Both temporary services were then stopped, and
ports 8011 and 5176 had no listeners. Provider responses for this Prompt 12
verification were **mocked/controlled**, not live.

## Prompt 10 · Completed-candle decision API

Date completed: 2026-12-06

The implementation adds independent SQLite snapshot creation and a checked
`POST /api/decisions` proposal boundary. OpenAI's current Decisions guide says
that `POST /v1/decisions` accepts a named choice question and currently supports
only `gpt-6-luna`. The earlier GPT-5.6 Sol preference therefore could not be
used for this endpoint. Python's standard-library HTTPS client was sufficient;
no package, manifest, or lockfile changed.

The deterministic command was:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4'
PYTHONPATH=backend PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  backend/scripts/verify_decision_api.py
```

It built a clearly labeled `RECORDED TEST INPUT` market session in a disposable
database. The fixed snapshot at 14:52 UTC used the original 14:51 close of
$130 because a linked $90 revision had a 15:00 receipt time. A second snapshot
at 15:01 saw the revision and closed at $90. This verifies that receipt-time
visibility is applied before linked revisions are resolved.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Independent snapshot | Save candle/account evidence before any model call | Snapshot existed before the first controlled request and had its own ID | Pass |
| Fixed snapshot | Completed candle, SMA(5), SMA(20), crossover, $1,000 cash, zero shares, order size 2 | All fields saved; snapshot eligible | Pass |
| Future revision | Do not expose a revision before its receipt time | Close was 130 before 15:00 and 90 after 15:00 | Pass |
| Incomplete snapshot | Save it but skip the provider | Early SMA warm-up snapshot returned `snapshot_ineligible`; the timeout-configured provider was not called | Pass |
| Controlled valid choice | Return and persist a typed proposal | Controlled `buy` returned `validated`; saved API result matched the returned decision | Pass |
| Long-only validation | Reject a sale larger than the frozen holding | Controlled `sell` from zero shares returned `rejected_by_backend` | Pass |
| Timeout | Persist a distinct failure | `provider_timeout` | Pass |
| Malformed named answer | Persist a distinct failure | `malformed_answer` | Pass |
| Missing provider key | Skip the network call and persist configuration state | `provider_configuration` | Pass |
| Missing snapshot ID | Persist a distinct failure | `missing_input` | Pass |
| FastAPI routes | Create a snapshot and decision through HTTP | `POST /api/decision-snapshots` returned 201; `POST /api/decisions` returned 200 and `validated` | Pass |
| Account side effects | Decision creation must not create an account, position, order, or fill | All four deterministic table counts remained zero | Pass |
| SQLite persistence | Save records and remain structurally valid | Four test snapshots, eight test decisions, zero paper orders, integrity `ok` | Pass |

The first verifier run used `TestClient` as a lifespan context and exposed a
pre-existing thread-affinity problem when the global live-market recorder was
closed from the test thread. AutoLoop changed only the route-check harness to a
non-lifespan `TestClient`; the real lifespan was subsequently exercised by the
Uvicorn browser SmokeTest. The same verifier then passed. Its Starlette warning
about future `httpx2` support is informational; no dependency was added.
An expanded run also showed that second-resolution creation times plus random
UUIDs could make a latest-record query nondeterministic. AutoLoop changed both
latest lists to SQLite insertion order (`rowid DESC`); the same API assertion
then passed.

### Browser SmokeTest

FastAPI ran on port 8010 with Yahoo disabled, the disposable browser database,
and `DECISION_PROVIDER_MODE=controlled-test`; Vue ran on port 5175. Direct and
proxied health checks both returned HTTP 200. The visible dashboard initially
showed $1,000 simulated cash, zero AAPL shares, zero fills, `RECORDED TEST
INPUT`, and `Live Feed Off`.

The representative operation selected `Save latest completed snapshot`, then
`Request model proposal`. The page visibly showed:

- eligible snapshot `snapshot_84bf2abac3f54cc1a75524ee7d602d51`;
- completed AAPL 1m candle `2026-11-09T14:51:00Z`, close 90;
- SMA(5) 105.4, SMA(20) 109.6, crossover `none`;
- simulated $1,000 cash, zero shares, configured size 1;
- clearly labeled `MODEL PROPOSAL` of `BUY` from `Controlled provider (test only)`;
- clearly labeled `BACKEND VALIDATION` of `Validated`; and
- the statement that no order was created and the paper account was unchanged.

Direct SQLite inspection matched visible decision
`decision_093b6890f86943b3b227bf218575a82c`, provider/model, proposal, snapshot,
indicator values, and validation. Cash remained 100,000 cents, with zero paper
orders and zero fills; integrity remained `ok`. Both temporary services were
stopped, and no listener remained on ports 8010 or 5175.

### Existing behavior and project evidence

The decision verifier, moving-average, chart-indicator, paper-trading, P&L,
live-update, higher-timeframe, replay, candle-forming, and observation-recorder
checks all passed. The first higher-timeframe invocation failed only because
the restricted process tried to migrate the default database; rerunning the
same check with an explicit disposable `MARKET_DATABASE_PATH` passed. The first
replay invocation was given a nonexistent actual-session path; rerunning it
against `backend/data/market.db` passed with the row count fixed at 64.

The final production build transformed 19 modules and completed in 674 ms. The
additive default-database migration preserved 64 real observations, zero test
rows, zero decision snapshots, zero model decisions, and zero paper orders;
integrity was `ok`. The Prompt 10 source and saved project copy have the same
SHA-256 value:
`6c8866d84b052d80cc01078fb36eb083cc07c8dcca147e63b2cde8a4794a4256`.

### Live provider request

The student exported `OPENAI_API_KEY` and `OPENAI_DECISION_MODEL=gpt-6-luna`
only in the backend Terminal environment. The key was never printed, read by
the verification commands, or saved to source, logs, screenshots, SQLite, or
browser storage. FastAPI then ran with Yahoo off, the same eligible disposable
snapshot database, and `DECISION_PROVIDER_MODE=openai`.

`POST /api/decisions` returned HTTP 200 for snapshot
`snapshot_84bf2abac3f54cc1a75524ee7d602d51`. This was a **LIVE MODEL CALL** from
the OpenAI Decisions API evaluating **RECORDED TEST INPUT**, not live market
data. OpenAI `gpt-6-luna` proposed `wait` with confidence 0.93. Backend
validation returned `validated` because the frozen simulated account was flat,
and explained that wait keeps the account in cash.

The returned decision ID was
`decision_de8f973b07a3410e955453eea41bbc19`. The newest SQLite row matched the
returned ID, snapshot ID, provider `OpenAI Decisions API`, model
`gpt-6-luna`, mode `live-model`, proposal `wait`, confidence 0.93, saved named
answer `wait`, and status `validated`. The FastAPI read-back returned the same
record. Decision count increased from one controlled browser record to two;
cash remained 100,000 cents, with zero orders and zero fills. SQLite integrity
remained `ok`. This completes the live-provider requirement without executing a
paper order. The exact Uvicorn test process was stopped afterward, and no
listener remained on port 8010.

## Prompt 14 · Run the workstation smoke test from one command

Date implemented: 2026-12-08

The saved prompt at `prompts/14-automate-workstation-smoke-test.md` has the same
SHA-256 as the instructor copy:
`762394804c0eebb7241ad9df5ad26f60acc25531a817785600a219a5fe9d0137`.

### Dependency CHECK and approved installation

The workstation had Node 24.21.0, npm 11.19.0, the reused Assignment 3 Python
3.14.7 environment, and installed Google Chrome. Vue 3.5.44, Vite 6.4.5, and
Lightweight Charts 5.3.0 were already locked, but no real-browser runner was
installed. The student approved this exact command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/frontend'
npm install --save-dev @playwright/test@1.65.0
```

The target was the existing frontend Node environment. It changed only
`frontend/package.json` and `frontend/package-lock.json`; the version was then
fixed exactly at 1.65.0. Installation added three packages, audited 40, and
reported zero vulnerabilities. `npm ls @playwright/test --depth=0` observed
`@playwright/test@1.65.0`. Local runs reuse installed Google Chrome and download
no browser. GitHub Actions uses the documented CI command
`npx playwright install --with-deps chromium` on the disposable runner.

### One command and isolation

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4'
./scripts/smoke-test
```

The command chooses unused localhost ports, creates an isolated temporary
SQLite database, sets the paper account to $1,000 with zero fees, disables
Yahoo, removes the OpenAI key from the child backend, enables only the
controlled provider and recorded test feed, starts FastAPI and Vue, waits for
both health checks, opens real Chrome through Playwright, runs the UI checks,
audits SQLite directly, and closes the browser and both child processes through
an exit trap. It makes no source edits. On failure it exits nonzero and retains
logs, screenshots, and trace evidence; on success it removes the temporary
workspace unless `SMOKE_KEEP_ARTIFACTS=1` is set.

The test-only provider/feed/state routes require `SMOKE_TEST_MODE=1`. A
normal-mode route check observed HTTP 404. Live application behavior therefore
cannot call the deterministic controls accidentally.

### Expected and observed browser/SQLite results

| Check | Expected | Observed | Status |
|---|---|---|---|
| Recorded session | Vue replays offline SQLite rows | AAPL 1m replay completed from six labeled recorded observations | Pass |
| Add SMA | Persist a named completed-candle SMA | `Smoke SMA`, window 3, was saved and shown in the UI | Pass |
| Change windows | Apply short 2 / long 3 | Vue showed applied SMA(2) / SMA(3) | Pass |
| Hand calculation | At 14:34Z, SMA(2)=(110+120)/2=115.00 and SMA(3)=(90+110+120)/3=106.67 | Inspector showed 115.00 and 106.67 | Pass |
| Chart model boundary | PNG is decodable and context matches AAPL 14:34Z | PNG signature decoded; 43,287 bytes; symbol and cutoff matched | Pass — controlled provider |
| Known chart answers | UI shows buy/upward/sufficient/match | All four appeared in Chart analysis | Pass — controlled provider |
| Manual analysis safety | Asking creates no fill | Cash $1,000, shares 0, fills 0 after both asks | Pass |
| Provider failure | A controlled provider call failure is visible | Reviewer timeout and `Controlled reviewer timeout.` appeared; fills stayed 0 | Pass — controlled provider |
| Buy | Four shares fill at next $100 mark | Cash $600, shares 4, fills 1 | Pass — simulated |
| Partial sale | One share fills at next $110 mark | Cash $710, shares 3, fills 2 | Pass — simulated |
| Close | Remaining three fill at next $105 mark | Cash $1,025, shares 0, fills 3 | Pass — simulated |
| P&L | $25 realized and $0 unrealized | UI and direct SQLite both matched | Pass |
| Reviewer veto | No order/fill from rejected evidence | Execution was skipped; fill count unchanged | Pass — controlled provider |
| Duplicate event | Exact repeat does not create a row/fill | Existing observation duplicate count became 1; fills unchanged | Pass |
| Stop | Later completed candle creates no order | Execution/order/fill counts stayed 5/3/3 | Pass |
| SQLite | Clean ledger and integrity | `ok`; 102,500 cents, 0 shares, 3 orders, 3 fills, 2,500 realized cents, 0 unrealized cents | Pass |
| Cleanup | Browser and both services stop | No listeners remained on either passing run's four dynamic ports | Pass |

The model-boundary test intercepts the actual Vue `POST /api/decisions` request,
decodes its `data:image/png;base64` pixels, checks the PNG signature and byte
count, and compares the request's symbol/cutoff with the selected candle. The
backend still validates and stores that same image and runs analyst, reviewer,
Python validation, simulator, and SQLite paths.

### Required two clean runs

The same `./scripts/smoke-test` command passed twice consecutively. Each run
started from a newly created database and visibly began at $1,000 cash, zero
shares, and zero fills. Both ended at $1,025 cash, zero shares, three fills,
$25 realized, and $0 unrealized. The first passing browser run completed in
5.7 seconds and the second in 4.8 seconds. Direct SQLite verification passed
after each browser run, and both service pairs were stopped.

### AutoLoop failure evidence

The command reports failures without editing source. During implementation,
four correction cycles plus the final passing rerun stayed within the five-cycle
limit:

1. The first invocation found a default port already in use before services
   started. Evidence: `assignment4-smoke.lMz41Q`. The runner was scoped to
   choose free localhost ports automatically.
2. The next real-browser run exposed a Replay-to-Live race that queued an
   already-known candle. Screenshot/trace/logs were retained under
   `assignment4-smoke.RdtRJG`. The browser now waits for the live candle state
   and stream connection before Start.
3. The next run showed that historical test marks are immediately complete
   when the live view's clock is later than the fixture. Evidence was retained
   under `assignment4-smoke.2sbhZD`. The deterministic sequence was aligned
   with that existing application behavior.
4. The next run reached an approved order but correctly rejected its historical
   fill as predating today's decision. Evidence was retained under
   `assignment4-smoke.WXu1Pb`. The already-required disposable
   `PAPER_AUTOMATION_TEST_MODE=1` now bypasses only the age comparison at fill;
   normal and live modes keep the freshness guard unchanged.

The final rerun passed, followed by a second clean pass. Failed-run artifacts
remain in the operating system's temporary folder for inspection; they are not
project or Git files.

### Regression and CI checks

The reviewed-paper-decision verifier passed with SQLite integrity `ok`, one
approved pending order/fill path, one reviewer veto, and one stopped-reply skip.
The P&L verifier passed with $1,025 final cash, zero shares, $25 realized,
$0 unrealized, persisted reopen history, weighted-average accounting, and
integrity `ok`. The final Vite production build transformed 20 modules in
755 ms. The reused environment's existing Starlette `httpx2` deprecation
warning appeared during the normal-mode route check; it is informational and
no dependency was added for it.

The first combined regression invocation omitted the P&L verifier's required
disposable paths and launched npm from `backend/`; those two checks did not run.
They were rerun with fresh temporary databases and from `frontend/`, and both
passed. An initial combined `lsof` expression used repeated protocol filters;
the subsequent per-port audit found no listener on any passing-run port. A
final `py_compile` attempt was denied when it tried to create project-local
bytecode; rerunning with its cache in a new temporary directory passed. None of
these command-context checks changed application source or the smoke result.

`.github/workflows/smoke-test.yml` runs the same offline command on every push
after installing the locked Python/Node dependencies and CI Chromium. It needs
no Yahoo or OpenAI credential. This historical check was recorded before Git
initialization. The tracked project is now in the student's GitHub repository:
baseline commit `ae54978` passed the workflow, and later changes need a new
commit and push before GitHub Actions can verify them.

The prior live Yahoo observation, live OpenAI image-model decision, and Prompt
13 two-way voice session remain separately documented observations. They are
not relabeled as offline SmokeTest evidence.

## Prompt 13 · Discuss a recorded decision by voice

Date implemented: 2026-12-07

No dependency, manifest, or lockfile changed. The browser's built-in WebRTC,
MediaStream, and audio element provide speech transport and playback. FastAPI
uses Python's standard-library HTTPS client for the OpenAI session exchange.
The official provider guide was checked before implementation: the data channel
is created before the browser offer, microphone tracks are attached to the peer
connection, FastAPI exchanges the offer at `POST /v1/live/sessions`, Vue applies
the returned SDP answer, and session end or failure stops every microphone
track.

Deterministic commands:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_live_speech

cd '../frontend'
node scripts/verify-live-speech.mjs
npm run build -- --configLoader runner \
  --outDir /tmp/assignment4-frontend-dist --emptyOutDir
```

| Check | Expected | Observed | Status |
|---|---|---|---|
| Dependency CHECK | Reuse installed/runtime capabilities | No package or manifest change was needed | Pass |
| Filled-decision summary | Read analyst, reviewer, fill, and resulting account from SQLite | Controlled AAPL BUY/ACCEPT, fill $140, resulting $860 cash and 1 share | Pass — recorded fixture |
| No-execution summary | Describe the absence of a paper action accurately | Separate saved decision returned `analysis_only` and stated that asking did not place an order | Pass — recorded fixture |
| Read-only boundary | Voice summary/session preparation must not mutate SQLite | Table counts and the complete database SHA-256 were unchanged | Pass |
| GPT-Live server exchange | Keep key/config on FastAPI and return a WebRTC answer | Correct `/v1/live/sessions` JSON, model, instructions, offer, and answer were checked | Pass — mocked provider response |
| Missing-evidence instruction | Do not guess beyond the selected record | Session instructions explicitly require naming missing evidence | Pass |
| Missing backend key | Fail without requesting browser microphone access | Configuration reported false and provider creation failed safely | Pass |
| FastAPI voice routes | Read a selected decision and enforce localhost/key boundaries | Summary returned 200, missing Origin returned 403, and localhost with no key returned 503 | Pass |
| Browser WebRTC order | Create data channel, offer, remote answer, and incoming audio stream | Controlled browser module check matched the required order | Pass — mocked browser APIs |
| End voice | Ask the live session to close, then release local media | `session.close` was sent; simulated `session.closed` stopped the track, closed the peer, and cleared audio | Pass — mocked browser APIs |
| Denied microphone | Release all partially created resources | Permission rejection closed the peer, left microphone false, and skipped the server exchange | Pass — mocked browser APIs |
| Failed connection | Stop an already-acquired microphone | Mocked HTTP 502 stopped the track, closed data/peer connections, and cleared audio | Pass — mocked browser APIs |
| Production build | Compile the new Vue controls and WebRTC module | Final Vite run transformed 20 modules and built successfully in 747 ms | Pass |
| Prompt copy | Preserve the instructor prompt exactly | Source and project copy both SHA-256 `b547f1ec733a507758f28b1c778226a082c9f696c6ddfac36b0dbd03171adf64` | Pass |
| Prompt 11/12 regressions | Preserve reviewer and paper automation behavior | Both deterministic verifiers passed with SQLite integrity `ok` | Pass |

AutoLoop recorded two command-context failures before the final checks. The
first combined syntax/build invocation tried to write Python bytecode in the
restricted project cache and ran npm from the project root, where no
`package.json` exists. It was rerun with a temporary bytecode cache, the
frontend working directory, Vite's runner config loader, and a temporary output
directory; both syntax and build passed. A later import check first used the
wrong working directory and then the system Python without FastAPI. Rerunning
it from `backend/` with the required reused Assignment 3 environment printed
`Assignment 4 Market Workstation` and passed.
The FastAPI route check emitted the environment's existing Starlette warning
about future `httpx2` support; it is informational, and no dependency change
was made for this assignment.

### Browser SmokeTest

A temporary FastAPI server used a disposable `RECORDED TEST INPUT` database on
port 8011, and a temporary Vue server used port 5176. No OpenAI key was supplied
to this isolated server. The page automatically selected decision
`decision_930985fa68a347aa861ad689e525ba85` and visibly showed AAPL 1m,
Analyst BUY, Reviewer ACCEPT, Python `validated`, and the accurate
`analysis only` paper outcome. The two instructor questions were shown below
the controls.

Selecting `Start voice` displayed `The backend needs OPENAI_API_KEY before a
live voice session can start.` The microphone badge remained `MICROPHONE
INACTIVE`, and `End voice` remained disabled. This is a real browser check of
the no-key startup path; it did not request microphone permission and did not
contact OpenAI. Both temporary servers were stopped afterward.

### Live microphone and speaker check — initial requirement

The instructor's audible verification cannot be completed by a headless or
mocked microphone. After restarting the student's normal Uvicorn process with
the existing `OPENAI_API_KEY`, the student must open
`http://127.0.0.1:5175/`, select a saved decision, select `Start voice`, and
allow microphone access. In one session, say exactly:

1. “What did the agents decide for this symbol?”
2. “What happened to the paper account?”

Compare each spoken reply with the selected read-only record shown on the page,
including whether an order/fill actually exists and the resulting cash and
position. Then select `End voice` and confirm both the page badge and browser
indicator show that the microphone was released. Record the words heard and
the selected decision ID here. This live-audio result was outstanding at this
stage and is completed in the live-session record below; all microphone,
provider, and audio checks above remain explicitly labeled when mocked.

### 2026-12-08 live startup HTTP 400 correction

The student's first real `Start voice` attempt acquired the microphone and
reached FastAPI, but OpenAI returned HTTP 400 before creating the session. A
fresh comparison with the official GPT-Live WebRTC guide found that the guide
validates `sdp.strip()` but sends the original `offer.sdp` unchanged. The local
backend instead assigned the stripped value and forwarded it, removing the
browser SDP's terminating CRLF. Because the earlier error handler discarded
the provider response body, this is the strongest code-level cause rather than
a recovered provider message from that first request.

`create_live_voice_session()` now validates without modifying the offer and
forwards the browser SDP byte-for-byte. HTTP failures also retain a bounded,
sanitized provider message while suppressing SDP, authorization, and bearer
content. The deterministic provider test now includes a trailing CRLF and
asserts that the exact value reaches `/v1/live/sessions`; it also verifies a
safe HTTP 400 message.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Python syntax | Parse the corrected provider and FastAPI route | `voice_session.py` and `main.py` compiled | Pass |
| Exact SDP preservation | Keep the browser offer unchanged through the backend | Trailing CRLF remained in the mocked OpenAI request | Pass — mocked provider |
| Safe HTTP detail | Make a future provider rejection actionable without exposing transport or credentials | Controlled HTTP 400 retained only `The supplied live session is invalid.` | Pass — mocked provider |
| Full voice backend verifier | Preserve read-only decision, filled outcome, route, and SQLite checks | Status `passed`; integrity `ok`; database hash unchanged | Pass |
| Frontend WebRTC cleanup verifier | Preserve success, permission denial, connection failure, and End cleanup | All four controlled cases passed | Pass — mocked browser APIs |
| Production build | Compile after the correction | Vite transformed 20 modules in 839 ms | Pass |

One combined command initially invoked the frontend verifier from `backend/`,
where that script does not exist. AutoLoop reran it from `frontend/`; the
verifier and production build passed. At this stage, the corrected live OpenAI
session still required a Uvicorn restart and another `Start voice` attempt.

### 2026-12-08 live microphone session — both questions passed

After restarting the corrected backend, the student successfully connected a
real microphone and speaker to GPT-Live for selected SQLite decision
`decision_10c5f8c3ded4439f8562198435b6a78e`. This was a **live provider and
live audio** check, not a mocked browser or provider result.

The student asked: “What did the agents decide for this symbol?” The audible
and transcribed answer was:

> For AAPL the analyst leaned toward a buy on an upward crossover, the reviewer
> rejected it due to insufficient snapshot or chart evidence, Python matched
> the upward crossover, but the final status stayed reviewer rejected. It was
> eligible false and analysis only with no paper execution.

The response matches the selected SQLite record: AAPL, analyst `buy`, reviewer
`reject_insufficient_evidence`, visual/Python upward crossover `match`, final
status `reviewer_rejected`, final eligibility false, and no linked paper
execution. The first required spoken answer therefore passes.

The student then asked in the same session: “What happened to the paper
account?” The audible and transcribed answer was:

> Nothing changed. The recorded paper outcome says analysis only with no linked
> execution, so the paper account stayed as-is.

This matches the record. The decision has no row in the paper automation
execution path and no linked order or fill; asking about the analysis therefore
left the simulated account unchanged. The second required spoken answer passes.

The student ended the same session. A direct browser-state audit showed
`MICROPHONE INACTIVE`, `Voice conversation ended. Microphone released.`, Start
enabled, End disabled, incoming audio paused, a nullish audio `srcObject`, and
no remaining media tracks. Both live transcripts remained on screen. This
confirms the browser released the microphone and closes the final Prompt 13
verification item. **Prompt 13 is complete.**

## 2026-12-08 candlestick and volume visibility correction

The supplied references showed a light TradingView-style price pane with
green/red candle bodies and wicks, plus either a direction-colored volume pane
or an explicit unavailable-volume message. The existing chart already used a
real `CandlestickSeries`, but a recorded one-price minute has
`open = high = low = close`. Lightweight Charts correctly rendered those
values as a one-pixel doji, which made the SMA line look like the only plotted
market series.

The UI now preserves every source timestamp and OHLCV value while adding a
thin, neutral display-only doji line for exact one-price minutes. The
selected-candle strip and inspector continue to show the unmodified values.
Non-flat Yahoo candles retain their true body and wick geometry. Every candle
uses its own close relative to its own open to determine green, red, or neutral
presentation, and each aligned volume bar copies that candle color; a missing
volume remains missing and no bar is invented. SMA overlays are thin, dashed, and translucent so price
action remains visually primary. The frozen chart image sent to the decision
boundary receives the same visible-doji treatment without changing its chart
context or calculations.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Production build | Compile the light chart, candle overlay, and capture path | Vite transformed 20 modules and built successfully in 766 ms | Pass |
| Browser candle rendering | One-price minutes must be visibly identifiable without inventing bodies | The browser rendered 22 neutral `doji-mark` lines and the selected quote strip showed the exact source OHLCV | Pass — recorded fixture |
| Volume alignment | Keep one volume bar aligned with each known-volume candle and copy its candle color | The browser showed aligned histogram bars whose colors matched their own-open/close candles | Pass — recorded fixture |
| Exact-value disclosure | Explain the visible doji treatment without implying changed market values | The page states that no body or movement is invented and that source OHLC values are unchanged | Pass |
| Null-volume behavior | Do not invent volume where the source has none | The component produces a transparent zero-height entry and shows an unavailable-volume notice when every value is null | Pass — code path |
| Full workstation SmokeTest | Preserve SMA math, chart PNG, review veto, paper fills, P&L, duplicate protection, and stop behavior | Playwright passed 1/1; PNG contained 48,337 bytes; SQLite integrity was `ok`; final account was $1,025 cash, 0 shares, and $25 realized P&L | Pass |
| Yahoo live data path | Keep the existing backend-aggregated Yahoo history/stream path intact | No backend, candle aggregation, source-selection, history, or stream code was changed; the same live component props drive the corrected display | Pass — regression scope |

The first SmokeTest attempt could not open a localhost probe under the
restricted command environment. AutoLoop reran the unchanged one-command test
with localhost access, and it passed. The browser used for visual inspection
was deliberately still running in `Recorded test input` / `Live Feed Off`
mode, so the screenshot evidence is labeled accordingly rather than being
misrepresented as a live Yahoo session.

### 2026-12-09 empty live chart diagnosis

The running dashboard showed `Yahoo Finance live`, `No observation yet`, and
`Live Feed Off`. The local FastAPI history response independently confirmed
`feed_status: "live feed off"` and an empty `items` array. The chart therefore
had no data to render; this was not a candlestick-series failure. The FastAPI
voice configuration remained active, so the process was not replaced from a
different shell that would lose the student's exported API key.

The normal startup command now sets `MARKET_FEED_MODE=yahoo` explicitly, which
overrides any previously exported `off` value. When an empty live chart is
paired with an off status, the chart now explains that Yahoo is disabled and
names the setting required for restart instead of displaying only a generic
waiting message.

Vite then rebuilt 20 modules successfully in 676 ms. A browser check confirmed
that the empty chart pane visibly displays `Yahoo feed is disabled` and the
explicit `MARKET_FEED_MODE=yahoo` restart instruction above the empty candle
inspector.

To prevent recurrence, `scripts/start-live` now provides the normal backend
entry point. It explicitly overrides feed mode to `yahoo`, defaults to the
separate ignored `yahoo-live.db`, reuses the approved Assignment 3 Python
environment, and inherits rather than stores any OpenAI credential. Replay and
controlled checks can still set their own modes independently.

`bash -n scripts/start-live` passed, the launcher was marked executable, and a
production Vite build transformed 20 modules successfully in 657 ms. No new
dependency or credential file was added.

## 2026-12-09 instructor candle-rule correction

The instructor references clarified that candle color is determined only by
that candle's close versus its own open. Green means `close > open`, red means
`close < open`, and equality is neutral; a move from the preceding close does
not set the color. High and low determine the wick endpoints. A volume bar has
no inherent direction: its height is the positive share count and, for this
activity, its display color copies the corresponding candle. The same rules
now drive both the interactive chart and the frozen PNG sent across the model
boundary.

Exact one-price minutes remain `open = high = low = close`. They are shown as
a thin neutral doji line, not a fabricated body. The rightmost forming candle
continues to update in place until its interval closes. Trend is not inferred
from one candle's color, and no double-top or double-bottom label is invented
from an unclear sequence.

The supplied seven-minute aggregation example was added to the deterministic
higher-timeframe verifier. Five-minute bars use the first open, maximum high,
minimum low, final close, and sum of known volumes; prices are never averaged.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Candle color | Compare each close with its own open | Browser fixture showed green O98/H106/L97/C100 and red O104/H106/L98/C100 candles | Pass — recorded fixture |
| Wick geometry | Reach the actual interval high and low | The same fixture visibly rendered upper and lower wicks at the stored extrema | Pass — recorded fixture |
| Volume semantics | Height is share count; color copies its candle | Known-volume green/red bars aligned with the corresponding green/red candles; neutral dojis used neutral bars | Pass — recorded fixture |
| One-price candle | Preserve equality without a false body | Two one-price minutes rendered as neutral `doji-mark` lines | Pass — recorded fixture |
| Instructor 5-minute example | Produce O100/H106/L99/C105/V900 for 9:30–9:35 | Deterministic Python verifier returned the exact completed candle | Pass |
| Next forming interval | Keep 9:35 and 9:36 separate and forming | Verifier returned O105/H107/L103/C104/V350 with `complete: false` | Pass |
| Frozen analysis chart | Apply the same body, wick, doji, and volume rules | Model-boundary PNG was valid and contained 47,368 bytes | Pass — recorded fixture |
| Production build | Compile both rendering paths | Vite transformed 20 modules and built successfully in 1.19 s | Pass |
| Full workstation SmokeTest | Preserve SMA, reviewed decisions, simulated fills, P&L, duplicate protection, and stop behavior | Playwright passed 1/1; SQLite integrity was `ok`; final account remained $1,025 cash, 0 shares, and $25 realized P&L | Pass |

## 2026-12-09 condensed candle inspector

The row of one button per candle timestamp was replaced with a single native
dropdown labeled `Inspect candle`. Its value is the selected candle's exact UTC
timestamp; the displayed option is the compact UTC time. Selecting an option
uses the existing selection path, so the chart crosshair, OHLCV inspector, SMA
values, configured indicators, and crossover signal continue to update
together. With no candles, the disabled control says that no times are
available.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Production build | Compile the dropdown and selection handler | Vite transformed 20 modules and built successfully in 1.13 s | Pass |
| Browser selection | Choose 14:34 from the dropdown | Inspector showed timestamp `2026-11-09T14:34:00Z`, O125/H130/L118/C120/V10 | Pass — recorded fixture |
| Downstream calculations | Preserve SMA and signal for the selected candle | SMA(2) 115.00, SMA(3) 106.67, confirmed upward crossover | Pass — recorded fixture |
| Full workstation SmokeTest | Preserve chart capture, review veto, simulated fills, P&L, duplicate protection, and stop behavior | Playwright passed 1/1; 47,368-byte frozen PNG remained valid; SQLite integrity was `ok` | Pass |

## 2026-12-09 focused workstation pages

The single long dashboard was divided into two hash-addressable application
pages without adding a routing dependency. `#chart-workstation` places the live
or replay candlestick chart and frozen snapshot beside the read-only OpenAI live
voice assistant. `#watchlist-agents` places the analyst/reviewer card beside the
saved chart assessment, with reviewed paper automation history and the
simulated account on the same page. The top navigation keeps both pages
available while preserving the in-memory feed, chart, agent, and voice state.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Production build | Compile the new page shell and responsive two-column layouts | Vite transformed 20 modules and built successfully in 774 ms | Pass |
| Chart page browser check | Show chart snapshot and voice assistant together | `#chart-workstation` visibly showed the chart/frozen evidence in the primary column and `Chart voice assistant` in the adjacent panel | Pass |
| Agents page browser check | Show watchlist agents and chart assessment together | `#watchlist-agents` visibly showed the reviewed automation dashboard, with `Watchlist agents` and `Chart assessment` cards on the page | Pass |
| Updated full workstation SmokeTest | Preserve navigation, chart capture, agent review, simulated fills, P&L, duplicate protection, and stop behavior | Playwright passed 1/1 in 6.6 s; the page-aware flow captured a valid 39,147-byte PNG, exercised the reviewer timeout, and finished with SQLite integrity `ok`, $1,025 cash, 0 shares, 3 fills, and $25 realized P&L | Pass |

## 2026-12-09 exclusive live Yahoo data

Normal Yahoo mode now filters every observation tagged `is_test_data` before
forming chart history, WebSocket snapshots, source labels, moving averages, or
configured indicators. Its initial source and receipt timestamps also ignore
test rows. Recorded fixtures remain available only when the backend is started
in explicit `recorded-test` mode or with the disposable `SMOKE_TEST_MODE=1`
boundary. The normal `scripts/start-live` launcher forces
`MARKET_FEED_MODE=yahoo` and uses the dedicated ignored `yahoo-live.db`. After
a stale exported `MARKET_DATABASE_PATH` caused one attempted restart to reuse
the temporary agent-review database, the launcher was hardened to ignore that
generic test override. An intentional live-database override now requires the
scoped `YAHOO_DATABASE_PATH` variable.

The running port 8010 process was not replaced automatically because the
agent's launcher environment does not contain the student's OpenAI key; doing
so would disable the existing agents and voice assistant. Restarting from the
student's credential-bearing terminal remains the activation step.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Mixed-database isolation | Yahoo mode must exclude test-tagged rows even when they exist in SQLite | The recorded fixture remained visible in `recorded-test` mode; reopening the same database in Yahoo mode returned `Yahoo Finance live`, no candle, and no test-derived last source time | Pass |
| First full SmokeTest cycle | Preserve the offline fixture workflow | Failed when the deliberately live-shaped SmokeTest view could no longer see fixtures | AutoLoop cycle 1 |
| SmokeTest correction | Keep the exception limited to explicit disposable test mode | `SMOKE_TEST_MODE=1` now permits fixture visibility without changing normal Yahoo mode | Pass |
| Full workstation SmokeTest | Preserve replay, chart capture, agents, simulated fills, P&L, duplicates, and stop behavior | Playwright passed 1/1 in 5.1 s; SQLite integrity was `ok`; final account was $1,025 cash, 0 shares, 3 fills, and $25 realized P&L | Pass |
| First live restart | Use the dedicated Yahoo database | The terminal's stale `MARKET_DATABASE_PATH` overrode the launcher and reused the temporary agent-review database | AutoLoop cycle 2 |
| Launcher correction | Prevent generic test paths from entering normal Yahoo startup | `bash -n scripts/start-live` passed; the launcher now ignores `MARKET_DATABASE_PATH` and accepts only the scoped `YAHOO_DATABASE_PATH` override | Pass |
| Running application | Replace the temporary test-backed server without losing the OpenAI key | Code is ready; stop process 49433 and restart in the terminal where `OPENAI_API_KEY` is exported | User action required |

## 2026-12-09 live chart status and scale corrections

The highlighted chart was using real Yahoo observations. The first stored
minute had no earlier cumulative-volume observation, so its minute volume could
not be derived. The selected first completed candle was also in the warm-up
period: SMA(5) needs five completed closes and SMA(20) needs twenty, and a
crossover cannot be confirmed until both averages exist at consecutive
completed candles. These states now name the missing requirement instead of
showing generic `Unknown` or `Unavailable` labels.

The visually flat candles were a separate rendering bug. The saved rolling
range value (about 0.19) shared the same price scale as AAPL (about $351), which
forced the chart to span nearly zero through $351. Non-price configured
indicators now render in a separate pane in both the interactive chart and the
frozen PNG; configured SMA lines remain on the candle-price pane.

The voice badge now says `Decision required` when the Yahoo database contains
no saved decision, `Ready · microphone off` after a decision is selected, and
`Microphone active` only during a user-started live session. The UI explains
that microphone access remains off until the user chooses Start voice and
allows browser access; it is not activated automatically.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Live Yahoo source | Continue receiving only Yahoo observations | Browser showed `Yahoo Finance live`, upstream `Live`, and FastAPI stream `connected` | Pass |
| Candle price scale | Rolling range must not compress $351 candles | Browser showed distinct green/red bodies and wicks on a $351.40–$351.80 price scale; `Range 2` was labeled as a separate pane | Pass |
| SMA warm-up | Explain selected first candle requirements | 17:32 UTC displayed `Needs 4 more closes`, `Needs 19 more closes`, and `Waiting for both SMAs` | Pass |
| Volume provenance | Do not invent first-minute volume | 17:32 UTC displayed `Unavailable — source baseline missing`; later candles displayed derived share counts | Pass |
| Voice safety and guidance | Do not activate microphone before a saved decision and user gesture | With no saved Yahoo decision, browser showed `Decision required`, disabled Start voice, and the explicit prerequisite | Pass |
| Production build | Compile the pane and status changes | Vite transformed 20 modules and built successfully in 814 ms | Pass |
| Full workstation SmokeTest | Preserve replay, chart capture, agents, simulated fills, P&L, duplicate protection, and stop behavior | Playwright passed 1/1 in 5.8 s; SQLite integrity was `ok`; final account remained $1,025 cash, 0 shares, 3 fills, and $25 realized P&L | Pass |

## 2026-12-09 collapsible decision log

The paper-automation decision history is now a native disclosure section that
is collapsed by default. Its summary retains the reviewed-run count and changes
between Show and Hide labels. A persistent explanation distinguishes a skipped
review from a failed run: the review completed, but an analyst, reviewer, or
deterministic Python safeguard intentionally prevented a simulated order.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Production build | Compile the disclosure markup and styles | Vite transformed 20 modules and built successfully | Pass |
| Browser disclosure check | Open the log, show its decision traces, then close it again | Browser reported `open` with visible traces, then no `open` attribute with hidden traces; the final summary showed `Decision log`, `20 reviewed runs`, and `Show log` | Pass |
| Skipped explanation | Clarify that a safeguard can intentionally create no order | The automation panel displayed `Skipped is a safe outcome`; the highlighted run showed analyst `WAIT`, reviewer `accept`, Python `chart ineligible`, and an unchanged $1,000 cash / 0-share account | Pass |
| Full workstation SmokeTest | Preserve chart math, capture, reviewer safeguards, simulated fills, P&L, duplicate protection, and stop behavior | Playwright passed 1/1 in 9.5 s; SQLite integrity was `ok`; final account was $1,025 cash, 0 shares, 3 fills, and $25 realized P&L | Pass |

## 2026-12-09 historical SMA strategy backtest

The new read-only backtest runs a long-only SMA crossover strategy over
recorded SQLite observations in their original receipt order. Only completed
candles enter the two averages. An upward crossover while flat schedules a
fixed whole-share buy, and a downward crossover while long schedules a full
close. The fill uses the next completed candle's open, so the decision never
uses a future price. A signal at the end of the selected range remains visibly
unfilled. The run does not modify observations or the separate paper account.

Deterministic command:

```bash
cd '/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_sma_backtest --database /tmp/sma-backtest.db
```

| Check | Expected | Observed | Status |
|---|---|---|---|
| Trusted SMA example | SMA(2)/SMA(3) signals use the supplied close sequence and completed candles only | Upward at 14:34 and downward at 14:36; the forming candle was ignored | Pass |
| Execution timing | Decide at the signal close and fill at the next completed candle open | Bought 10 at $7 at 14:35 and sold 10 at $10 at 14:37 | Pass |
| Known accounting | Starting $1,000 should end at $1,030 | $30 realized, $0 unrealized, 3.00% return, 6.00% maximum drawdown, one winning round trip, 100% win rate | Pass |
| Batch versus incremental | Pure batch calculation and SQLite receipt-order replay should match | Signals, trades, equity curve, and performance were identical | Pass |
| Read-only behavior | Backtest must not alter recorded data | Observation count remained 9 before and after the run | Pass |
| First browser cycle | Exercise the new page through the full workstation fixture | The page retained its earlier end bound and selected only five completed candles, so no crossover occurred | AutoLoop cycle 1 |
| Fixture range correction | Select the complete 14:30–14:41 range explicitly | Performance matched $1,075 ending equity and 7.50% return; a test locator stopped before the trades table | AutoLoop cycle 2 |
| Final browser SmokeTest | Show performance, trades, pending signal, and preserve the paper account | Playwright passed 1/1 in 5.9 s with 3 fills, $1,075 ending equity, 7.50% return, and one unfilled final signal; paper state stayed $1,025 cash, 0 shares, and 3 fills; SQLite integrity was `ok` | Pass |
| Production build | Compile the new page without a dependency change | Vite transformed 20 modules and built successfully in 727 ms | Pass |

## 2026-12-09 typed read-only workstation chatbot

The chart workstation now includes a typed assistant beside the live voice
panel. `POST /api/chat` assembles bounded facts from query-only SQLite reads:
recent candles, completed-candle SMA values and confirmed crossover, the
simulated account, recent orders and fills, P&L, execution assumptions, and an
optional selected saved decision. The chat path imports no paper action or
automation function and exposes no order tool. Conversation history stays in
the browser and is bounded to eight prior messages per request.

Normal mode uses OpenAI's recommended
[Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create)
with `OPENAI_CHAT_MODEL` (default `gpt-6.1-terra`). The controlled provider is
accepted only while `SMOKE_TEST_MODE=1`; it makes provider-independent browser
and failure checks repeatable. No dependency, manifest, or lockfile changed.

Deterministic command:

```bash
cd '/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4/backend'
PYTHONDONTWRITEBYTECODE=1 \
  '/Users/isabellegerhart/Documents/ChatGPT/assignment-3/backend/.venv/bin/python' \
  -m scripts.verify_chat_assistant
```

| Check | Expected | Observed | Status |
|---|---|---|---|
| Grounding boundary | Send current market, SMA, account, trade/P&L, and selected-decision facts | Capturing provider received recorded AAPL candles, available SMA(2)/SMA(3), two filled orders, $2 realized P&L, and the requested decision ID | Pass — controlled provider |
| Responses boundary | Send stateless, non-stored input and extract typed output without leaking the key | Mocked HTTPS request targeted `/v1/responses`, set `store: false`, carried the bounded instructions/history, parsed `output_text`, and kept the verification key out of the body | Pass — mocked provider transport |
| Read-only database | A question cannot change any persisted state | Full account payload and SHA-256 database digest were identical before and after the answer | Pass |
| Provider failures | Surface timeout and malformed output without trading | Both controlled failures raised their distinct typed-chat errors; database stayed unchanged | Pass — controlled provider |
| Input validation | Reject an empty question before a provider call | Blank question returned the expected validation error | Pass |
| Production build | Compile text transcript, composer, examples, grounding label, and responsive assistant column | Vite transformed 20 modules and built successfully in 849 ms | Pass |
| Full browser SmokeTest | Ask after three fills and prove the account is unchanged | Playwright passed 1/1; answer showed $1,025 cash, 0 AAPL shares, 3 orders/fills, and $25 realized P&L; direct state remained identical and SQLite integrity was `ok` | Pass — controlled provider |

Live OpenAI typed-chat output has not yet been demonstrated. That remaining
live-provider observation requires restarting Uvicorn from the terminal that
already exports `OPENAI_API_KEY`, asking one question in the typed panel, and
recording the displayed provider/model and answer. The deterministic checks do
not relabel their controlled answer as live-provider evidence.

## 2026-12-09 metric sizing and indicator removal

The selected-candle inspector now lays out OHLCV across a full-width metric row
and SMA/signal values across a second row. Cards have no fixed height, wrap long
values safely, and retain their existing two-column mobile breakpoint. A
multi-digit share count or longer signal message therefore expands its card
instead of crossing the border.

Every configured indicator now has a Remove control in both its visible chart
value card and its saved-configuration card. FastAPI deletes only when the
integer ID belongs to the supplied symbol and timeframe, then Vue removes the
matching plotted series immediately. Market observations and other indicator
configurations are not changed.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Metric containment | Complete OHLCV, SMA, and signal text remains inside every card | Browser checked all eight cards: each was at least 70 px wide and had no horizontal or vertical overflow | Pass |
| Scoped delete | Wrong symbol/timeframe cannot delete an indicator | Backend returned the chart-scoped not-found error and retained both saved configurations | Pass |
| Persisted removal | Delete Range 2 while preserving Range 3 | SQLite reopened with only Range 3; repeating the Range 2 deletion returned not found | Pass |
| Browser removal | Remove the plotted Smoke SMA from its chart value card | Card and series disappeared, success feedback named AAPL 1 minute, and `GET /api/indicators` returned an empty list | Pass — recorded fixture |
| Production build | Compile responsive metric layout and both Remove controls | Vite transformed 20 modules and built successfully in 923 ms | Pass |
| Full workstation SmokeTest | Preserve chart capture, review safeguards, simulated fills, typed chat, backtest, and SQLite integrity | Playwright passed 1/1 in 8.8 s; final account remained $1,025 cash, 0 shares, 3 fills, and $25 realized P&L | Pass |

### Running-checkout correction

After implementation, the browser still showed no Remove button because the
live processes were not serving this Git checkout. `lsof` identified Node PID
68118 with working directory
`/Users/isabellegerhart/ETI 402 Assignments/Assignment 4/frontend` and Python PID
68095 with the matching old backend directory. The current tracked source at
`/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4` contains both
Remove controls and passed the isolated browser check. README launch commands
now point only to the tracked folder. The existing services were not killed by
automation because the backend inherited a user-held OpenAI key; restarting
from that same credential-bearing terminal is the safe activation step.

## 2026-12-10 ivory and baby-blue interface refresh

The workstation now uses Roboto as its primary typeface, an ivory page and
card foundation, very-light baby-blue accents and borders, and navy headings
and primary controls. The same colors extend through the live chart canvas,
inspectors, tables, forms, text assistant, voice assistant, automation, and
backtest. Green/red remain limited to market direction and explicit semantic
states. Redundant eyebrow labels, repeated success validation text, and long
helper paragraphs were removed or shortened; source, status, simulation,
calculation, and safeguard evidence remains visible.

Visual inspection also found that returning from another page could leave the
chart sized from its hidden state. The chart now exposes a layout refresh that
Vue calls after the Chart workstation page becomes visible. The final browser
screenshot showed both the frozen evidence chart and the live chart populated
after page navigation.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Computed theme | Roboto first in the font stack, ivory body, navy heading | Browser reported `Roboto`, `rgb(255, 250, 240)`, and `rgb(23, 50, 77)` | Pass |
| Visual inspection | Consistent ivory/baby-blue/navy cards and controls without a blank chart after navigation | Full-page Playwright screenshot showed the chart, assistants, metrics, and controls in the shared palette | Pass |
| Production build | Compile the refreshed Vue/CSS bundle | Vite transformed 20 modules and built successfully in 756 ms | Pass |
| Full workstation SmokeTest | Preserve chart math, removal, AI safeguards, simulated accounting, typed chat, backtest, and database integrity | Playwright passed 1/1 in 7.4 s; SQLite remained `ok` with $1,025 cash, 0 shares, 3 fills, $25 realized, and $0 unrealized P&L | Pass |

The Roboto stylesheet is loaded from Google Fonts with Arial/Helvetica
fallbacks, so the interface remains readable if that hosted font is
temporarily unavailable. No package dependency or lockfile changed.

## 2026-12-10 assistant panel text cleanup

Six user-selected captions were removed from the chart workstation: the typed
assistant eyebrow, typed grounding footer, voice assistant eyebrow, connected
status sentence, live session identifier, and selected indicator-type
description. Voice connection/session values and typed grounding facts remain
inside application state; controls, transcripts, microphone status badge,
provider errors, and read-only behavior are unchanged.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Removed markup | None of the six selected text containers is rendered | Playwright asserted zero matching chat label, voice label, grounding, status, session-ID, and indicator-description elements | Pass |
| Production build | Compile after removing the presentation text | Vite transformed 20 modules and built successfully in 829 ms | Pass |
| Full workstation SmokeTest | Preserve chart, AI review, simulated accounting, typed chat, backtest, and database behavior | Playwright passed 1/1 in 7.3 s; SQLite integrity remained `ok` with the expected $1,025 cash and $25 realized P&L | Pass |

## 2026-12-10 Watchlist agents dashboard organization

The agents page now follows the instructor reference layout: a compact monitor
panel, a five-column scanner watchlist beside the selected chart assessment,
and a general activity log across the bottom. The selected instrument uses its
two latest completed closes. MSFT, NVDA, AMD, and SPY remain visible as explicit
`Not loaded` / `Missing` rows so the scanner keeps the requested five-row form
without fabricating market values. The prior account, order, P&L, snapshot,
model, reviewer, and image-analysis evidence remains available inside one
collapsed detailed-records section.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Scanner format | Ticker, Close 1, Close 2, Change, and Scanner across five rows | Browser asserted the five exact column labels and five ticker rows | Pass |
| Page composition | Scanner left, assessment right, activity log below | Bounding-box checks confirmed a shared top row and lower full-width log | Pass |
| Chart assessment | Show the selected action and saved chart evidence | Controlled review displayed BUY with confidence 1.00, the frozen five-candle chart, reviewer accept, Python validated, and visual/Python match | Pass — controlled provider |
| Visual inspection | Match the clean card/table hierarchy of the supplied reference | Full-page screenshot confirmed the compact controls, side-by-side cards, collapsed detail section, and row-based activity log | Pass |
| Production build | Compile the reorganized page without a dependency change | Vite transformed 20 modules and built successfully in 968 ms | Pass |
| Full workstation SmokeTest | Preserve all prior chart, agent, automation, accounting, chat, backtest, and SQLite behavior | Playwright passed 1/1 in 8.5 s; final database integrity remained `ok` | Pass |

