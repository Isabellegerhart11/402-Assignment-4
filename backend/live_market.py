"""Persist upstream observations and stream aggregated candle snapshots to Vue."""

import asyncio
import os
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import certifi
from fastapi import WebSocket

from market_candles import parse_utc, form_one_minute_candles
from market_db import DEFAULT_DATABASE_PATH, ObservationRecorder
from indicator_config import list_indicator_configurations
from market_indicators import calculate_configured_indicators, calculate_moving_averages
from paper_trading import process_market_observation, record_completed_candle_valuation
from market_timeframes import AggregatedCandle, derive_timeframe_candles


os.environ.setdefault("SSL_CERT_FILE", certifi.where())

import yfinance as yf


UTC = timezone.utc
SUPPORTED_TIMEFRAMES = ("1m", "5m", "15m", "1h", "1d")


def utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def decode_source_time(raw_time: Any) -> tuple[str | None, str | None]:
    """Return an ISO UTC source time and the detected source representation."""
    if raw_time in (None, ""):
        return None, None

    if isinstance(raw_time, str) and ("T" in raw_time or "-" in raw_time):
        return (
            parse_utc(raw_time).isoformat().replace("+00:00", "Z"),
            "ISO-8601 UTC timestamp",
        )

    numeric_time = int(raw_time)
    if numeric_time >= 1_000_000_000_000:
        seconds = numeric_time / 1_000
        unit = "milliseconds since Unix epoch"
    else:
        seconds = numeric_time
        unit = "seconds since Unix epoch"
    source_time = datetime.fromtimestamp(seconds, tz=UTC)
    return source_time.isoformat().replace("+00:00", "Z"), unit


def configured_database_path() -> Path:
    configured = os.environ.get("MARKET_DATABASE_PATH")
    return Path(configured).expanduser().resolve() if configured else DEFAULT_DATABASE_PATH


def live_candle_items(
    database_path: str | Path,
    *,
    symbol: str,
    timeframe: str,
    as_of: datetime,
    include_test_data: bool = False,
) -> tuple[list[AggregatedCandle], list[dict[str, Any]]]:
    """Use persisted observations without leaking test rows into live mode."""
    with ObservationRecorder(database_path) as recorder:
        observations = recorder.list_current_observations()

    visible = [
        row
        for row in observations
        if row.get("ticker") == symbol
        and row.get("source_time_utc")
        and (include_test_data or not row.get("is_test_data"))
        and parse_utc(str(row["source_time_utc"])) <= as_of
        and parse_utc(str(row["backend_receipt_time"])) <= as_of
    ]
    formed = form_one_minute_candles(visible, ticker=symbol, as_of=as_of)
    available_minutes = [
        {**item.candle, "available_at": item.candle["timestamp"]} for item in formed
    ]
    return (
        derive_timeframe_candles(
            available_minutes,
            timeframe=timeframe,
            as_of=as_of,
        ),
        visible,
    )


def source_label(observations: list[dict[str, Any]], mode: str) -> str:
    if mode == "recorded-test" or any(row.get("is_test_data") for row in observations):
        return "Recorded test input"
    return "Yahoo Finance live"


def test_data_enabled(mode: str) -> bool:
    """Allow fixtures only in explicit recorded or disposable SmokeTest modes."""
    return mode == "recorded-test" or os.environ.get("SMOKE_TEST_MODE") == "1"


@dataclass(eq=False)
class ClientSubscription:
    websocket: WebSocket
    symbol: str
    timeframe: str
    short_window: int
    long_window: int


class LiveMarketService:
    """Share one upstream subscription across FastAPI WebSocket clients."""

    def __init__(
        self,
        database_path: str | Path | None = None,
        *,
        symbol: str = "AAPL",
        mode: str | None = None,
    ):
        self.database_path = Path(database_path or configured_database_path()).resolve()
        self.symbol = symbol.upper()
        self.mode = mode or os.environ.get("MARKET_FEED_MODE", "yahoo")
        self.include_test_data = test_data_enabled(self.mode)
        self.recorder = ObservationRecorder(self.database_path)
        self.clients: list[ClientSubscription] = []
        self.feed_status = "idle"
        existing = [
            row
            for row in self.recorder.list_current_observations()
            if row.get("ticker") == self.symbol
            and row.get("source_time_utc")
            and (self.include_test_data or not row.get("is_test_data"))
        ]
        latest = existing[-1] if existing else None
        self.last_source_time: str | None = (
            str(latest["source_time_utc"]) if latest else None
        )
        self.last_receipt_time: str | None = (
            str(latest["backend_receipt_time"]) if latest else None
        )
        self._task: asyncio.Task[None] | None = None
        self._upstream: Any = None
        self._closed = False
        self._recorded_replay_finished = False

    async def connect(
        self,
        websocket: WebSocket,
        *,
        symbol: str,
        timeframe: str,
        short_window: int,
        long_window: int,
    ) -> ClientSubscription:
        await websocket.accept()
        client = ClientSubscription(
            websocket,
            symbol.upper(),
            timeframe,
            short_window,
            long_window,
        )
        self.clients.append(client)
        await self._send_snapshot(client)
        await self.start()
        return client

    def disconnect(self, client: ClientSubscription) -> None:
        if client in self.clients:
            self.clients.remove(client)

    async def start(self) -> None:
        if self._closed:
            return
        if self.mode == "off":
            await self.set_feed_status("live feed off")
            return
        if self.mode == "recorded-test" and self._recorded_replay_finished:
            await self.set_feed_status("disconnected")
            return
        if self._task is not None and not self._task.done():
            return
        await self.set_feed_status(
            "recorded replay" if self.mode == "recorded-test" else "connecting"
        )
        runner = self._run_recorded_test if self.mode == "recorded-test" else self._run_yahoo
        self._task = asyncio.create_task(runner())

    async def set_feed_status(self, status: str) -> None:
        self.feed_status = status
        await self.broadcast()

    async def _run_yahoo(self) -> None:
        client = yf.AsyncWebSocket(verbose=False)
        self._upstream = client
        try:
            await client.subscribe(self.symbol)
            await self.set_feed_status("connected — awaiting update")
            await client.listen(self.process_source_message)
        except asyncio.CancelledError:
            raise
        except Exception:
            await self.set_feed_status("unavailable")
        finally:
            with suppress(Exception):
                await client.close()
            self._upstream = None
            if not self._closed and self.feed_status != "unavailable":
                await self.set_feed_status("disconnected")

    async def _run_recorded_test(self) -> None:
        messages = [
            {
                "id": self.symbol,
                "time": "2026-11-09T14:29:59Z",
                "price": 99,
                "day_volume": 1000,
                "test_data_label": "RECORDED TEST INPUT",
            },
            {
                "id": self.symbol,
                "time": "2026-11-09T14:30:05Z",
                "price": 100,
                "day_volume": 1004,
                "test_data_label": "RECORDED TEST INPUT",
            },
            {
                "id": self.symbol,
                "time": "2026-11-09T14:30:20Z",
                "price": 103,
                "day_volume": 1009,
                "test_data_label": "RECORDED TEST INPUT",
            },
            {
                "id": self.symbol,
                "time": "2026-11-09T14:30:50Z",
                "price": 101,
                "day_volume": 1011,
                "test_data_label": "RECORDED TEST INPUT",
            },
            {
                "id": self.symbol,
                "time": "2026-11-09T14:31:05Z",
                "price": 102,
                "day_volume": 1015,
                "test_data_label": "RECORDED TEST INPUT",
            },
        ]
        try:
            for message in messages:
                await self.process_source_message(message, is_test_data=True)
                await asyncio.sleep(0.6)
        finally:
            self._recorded_replay_finished = True
            await self.set_feed_status("disconnected")

    async def process_source_message(
        self,
        message: dict[str, Any],
        *,
        is_test_data: bool = False,
    ) -> dict[str, Any] | None:
        if message.get("id") != self.symbol:
            return None
        source_time, source_time_unit = decode_source_time(message.get("time"))
        if source_time is None:
            return None

        receipt_time = source_time if is_test_data else utc_now()
        record_result = self.recorder.record(
            message,
            backend_receipt_time=receipt_time,
            source_time_utc=source_time,
            source_time_unit=source_time_unit,
            is_test_data=is_test_data,
        )
        if record_result.inserted:
            with suppress(ValueError):
                items, _ = live_candle_items(
                    self.database_path,
                    symbol=self.symbol,
                    timeframe="1m",
                    as_of=parse_utc(receipt_time),
                    include_test_data=self.include_test_data,
                )
                completed = [item for item in items if item.complete]
                if completed:
                    latest_completed = completed[-1]
                    record_completed_candle_valuation(
                        self.database_path,
                        symbol=self.symbol,
                        timeframe="1m",
                        candle_timestamp=str(latest_completed.candle["timestamp"]),
                        price=latest_completed.candle["close"],
                        market_observation_id=record_result.observation_id,
                        recorded_at=receipt_time,
                    )
                process_market_observation(
                    self.database_path,
                    observation_id=record_result.observation_id,
                    executed_at=receipt_time,
                )
        self.last_source_time = source_time
        self.last_receipt_time = receipt_time
        if not is_test_data:
            self.feed_status = "live"
        await self.broadcast()
        return {
            "observation_id": record_result.observation_id,
            "inserted": record_result.inserted,
            "exact_repeat": record_result.exact_repeat,
            "duplicate_count": record_result.duplicate_count,
        }

    def _displayed_at(self) -> datetime:
        if self.mode == "recorded-test" and self.last_source_time:
            return parse_utc(self.last_source_time)
        return datetime.now(UTC)

    def snapshot(self, client: ClientSubscription) -> dict[str, Any]:
        displayed_at = self._displayed_at()
        items, observations = live_candle_items(
            self.database_path,
            symbol=client.symbol,
            timeframe=client.timeframe,
            as_of=displayed_at,
            include_test_data=self.include_test_data,
        )
        latest = items[-1] if items else None
        completed = [item for item in items if item.complete]
        latest_completed = completed[-1] if completed else None
        moving_averages = calculate_moving_averages(
            items,
            short_window=client.short_window,
            long_window=client.long_window,
        )
        indicator_configurations = list_indicator_configurations(
            self.database_path,
            symbol=client.symbol,
            timeframe=client.timeframe,
        )
        return {
            "type": "candle_update",
            "symbol": client.symbol,
            "interval": client.timeframe,
            "source": source_label(observations, self.mode),
            "feed_status": self.feed_status,
            "source_observation_time": self.last_source_time,
            "backend_receipt_time": self.last_receipt_time,
            "candle": latest.candle if latest else None,
            "completed_candle": latest_completed.candle if latest_completed else None,
            "complete": latest.complete if latest else None,
            "coverage": latest.coverage if latest else None,
            "volume_status": latest.volume_status if latest else None,
            "moving_averages": moving_averages.as_dict(),
            "configured_indicators": calculate_configured_indicators(
                items,
                indicator_configurations,
            ),
        }

    async def _send_snapshot(self, client: ClientSubscription) -> bool:
        try:
            await client.websocket.send_json(self.snapshot(client))
            return True
        except Exception:
            self.disconnect(client)
            return False

    async def broadcast(self) -> None:
        for client in list(self.clients):
            await self._send_snapshot(client)

    async def stop(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._task is not None and not self._task.done():
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
        if self._upstream is not None:
            with suppress(Exception):
                await self._upstream.close()
        self.recorder.close()
