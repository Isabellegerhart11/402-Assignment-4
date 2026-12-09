"""Replay immutable SQLite observations through the existing candle pipeline."""

import asyncio
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncIterator

from market_candles import form_one_minute_candles, parse_utc
from indicator_config import list_indicator_configurations
from market_indicators import calculate_configured_indicators, calculate_moving_averages
from market_timeframes import AggregatedCandle, derive_timeframe_candles


@dataclass(frozen=True)
class ReplaySelection:
    symbol: str
    start: datetime
    end: datetime
    timeframe: str
    speed: float
    short_window: int = 5
    long_window: int = 20


def _read_only_connection(database_path: str | Path) -> sqlite3.Connection:
    path = Path(database_path).expanduser().resolve()
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def replay_options(database_path: str | Path) -> list[dict[str, Any]]:
    """List saved symbols and source-time bounds without changing SQLite."""
    with _read_only_connection(database_path) as connection:
        rows = connection.execute(
            """
            SELECT
                ticker AS symbol,
                COUNT(*) AS observation_count,
                MIN(source_time_utc) AS first_source_time,
                MAX(source_time_utc) AS last_source_time
            FROM market_observations
            WHERE source_time_utc IS NOT NULL
            GROUP BY ticker
            ORDER BY ticker
            """
        ).fetchall()
    return [dict(row) for row in rows]


def stored_observation_count(database_path: str | Path) -> int:
    with _read_only_connection(database_path) as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS count FROM market_observations"
        ).fetchone()
    return int(row["count"])


def _selection_rows(
    database_path: str | Path, selection: ReplaySelection
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return pre-range context available at start and selected rows by receipt."""
    with _read_only_connection(database_path) as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM market_observations
            WHERE ticker = ?
              AND source_time_utc IS NOT NULL
              AND source_time_utc >= ?
              AND source_time_utc <= ?
            ORDER BY id
            """,
            (
                selection.symbol,
                selection.start.isoformat().replace("+00:00", "Z"),
                selection.end.isoformat().replace("+00:00", "Z"),
            ),
        ).fetchall()
        if rows:
            context = connection.execute(
                """
                SELECT *
                FROM market_observations
                WHERE ticker = ?
                  AND source_time_utc IS NOT NULL
                  AND source_time_utc < ?
                  AND backend_receipt_time <= ?
                ORDER BY id
                """,
                (
                    selection.symbol,
                    selection.start.isoformat().replace("+00:00", "Z"),
                    rows[0]["backend_receipt_time"],
                ),
            ).fetchall()
        else:
            context = []
    return [dict(row) for row in context], [dict(row) for row in rows]


def _current_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    superseded = {
        int(row["supersedes_id"])
        for row in rows
        if row.get("supersedes_id") is not None
    }
    return [row for row in rows if int(row["id"]) not in superseded]


def _replay_candles(
    rows: list[dict[str, Any]],
    *,
    symbol: str,
    timeframe: str,
    market_clock: datetime,
) -> list[AggregatedCandle]:
    formed = form_one_minute_candles(rows, ticker=symbol, as_of=market_clock)
    minutes = [
        {**item.candle, "available_at": item.candle["timestamp"]} for item in formed
    ]
    derived = derive_timeframe_candles(
        minutes,
        timeframe=timeframe,
        as_of=market_clock,
    )
    return derived


class ReplayService:
    """Produce replay messages without writing to the selected database."""

    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path).expanduser().resolve()

    async def messages(
        self, selection: ReplaySelection
    ) -> AsyncIterator[dict[str, Any]]:
        context, selected = _selection_rows(self.database_path, selection)
        indicator_configurations = list_indicator_configurations(
            self.database_path,
            symbol=selection.symbol,
            timeframe=selection.timeframe,
        )
        total = len(selected)
        if total == 0:
            moving_averages = calculate_moving_averages(
                [],
                short_window=selection.short_window,
                long_window=selection.long_window,
            )
            yield {
                "type": "replay_status",
                "mode": "Replay",
                "symbol": selection.symbol,
                "interval": selection.timeframe,
                "replay_status": "empty",
                "message": "This selection has no recorded observations.",
                "position": 0,
                "total": 0,
                "candle": None,
                "moving_averages": moving_averages.as_dict(),
                "configured_indicators": calculate_configured_indicators(
                    [],
                    indicator_configurations,
                ),
            }
            return

        accumulated = list(context)
        seen_candle_timestamps: set[str] = set()
        market_clock: datetime | None = None
        previous_receipt: datetime | None = None
        for position, row in enumerate(selected, start=1):
            receipt_time = parse_utc(str(row["backend_receipt_time"]))
            if previous_receipt is not None:
                original_delay = max(
                    0.0, (receipt_time - previous_receipt).total_seconds()
                )
                await asyncio.sleep(min(original_delay / selection.speed, 10.0))
            previous_receipt = receipt_time

            accumulated.append(row)
            source_time = parse_utc(str(row["source_time_utc"]))
            market_clock = max(market_clock, source_time) if market_clock else source_time
            candles = _replay_candles(
                _current_rows(accumulated),
                symbol=selection.symbol,
                timeframe=selection.timeframe,
                market_clock=market_clock,
            )
            candidates = [
                item
                for item in candles
                if parse_utc(str(item.candle["timestamp"])) <= source_time
            ]
            candle = candidates[-1] if candidates else None
            completed_candles = [item for item in candles if item.complete]
            completed_candle = completed_candles[-1] if completed_candles else None
            if candle is not None:
                seen_candle_timestamps.add(str(candle.candle["timestamp"]))
            moving_averages = calculate_moving_averages(
                candles,
                short_window=selection.short_window,
                long_window=selection.long_window,
            )
            moving_average_payload = moving_averages.as_dict()
            moving_average_payload["points"] = [
                point
                for point in moving_average_payload["points"]
                if point["timestamp"] in seen_candle_timestamps
            ]
            configured_indicators = calculate_configured_indicators(
                candles,
                indicator_configurations,
            )
            for indicator in configured_indicators:
                indicator["points"] = [
                    point
                    for point in indicator["points"]
                    if point["timestamp"] in seen_candle_timestamps
                ]
            yield {
                "type": "replay_update",
                "mode": "Replay",
                "symbol": selection.symbol,
                "interval": selection.timeframe,
                "source": "SQLite recorded session",
                "feed_status": "live feed off — replay",
                "replay_status": "running",
                "replay_observation_time": row["source_time_utc"],
                "replay_receipt_time": row["backend_receipt_time"],
                "observation_id": int(row["id"]),
                "position": position,
                "total": total,
                "candle": candle.candle if candle else None,
                "completed_candle": (
                    completed_candle.candle if completed_candle else None
                ),
                "complete": candle.complete if candle else None,
                "coverage": candle.coverage if candle else None,
                "volume_status": candle.volume_status if candle else None,
                "moving_averages": moving_average_payload,
                "configured_indicators": configured_indicators,
            }

        yield {
            "type": "replay_status",
            "mode": "Replay",
            "symbol": selection.symbol,
            "interval": selection.timeframe,
            "source": "SQLite recorded session",
            "feed_status": "live feed off — replay",
            "replay_status": "completed",
            "replay_observation_time": selected[-1]["source_time_utc"],
            "replay_receipt_time": selected[-1]["backend_receipt_time"],
            "position": total,
            "total": total,
            "candle": None,
        }
