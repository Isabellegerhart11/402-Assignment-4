"""Persist named chart-indicator instances independently in SQLite."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from market_indicators import validate_indicator_settings


SUPPORTED_TIMEFRAMES = {"1m", "5m", "15m", "1h", "1d"}


class IndicatorNameConflict(ValueError):
    """Raised when one chart already has an indicator with the requested name."""


class IndicatorConfigurationNotFound(ValueError):
    """The requested indicator does not belong to the named chart."""


def _connect(database_path: str | Path) -> sqlite3.Connection:
    connection = sqlite3.connect(Path(database_path).expanduser().resolve())
    connection.row_factory = sqlite3.Row
    return connection


def _chart_identity(symbol: str, timeframe: str) -> tuple[str, str]:
    normalized_symbol = symbol.strip().upper()
    if not normalized_symbol:
        raise ValueError("indicator symbol is required")
    if timeframe not in SUPPORTED_TIMEFRAMES:
        raise ValueError("indicator timeframe is unsupported")
    return normalized_symbol, timeframe


def _configuration(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "symbol": str(row["symbol"]),
        "timeframe": str(row["timeframe"]),
        "type": str(row["indicator_type"]),
        "name": str(row["name"]),
        "settings": json.loads(str(row["settings_json"])),
        "created_at": str(row["created_at"]),
    }


def list_indicator_configurations(
    database_path: str | Path,
    *,
    symbol: str,
    timeframe: str,
) -> list[dict[str, Any]]:
    """Read named configurations for one symbol and interval without mutation."""
    normalized_symbol, normalized_timeframe = _chart_identity(symbol, timeframe)
    try:
        with _connect(database_path) as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM chart_indicator_configurations
                WHERE symbol = ? AND timeframe = ?
                ORDER BY id
                """,
                (normalized_symbol, normalized_timeframe),
            ).fetchall()
    except sqlite3.OperationalError as error:
        if "no such table" in str(error):
            return []
        raise
    return [_configuration(row) for row in rows]


def create_indicator_configuration(
    database_path: str | Path,
    *,
    symbol: str,
    timeframe: str,
    indicator_type: str,
    name: str,
    settings: dict[str, Any],
) -> dict[str, Any]:
    """Validate and store a named configuration without changing market rows."""
    normalized_symbol, normalized_timeframe = _chart_identity(symbol, timeframe)
    normalized_name = name.strip()
    if not normalized_name:
        raise ValueError("indicator name is required")
    if len(normalized_name) > 60:
        raise ValueError("indicator name must be 60 characters or fewer")
    normalized_settings = validate_indicator_settings(indicator_type, settings)
    settings_json = json.dumps(normalized_settings, sort_keys=True, separators=(",", ":"))
    created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    try:
        with _connect(database_path) as connection:
            cursor = connection.execute(
                """
                INSERT INTO chart_indicator_configurations (
                    symbol,
                    timeframe,
                    indicator_type,
                    name,
                    settings_json,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    normalized_symbol,
                    normalized_timeframe,
                    indicator_type,
                    normalized_name,
                    settings_json,
                    created_at,
                ),
            )
            row = connection.execute(
                "SELECT * FROM chart_indicator_configurations WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
    except sqlite3.IntegrityError as error:
        raise IndicatorNameConflict(
            "this chart already has an indicator with that name"
        ) from error

    if row is None:
        raise RuntimeError("saved indicator configuration could not be reloaded")
    return _configuration(row)


def delete_indicator_configuration(
    database_path: str | Path,
    *,
    indicator_id: int,
    symbol: str,
    timeframe: str,
) -> dict[str, Any]:
    """Delete one persisted instance only when it belongs to the named chart."""
    if isinstance(indicator_id, bool) or not isinstance(indicator_id, int) or indicator_id <= 0:
        raise ValueError("indicator ID must be a positive whole number")
    normalized_symbol, normalized_timeframe = _chart_identity(symbol, timeframe)
    with _connect(database_path) as connection:
        row = connection.execute(
            """
            SELECT *
            FROM chart_indicator_configurations
            WHERE id = ? AND symbol = ? AND timeframe = ?
            """,
            (indicator_id, normalized_symbol, normalized_timeframe),
        ).fetchone()
        if row is None:
            raise IndicatorConfigurationNotFound(
                "the indicator was not found for this symbol and timeframe"
            )
        item = _configuration(row)
        connection.execute(
            "DELETE FROM chart_indicator_configurations WHERE id = ?",
            (indicator_id,),
        )
    return item
