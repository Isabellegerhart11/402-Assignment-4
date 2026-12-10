import csv
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from chat_assistant import (
    ChatConfigurationError,
    ChatProviderError,
    ChatProviderTimeout,
    answer_chat_question,
    chat_configuration,
)
from decision_api import (
    ProviderConfigurationError,
    create_snapshot,
    get_chart_image_path,
    list_decisions,
    list_snapshots,
    request_decision,
)
from live_market import (
    SUPPORTED_TIMEFRAMES,
    ClientSubscription,
    LiveMarketService,
    live_candle_items,
    source_label,
    test_data_enabled,
)
from market_candles import parse_utc, utc_text
from indicator_config import (
    IndicatorConfigurationNotFound,
    IndicatorNameConflict,
    create_indicator_configuration,
    delete_indicator_configuration,
    list_indicator_configurations,
)
from market_indicators import (
    calculate_configured_indicators,
    calculate_moving_averages,
    indicator_type_catalog,
    validate_sma_windows,
)
from market_replay import ReplaySelection, ReplayService, replay_options as list_replay_options
from sma_backtest import run_historical_sma_backtest
from paper_trading import (
    RequestIdConflict,
    execute_paper_action,
    get_paper_account,
    process_market_observation,
    record_completed_candle_valuation,
    utc_now as paper_utc_now,
)
from paper_automation import (
    DEFAULT_STRATEGY,
    apply_reviewed_decision,
    get_active_automation,
    list_automation_executions,
    record_automation_skip,
    start_automation,
    stop_automation,
)
from market_timeframes import derive_timeframe_candles, displayed_time_for_minutes
from voice_session import (
    VoiceConfigurationError,
    VoiceDecisionNotFound,
    VoiceProviderError,
    create_live_voice_session,
    get_voice_decision_summary,
    voice_configuration,
)


CANDLE_FIELDS = ("timestamp", "open", "high", "low", "close", "volume")
HISTORY_PATH = Path(__file__).resolve().parent / "data" / "sample-candles.csv"


live_market = LiveMarketService()


@asynccontextmanager
async def lifespan(application: FastAPI):
    yield
    await live_market.stop()


app = FastAPI(title="Assignment 4 Market Workstation", lifespan=lifespan)


def require_smoke_test_mode() -> None:
    """Keep deterministic control routes unavailable during normal use."""
    if os.environ.get("SMOKE_TEST_MODE", "").strip() != "1":
        raise HTTPException(status_code=404, detail="Not found")


@app.get("/api/health")
def health() -> dict[str, str]:
    """Return the minimal status used to verify frontend-to-backend routing."""
    return {"status": "ok"}


@app.post("/api/test/provider")
def configure_smoke_test_provider(payload: dict[str, Any]):
    """Set the next deterministic provider behavior for the browser smoke test."""
    require_smoke_test_mode()
    action = str(payload.get("action", "wait")).strip().lower()
    verdict = str(payload.get("review_verdict", "accept")).strip().lower()
    review_failure = str(payload.get("review_failure", "")).strip().lower()
    evidence = str(payload.get("chart_evidence", "sufficient")).strip().lower()
    crossover = str(payload.get("chart_crossover", "")).strip().lower()
    order_size = payload.get("order_size", 1)
    if action not in {"buy", "sell", "close", "hold", "wait"}:
        raise HTTPException(status_code=422, detail="unsupported controlled action")
    if verdict not in {
        "accept",
        "reject_insufficient_cash",
        "reject_signal_conflict",
        "reject_position_conflict",
        "reject_insufficient_evidence",
    }:
        raise HTTPException(status_code=422, detail="unsupported controlled review verdict")
    if review_failure not in {"", "timeout", "malformed"}:
        raise HTTPException(status_code=422, detail="unsupported controlled review failure")
    if evidence not in {"sufficient", "insufficient"}:
        raise HTTPException(status_code=422, detail="unsupported controlled evidence status")
    if crossover not in {"", "none", "upward", "downward", "unreadable"}:
        raise HTTPException(status_code=422, detail="unsupported controlled crossover")
    if isinstance(order_size, bool) or not isinstance(order_size, int) or order_size <= 0:
        raise HTTPException(status_code=422, detail="order_size must be a positive whole number")

    os.environ["DECISION_PROVIDER_MODE"] = "controlled-test"
    os.environ["DECISION_TEST_CHOICE"] = action
    os.environ["DECISION_TEST_REVIEW_VERDICT"] = verdict
    os.environ["DECISION_TEST_REVIEW_FAILURE"] = review_failure
    os.environ["DECISION_TEST_CHART_EVIDENCE"] = evidence
    os.environ["DECISION_TEST_CHART_CROSSOVER"] = crossover
    os.environ["PAPER_ORDER_SIZE"] = str(order_size)
    return {
        "mode": "controlled-test",
        "action": action,
        "review_verdict": verdict,
        "review_failure": review_failure or None,
        "chart_evidence": evidence,
        "chart_crossover": crossover or "snapshot",
        "order_size": order_size,
    }


@app.post("/api/test/market-observations")
async def deliver_smoke_test_observation(payload: dict[str, Any]):
    """Deliver one labeled recorded observation through the real market service."""
    require_smoke_test_mode()
    try:
        source_time = utc_text(parse_utc(str(payload.get("time", ""))))
        price = float(payload.get("price"))
        day_volume = int(payload.get("day_volume"))
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail="time, price, and day_volume are required") from error
    if price <= 0 or day_volume < 0:
        raise HTTPException(status_code=422, detail="price must be positive and volume non-negative")
    recording = await live_market.process_source_message(
        {
            "id": live_market.symbol,
            "time": source_time,
            "price": price,
            "day_volume": day_volume,
            "test_data_label": "RECORDED TEST INPUT",
        },
        is_test_data=True,
    )
    return {
        "recording": recording,
        "paper_account": get_paper_account(live_market.database_path, symbol=live_market.symbol),
    }


@app.get("/api/test/state")
def smoke_test_state():
    """Read deterministic SQLite evidence for the browser smoke test."""
    require_smoke_test_mode()
    account = get_paper_account(live_market.database_path, symbol=live_market.symbol)
    with sqlite3.connect(live_market.database_path) as connection:
        connection.row_factory = sqlite3.Row
        counts = {
            table: int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for table in (
                "market_observations",
                "paper_orders",
                "paper_fills",
                "paper_automation_executions",
                "model_decisions",
            )
        }
        duplicate_repeats = int(
            connection.execute(
                "SELECT COALESCE(SUM(duplicate_count), 0) FROM market_observations"
            ).fetchone()[0]
        )
    return {
        "database_path": str(live_market.database_path),
        "counts": counts,
        "duplicate_repeats": duplicate_repeats,
        "paper_account": account,
    }


@app.get("/api/paper/account")
def paper_account(symbol: str = "AAPL"):
    """Return the persisted local paper account, positions, orders, and fills."""
    try:
        return get_paper_account(live_market.database_path, symbol=symbol)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/paper/actions")
def paper_action(payload: dict[str, Any]):
    """Route manual and future decision-agent actions through one executor."""
    try:
        return execute_paper_action(
            live_market.database_path,
            request_id=payload.get("request_id"),
            action=str(payload.get("action", "")),
            symbol=str(payload.get("symbol", "")),
            quantity=payload.get("quantity"),
        )
    except RequestIdConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/paper/automation")
def paper_automation_status(
    symbol: str,
    timeframe: str,
    strategy: str = DEFAULT_STRATEGY,
):
    """Return the active automation session and its latest durable traces."""
    try:
        return {
            "session": get_active_automation(
                live_market.database_path,
                symbol=symbol,
                timeframe=timeframe,
                strategy=strategy,
            ),
            "executions": list_automation_executions(
                live_market.database_path,
                symbol=symbol,
                timeframe=timeframe,
                limit=20,
            ),
        }
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/paper/automation/start")
def start_paper_automation(payload: dict[str, Any]):
    """Enable one restart-safe, simulated automation session."""
    try:
        return start_automation(
            live_market.database_path,
            symbol=str(payload.get("symbol", "")),
            timeframe=str(payload.get("timeframe", "")),
            strategy=str(payload.get("strategy") or DEFAULT_STRATEGY),
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/paper/automation/stop")
def stop_paper_automation(payload: dict[str, Any]):
    """Disable the session and cancel any not-yet-filled automated order."""
    try:
        return stop_automation(
            live_market.database_path,
            session_id=str(payload.get("session_id", "")),
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/paper/automation/apply")
def apply_paper_automation_decision(payload: dict[str, Any]):
    """Apply an eligible chart-grounded analyst/reviewer result at most once."""
    try:
        return apply_reviewed_decision(
            live_market.database_path,
            session_id=str(payload.get("session_id", "")),
            decision_id=str(payload.get("decision_id", "")),
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/paper/automation/skips")
def record_paper_automation_skip(payload: dict[str, Any]):
    """Persist a completed-candle analysis failure without creating an order."""
    try:
        return record_automation_skip(
            live_market.database_path,
            session_id=str(payload.get("session_id", "")),
            candle_timestamp=str(payload.get("candle_timestamp", "")),
            reason=str(payload.get("reason", "")),
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/decision-snapshots")
def decision_snapshots(
    symbol: str | None = None,
    timeframe: str | None = None,
    limit: int = 20,
):
    """Return immutable snapshots without contacting a model provider."""
    return {
        "items": list_snapshots(
            live_market.database_path,
            symbol=symbol,
            timeframe=timeframe,
            limit=limit,
        )
    }


@app.post("/api/decision-snapshots", status_code=201)
def create_decision_snapshot(payload: dict[str, Any]):
    """Freeze completed-candle, SMA, crossover, and simulated-account facts."""
    try:
        return create_snapshot(
            live_market.database_path,
            symbol=str(payload.get("symbol", "")),
            timeframe=str(payload.get("timeframe", "")),
            candle_timestamp=(
                str(payload["candle_timestamp"])
                if payload.get("candle_timestamp")
                else None
            ),
            decision_time=(
                str(payload["decision_time"])
                if payload.get("decision_time")
                else None
            ),
            short_window=payload.get("short_window", 5),
            long_window=payload.get("long_window", 20),
            order_size=payload.get("order_size"),
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/decisions")
def decisions(
    symbol: str | None = None,
    timeframe: str | None = None,
    limit: int = 20,
):
    """Return saved proposals and backend validation separately."""
    return {
        "items": list_decisions(
            live_market.database_path,
            symbol=symbol,
            timeframe=timeframe,
            limit=limit,
        )
    }


@app.post("/api/decisions")
def create_decision(payload: dict[str, Any]):
    """Request and persist a checked proposal without executing a paper order."""
    try:
        return request_decision(
            live_market.database_path,
            snapshot_id=(
                str(payload["snapshot_id"]) if payload.get("snapshot_id") else None
            ),
            chart_image=(
                str(payload["chart_image"]) if payload.get("chart_image") else None
            ),
            chart_context=(
                payload["chart_context"]
                if isinstance(payload.get("chart_context"), dict)
                else None
            ),
        )
    except ProviderConfigurationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/decisions/{decision_id}/chart.png")
def decision_chart_image(decision_id: str):
    """Return the immutable PNG stored for one chart-analysis decision."""
    image_path = get_chart_image_path(live_market.database_path, decision_id)
    if image_path is None:
        raise HTTPException(status_code=404, detail="Saved chart image not found.")
    return FileResponse(image_path, media_type="image/png", filename=f"{decision_id}.png")


@app.get("/api/voice/configuration")
def live_voice_configuration():
    """Report whether the backend can start GPT-Live without exposing its key."""
    return voice_configuration()


@app.get("/api/voice/decisions/{decision_id}")
def voice_decision_summary(decision_id: str):
    """Return the selected decision and paper outcome through a read-only query."""
    try:
        return get_voice_decision_summary(live_market.database_path, decision_id)
    except VoiceDecisionNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.post("/api/voice/sessions", status_code=201)
def create_voice_session(payload: dict[str, Any], request: Request):
    """Exchange a browser SDP offer for a decision-grounded GPT-Live answer."""
    origin = request.headers.get("origin", "")
    hostname = urlparse(origin).hostname if origin else None
    if hostname not in {"127.0.0.1", "localhost"}:
        raise HTTPException(
            status_code=403,
            detail="Voice sessions may be started only from this localhost application.",
        )
    try:
        return create_live_voice_session(
            live_market.database_path,
            decision_id=str(payload.get("decision_id", "")),
            sdp=str(payload.get("sdp", "")),
        )
    except VoiceDecisionNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except VoiceConfigurationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except VoiceProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/chat/configuration")
def typed_chat_configuration():
    """Report typed-chat readiness without exposing provider credentials."""
    return chat_configuration()


@app.post("/api/chat")
def ask_typed_chat(payload: dict[str, Any]):
    """Answer from bounded workstation facts without changing paper state."""
    try:
        return answer_chat_question(
            live_market.database_path,
            question=payload.get("question"),
            history=payload.get("history", []),
            symbol=str(payload.get("symbol", live_market.symbol)),
            timeframe=str(payload.get("timeframe", "1m")),
            short_window=int(payload.get("short_window", 5)),
            long_window=int(payload.get("long_window", 20)),
            market_mode=live_market.mode,
            decision_id=(
                str(payload["decision_id"]) if payload.get("decision_id") else None
            ),
            as_of=(
                parse_utc(str(payload["as_of"])) if payload.get("as_of") else None
            ),
        )
    except VoiceDecisionNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ChatConfigurationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ChatProviderTimeout as error:
        raise HTTPException(status_code=504, detail=str(error)) from error
    except ChatProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/replay/options")
def replay_options():
    """Return saved symbols and source-time bounds without changing SQLite."""
    return {
        "feed_status": "live feed off" if live_market.mode == "off" else live_market.feed_status,
        "options": list_replay_options(live_market.database_path),
    }


@app.post("/api/backtests/sma")
async def create_sma_backtest(payload: dict[str, Any]):
    """Evaluate the deterministic long-only SMA strategy without mutating paper state."""
    try:
        return await run_historical_sma_backtest(
            live_market.database_path,
            symbol=str(payload.get("symbol", "")),
            timeframe=str(payload.get("timeframe", "")),
            start=str(payload.get("start", "")),
            end=str(payload.get("end", "")),
            short_window=payload.get("short_window", 5),
            long_window=payload.get("long_window", 20),
            starting_cash=payload.get("starting_cash", 1000),
            order_size=payload.get("order_size", 1),
        )
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/indicators/types")
def indicator_types():
    """Describe Python indicator inputs, settings, units, and output shape."""
    return {"types": indicator_type_catalog()}


@app.get("/api/indicators")
def indicator_configurations(symbol: str, timeframe: str):
    """Return independently persisted indicator instances for one chart."""
    try:
        items = list_indicator_configurations(
            live_market.database_path,
            symbol=symbol,
            timeframe=timeframe,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"symbol": symbol.upper(), "timeframe": timeframe, "items": items}


@app.post("/api/indicators", status_code=201)
def create_indicator(payload: dict[str, Any]):
    """Validate and persist one named indicator configuration."""
    try:
        item = create_indicator_configuration(
            live_market.database_path,
            symbol=str(payload.get("symbol", "")),
            timeframe=str(payload.get("timeframe", "")),
            indicator_type=str(payload.get("type", "")),
            name=str(payload.get("name", "")),
            settings=payload.get("settings") if isinstance(payload.get("settings"), dict) else {},
        )
    except IndicatorNameConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return item


@app.delete("/api/indicators/{indicator_id}")
def delete_indicator(indicator_id: int, symbol: str, timeframe: str):
    """Remove one named indicator without changing any market observation."""
    try:
        item = delete_indicator_configuration(
            live_market.database_path,
            indicator_id=indicator_id,
            symbol=symbol,
            timeframe=timeframe,
        )
    except IndicatorConfigurationNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"deleted": item}


def configured_indicators(
    items,
    *,
    symbol: str,
    timeframe: str,
) -> list[dict[str, Any]]:
    configurations = list_indicator_configurations(
        live_market.database_path,
        symbol=symbol,
        timeframe=timeframe,
    )
    return calculate_configured_indicators(items, configurations)


def _utc_timestamp(value: str) -> datetime:
    """Parse a required UTC ISO-8601 candle-start timestamp."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("timestamp must use UTC")
    return parsed


def load_history(
    path: Path = HISTORY_PATH,
) -> list[dict[str, str | float | int]]:
    """Read, validate, convert, and chronologically order one-minute candles."""
    candles: list[tuple[datetime, dict[str, str | float | int]]] = []

    with path.open(newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != list(CANDLE_FIELDS):
            raise ValueError("CSV header must contain the six candle fields in order")

        for line_number, row in enumerate(reader, start=2):
            if any(row.get(field) in (None, "") for field in CANDLE_FIELDS):
                raise ValueError(f"missing candle value on CSV line {line_number}")

            timestamp = row["timestamp"]
            sort_timestamp = _utc_timestamp(timestamp)
            candle: dict[str, str | float | int] = {
                "timestamp": timestamp,
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": int(row["volume"]),
            }
            candles.append((sort_timestamp, candle))

    candles.sort(key=lambda item: item[0])
    return [candle for _, candle in candles]


@app.get("/api/history")
def history(
    symbol: str = "SAMPLE",
    timeframe: Literal["1m", "5m", "15m", "1h", "1d"] = "1m",
    as_of: str | None = None,
    short_window: int = 5,
    long_window: int = 20,
):
    """Derive the requested exchange-session timeframe from one-minute data."""
    requested_symbol = symbol.upper()
    if requested_symbol not in {"SAMPLE", live_market.symbol}:
        raise HTTPException(status_code=404, detail="Historical symbol is unavailable")
    try:
        validate_sma_windows(short_window, long_window)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    try:
        if requested_symbol == live_market.symbol:
            displayed_at = parse_utc(as_of) if as_of else datetime.now(timezone.utc)
            items, observations = live_candle_items(
                live_market.database_path,
                symbol=requested_symbol,
                timeframe=timeframe,
                as_of=displayed_at,
                include_test_data=test_data_enabled(live_market.mode),
            )
            return {
                "symbol": requested_symbol,
                "timeframe": timeframe,
                "displayed_at": utc_text(displayed_at),
                "source": source_label(observations, live_market.mode),
                "feed_status": live_market.feed_status,
                "items": [item.as_dict() for item in items],
                "moving_averages": calculate_moving_averages(
                    items,
                    short_window=short_window,
                    long_window=long_window,
                ).as_dict(),
                "configured_indicators": configured_indicators(
                    items,
                    symbol=requested_symbol,
                    timeframe=timeframe,
                ),
            }

        minutes = load_history()
        displayed_at = displayed_time_for_minutes(
            minutes,
            parse_utc(as_of) if as_of is not None else None,
        )
        items = derive_timeframe_candles(
            minutes,
            timeframe=timeframe,
            as_of=displayed_at,
        )
        return {
            "symbol": "SAMPLE",
            "timeframe": timeframe,
            "displayed_at": utc_text(displayed_at) if displayed_at else None,
            "source": "Recorded CSV",
            "feed_status": "recorded",
            "items": [item.as_dict() for item in items],
            "moving_averages": calculate_moving_averages(
                items,
                short_window=short_window,
                long_window=long_window,
            ).as_dict(),
            "configured_indicators": configured_indicators(
                items,
                symbol="SAMPLE",
                timeframe=timeframe,
            ),
        }
    except (OSError, ValueError) as error:
        raise HTTPException(
            status_code=500,
            detail="Historical candle data is unavailable",
        ) from error


@app.websocket("/api/stream")
async def stream_candles(
    websocket: WebSocket,
    symbol: str,
    timeframe: str,
    short_window: int = 5,
    long_window: int = 20,
):
    """Stream aggregated candle snapshots and independent upstream status."""
    try:
        validate_sma_windows(short_window, long_window)
    except ValueError as error:
        await websocket.close(code=1008, reason=str(error))
        return
    if symbol.upper() != live_market.symbol or timeframe not in SUPPORTED_TIMEFRAMES:
        await websocket.close(code=1008, reason="unsupported symbol or timeframe")
        return

    client: ClientSubscription | None = None
    try:
        client = await live_market.connect(
            websocket,
            symbol=symbol,
            timeframe=timeframe,
            short_window=short_window,
            long_window=long_window,
        )
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        if client is not None:
            live_market.disconnect(client)


@app.websocket("/api/replay")
async def replay_candles(
    websocket: WebSocket,
    symbol: str,
    timeframe: str,
    start: str,
    end: str,
    speed: float = 25.0,
    short_window: int = 5,
    long_window: int = 20,
):
    """Replay saved rows by original receipt order without writing SQLite."""
    try:
        start_time = parse_utc(start)
        end_time = parse_utc(end)
        if timeframe not in SUPPORTED_TIMEFRAMES:
            raise ValueError("unsupported timeframe")
        if start_time > end_time:
            raise ValueError("replay start must not follow replay end")
        if not (0 < speed <= 1000):
            raise ValueError("replay speed must be between 0 and 1000")
        validate_sma_windows(short_window, long_window)
    except ValueError as error:
        await websocket.close(code=1008, reason=str(error))
        return

    await websocket.accept()
    service = ReplayService(live_market.database_path)
    selection = ReplaySelection(
        symbol=symbol.upper(),
        start=start_time,
        end=end_time,
        timeframe=timeframe,
        speed=speed,
        short_window=short_window,
        long_window=long_window,
    )
    async for message in service.messages(selection):
        if message.get("type") == "replay_update" and message.get("observation_id"):
            completed_candle = message.get("completed_candle")
            if completed_candle:
                record_completed_candle_valuation(
                    live_market.database_path,
                    symbol=str(message["symbol"]),
                    timeframe=str(message["interval"]),
                    candle_timestamp=str(completed_candle["timestamp"]),
                    price=completed_candle.get("close"),
                    market_observation_id=int(message["observation_id"]),
                    recorded_at=paper_utc_now(),
                )
            process_market_observation(
                live_market.database_path,
                observation_id=int(message["observation_id"]),
                executed_at=paper_utc_now(),
            )
        await websocket.send_json(message)


