# Assignment 4 — Part 4.3 Report: AI-Assisted Automated Trading and Interaction

## Submission

- **GitHub repository:** [github.com/Isabellegerhart11/402-Assignment-4](https://github.com/Isabellegerhart11/402-Assignment-4)
- **Submitted implementation commit:** [`82ed1db69068be35713b9317b4ca9802eab6a961`](https://github.com/Isabellegerhart11/402-Assignment-4/commit/82ed1db69068be35713b9317b4ca9802eab6a961)
- **30-second to 1-minute demonstration video:** **PENDING — add an accessible video link before submitting this file to Canvas.**
- **Existing GitHub Actions evidence:** [Workstation SmokeTest run 48430755854](https://github.com/Isabellegerhart11/402-Assignment-4/actions/runs/48430755854). A new run is required after the Part 4.3 commit is pushed.

All market orders, fills, positions, balances, and profit or loss shown by this project are simulated. The application has no brokerage connection and no path for placing a real order.

## Completed work

### Decision API

FastAPI exposes an immutable decision boundary. `POST /api/decision-snapshots` first saves the completed candle, SMA values, confirmed crossover, simulated cash and position, configured order size, and receipt-time-visible market evidence. `POST /api/decisions` then submits that saved context to an AI provider for a typed action: `buy`, `sell`, `hold`, `wait`, or `close`.

The model response is not trusted as an order. Python validates the response type, snapshot eligibility, available cash, existing position, requested quantity, completed-candle crossover, and long-only strategy rules. Timeouts, malformed answers, missing configuration, missing input, ineligible snapshots, reviewer failures, and backend rejections are stored as distinct outcomes. The dashboard shows the analyst proposal, explanation, confidence, provider/model, reviewer verdict, Python checks, and final eligibility.

The chart-assessment path adds vision evidence. Vue freezes the chart at the selected completed candle and produces a PNG containing candles, volume, SMA lines, and crossover markers. The backend validates the PNG and its symbol, interval, cutoff, and snapshot ID before sending the actual image and the same immutable facts to the model. The visual crossover is compared with the independent Python result. Unreadable evidence, insufficient evidence, a context mismatch, or conflicting visual/Python signals makes the decision ineligible.

### Automated simulated trading bot

The reviewed-paper automation connects eligible decisions to the existing simulated account. On each new completed candle, the workstation can freeze a chart, request an analyst decision, obtain a separate reviewer verdict, and apply Python's final account and SMA-strategy checks. An upward crossover supports a buy while flat. A downward crossover supports a sell or close while long, or wait while flat. No crossover supports hold while long or wait while flat.

Only a fresh decision with matching symbol and interval, sufficient chart evidence, reviewer acceptance, Python validation, and an active automation session can create a simulated order. `hold` and `wait` create no order. Recorded test input is blocked from the normal account unless a disposable verification flag is explicitly enabled. Repeated decisions are deduplicated, late responses after Stop are skipped, and cash and shares are rechecked before a fill.

An approved order remains pending until the next eligible market observation. The eventual fill, account balances, position, P&L row, and originating decision ID are written atomically in SQLite. The Watchlist agents page shows whether each decision was applied or skipped, why it was handled that way, and the resulting simulated account. A general activity log makes the sequence from scanner evidence through decision and outcome visible.

### AI-assisted interaction

The workstation includes all three required interaction modes:

1. **Grounded typed chatbot.** `POST /api/chat` receives bounded workstation facts: recent candles, completed-candle SMA values and confirmed crossover, the simulated account, recent orders and fills, current/recent P&L, execution assumptions, and an optional selected decision. The endpoint opens SQLite in read-only/query-only mode, exposes no order tool, does not persist the conversation, and cannot create or alter a simulated trade. Normal mode uses the OpenAI Responses API; failures remain visible and leave account state unchanged.
2. **Vision-language chart interpretation.** The model receives the frozen chart PNG and matching immutable snapshot. Named answers cover the action, perceived crossover, and evidence sufficiency. Python independently compares the visual conclusion with calculated chart facts before automation eligibility is possible.
3. **Two-way live audio.** After the user selects a saved decision, the page shows its analyst, reviewer, Python, paper-outcome, and account context before requesting microphone access. The browser uses WebRTC for microphone input and assistant audio output. FastAPI exchanges the browser SDP offer with OpenAI's live-session endpoint while keeping the API key on the server. End, permission denial, provider failure, or disconnect closes the peer connection and releases the microphone.

The typed and voice assistants are read-only explanations of workstation data. Asking a question cannot place even a simulated order.

## Complete decision-to-outcome path

The deterministic end-to-end demonstration uses a disposable account and clearly labeled recorded input:

1. Recorded market observations form completed AAPL one-minute candles.
2. Python calculates the short and long SMAs and confirms an upward crossover.
3. Vue captures the chart at that candle and saves the matching immutable snapshot.
4. A controlled analyst proposes `BUY`; a separate controlled reviewer accepts it.
5. Python confirms the account, SMA strategy, chart evidence, and order eligibility.
6. The bot records one pending simulated order without changing cash prematurely.
7. The next eligible observation fills one share at $140.
8. The account changes from $1,000 cash and zero shares to $860 cash and one AAPL share, with the fill and P&L record linked to the originating decision.

The same verifier proved that repeating the decision produced no duplicate fill, a reviewer veto was skipped, and a result arriving after Stop was skipped.

Separate live-provider observations are kept distinct from controlled verification. A live OpenAI Decisions request returned `WAIT` with confidence 0.93 and correctly left the account unchanged. A live chart-image request returned `BUY` and identified an upward crossover, but judged the image evidence insufficient; Python therefore marked it chart-ineligible and did not execute it. A real OpenAI live-audio session connected the browser microphone and speaker and correctly answered what the agents decided and what happened to the paper account.

## Key design decisions

- **Immutable evidence first:** market, indicator, and simulated-account context is saved before a model call so later updates cannot silently change the decision basis.
- **Completed candles only:** unfinished candles do not contribute to confirmed SMA crossovers or automated decisions.
- **Independent checks:** analyst, reviewer, visual assessment, Python indicator logic, and account eligibility are recorded separately.
- **Python is the final authority:** an AI response can propose an action but cannot bypass typed validation, the SMA strategy, chart-evidence checks, account limits, freshness checks, or session state.
- **Analysis and execution are separate:** manual chart questions and both assistants are read-only. Only the reviewed automation path can call the simulator.
- **Simulated-only boundary:** no brokerage API, real-money credential, or real-order endpoint exists.
- **Idempotent and atomic accounting:** duplicate decisions are handled once, while a fill and its resulting balances/P&L are persisted together.
- **Secrets remain server-side:** OpenAI keys are read from the backend environment and are not placed in source, SQLite, browser storage, or the WebRTC response.
- **Explicit failure states:** unavailable services, invalid responses, insufficient evidence, stale decisions, reviewer vetoes, and stopped sessions are displayed instead of being converted into guessed actions.

## Verification results

The following current checks were run on December 10, 2026.

| Area | Verification result | Evidence type |
|---|---|---|
| Decision API | Eligible typed proposal validated; timeout, malformed answer, missing provider configuration, missing input, and ineligible snapshot produced distinct statuses; paper account stayed untouched; SQLite integrity `ok` | Controlled/mock provider and local SQLite |
| Vision decision | PNG bytes and SHA-256 matched provider input and saved file; upward visual/Python comparison matched; conflict, unreadable, insufficient, malformed, invalid-image, and context-mismatch cases were rejected; zero orders created | Controlled/mock provider and saved PNG |
| Agent review | One call per analyst and reviewer; both roles received the same snapshot and PNG; accept, rejection, timeout, and unaffordable-account cases produced the expected final statuses | Controlled/mock provider |
| Reviewed automation | Approved decision created one order and one fill; fill/P&L/decision links were atomic; ending state was $860 cash and one share; duplicate, veto, and Stop cases created no extra fill | Disposable simulated account |
| Typed chat | Context contained candles, SMAs, simulated account, orders, fills, P&L, and selected decision; timeout, malformed response, and blank input were handled; complete database hash was unchanged | Controlled/mock provider and read-only SQLite |
| Live voice backend | Selected-decision summary, session boundary, missing-key rejection, read-only database hash, and SQLite integrity all passed | Mocked provider exchange |
| Live voice frontend | WebRTC offer/answer ordering, incoming audio, transcription, denied permission, failed exchange cleanup, End, and microphone release all passed | Mocked browser APIs |
| Production build | Vite transformed 20 modules and completed successfully | Local build |
| Full browser SmokeTest | Playwright passed 1/1 in 7.9 seconds; it verified the chart-image boundary, reviewer timeout, simulated fills/P&L, typed chat, backtest isolation, and final SQLite integrity | Real browser with offline fixtures |

The final SmokeTest account contained $1,025 cash, zero shares, three fills, $25 realized P&L, and $0 unrealized P&L. SQLite integrity was `ok`. Veto, duplicate, and Stop safeguards added no unauthorized fill.

The automated checks intentionally do not contact Yahoo or OpenAI. This makes them repeatable and safe for GitHub Actions. Live-provider observations are documented separately and are not relabeled as mock-test evidence.

## Remaining limitations and required submission actions

- **Final CI confirmation follows the push.** The submitted implementation is identified above. Confirm that the GitHub Actions SmokeTest for the submitted branch completes successfully before uploading the report to Canvas.
- **The video link is still required.** Record one accessible 30-second to 1-minute video and replace the pending video text before uploading `report.md` to Canvas.
- **Live typed chat has not yet been recorded as live-provider evidence.** Its deterministic grounding and read-only boundary pass, but the verification log still lists a live OpenAI typed-chat question as outstanding.
- **No single live-provider run has produced an approved automated fill.** Live model decisions correctly produced WAIT or were blocked for insufficient visual evidence. The complete executed path is demonstrated with controlled provider responses and disposable recorded input.
- **External services remain variable.** Yahoo and OpenAI can be delayed, unavailable, rate-limited, or change behavior. The app reports these states but cannot guarantee provider availability.
- **The bot is a classroom simulator.** It is long-only, uses whole shares and a fixed order size, and does not model commissions, spread, slippage, market impact, taxes, margin, short selling, or production security/operations.
- **Model output is not proof of profitability.** AI explanations and image interpretation can be wrong; Python safeguards reduce execution risk but do not predict future returns.

## Supporting documentation and evidence

- [Project README and operating instructions](https://github.com/Isabellegerhart11/402-Assignment-4/blob/main/README.md)
- [Detailed verification log](https://github.com/Isabellegerhart11/402-Assignment-4/blob/main/docs/verification.md)
- [Design and data pipeline](https://github.com/Isabellegerhart11/402-Assignment-4/blob/main/docs/design-pipeline.md)
- [Decision API, chart vision, and independent agent-review implementation](https://github.com/Isabellegerhart11/402-Assignment-4/blob/main/backend/decision_api.py)
- [Reviewed paper-automation implementation](https://github.com/Isabellegerhart11/402-Assignment-4/blob/main/backend/paper_automation.py)
- [Grounded typed-chat implementation](https://github.com/Isabellegerhart11/402-Assignment-4/blob/main/backend/chat_assistant.py)
- [Live voice backend](https://github.com/Isabellegerhart11/402-Assignment-4/blob/main/backend/voice_session.py)
- [Browser WebRTC conversation module](https://github.com/Isabellegerhart11/402-Assignment-4/blob/main/frontend/src/voiceConversation.js)
- [Real-browser workstation SmokeTest](https://github.com/Isabellegerhart11/402-Assignment-4/blob/main/frontend/tests/workstation.smoke.spec.js)
- [One-command local SmokeTest](https://github.com/Isabellegerhart11/402-Assignment-4/blob/main/scripts/smoke-test)
- [GitHub Actions workflow](https://github.com/Isabellegerhart11/402-Assignment-4/blob/main/.github/workflows/smoke-test.yml)
- [Existing successful GitHub Actions run](https://github.com/Isabellegerhart11/402-Assignment-4/actions/runs/48430755854)
