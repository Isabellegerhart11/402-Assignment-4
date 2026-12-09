"""SQLite persistence for traceable market observations."""

import argparse
import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_DATABASE_PATH = Path(__file__).resolve().parent / "data" / "market.db"

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS market_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker TEXT NOT NULL,
    source_time_raw TEXT NOT NULL,
    source_time_utc TEXT,
    source_time_unit TEXT,
    backend_receipt_time TEXT NOT NULL,
    price REAL,
    day_volume INTEGER,
    last_size INTEGER,
    exchange TEXT,
    market_hours INTEGER,
    source_payload_json TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    is_test_data INTEGER NOT NULL DEFAULT 0 CHECK (is_test_data IN (0, 1)),
    supersedes_id INTEGER REFERENCES market_observations(id),
    duplicate_count INTEGER NOT NULL DEFAULT 0,
    last_repeat_receipt_time TEXT,
    UNIQUE (ticker, source_time_raw, payload_hash)
);

CREATE INDEX IF NOT EXISTS idx_market_observations_source_order
    ON market_observations (ticker, source_time_raw, id);

CREATE TABLE IF NOT EXISTS chart_indicator_configurations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    indicator_type TEXT NOT NULL,
    name TEXT NOT NULL,
    settings_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (symbol, timeframe, name)
);

CREATE INDEX IF NOT EXISTS idx_chart_indicator_configuration_chart
    ON chart_indicator_configurations (symbol, timeframe, id);

CREATE TABLE IF NOT EXISTS paper_accounts (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    starting_cash_cents INTEGER NOT NULL CHECK (starting_cash_cents >= 0),
    cash_cents INTEGER NOT NULL CHECK (cash_cents >= 0),
    market_event_sequence INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS paper_positions (
    account_id INTEGER NOT NULL REFERENCES paper_accounts(id),
    symbol TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity >= 0),
    updated_at TEXT NOT NULL,
    PRIMARY KEY (account_id, symbol)
);

CREATE TABLE IF NOT EXISTS paper_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES paper_accounts(id),
    request_id TEXT NOT NULL UNIQUE,
    requested_action TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    quantity INTEGER,
    requested_quantity TEXT,
    submission_time TEXT NOT NULL,
    submitted_after_event_sequence INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'filled', 'rejected')),
    rejection_reason TEXT
);

CREATE INDEX IF NOT EXISTS idx_paper_orders_pending
    ON paper_orders (account_id, symbol, status, id);

CREATE TABLE IF NOT EXISTS paper_fills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL UNIQUE REFERENCES paper_orders(id),
    price TEXT NOT NULL,
    gross_amount_cents INTEGER NOT NULL CHECK (gross_amount_cents >= 0),
    market_observation_id INTEGER NOT NULL REFERENCES market_observations(id),
    execution_time TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_paper_fills_observation
    ON paper_fills (market_observation_id, id);

CREATE TABLE IF NOT EXISTS paper_position_accounting (
    account_id INTEGER NOT NULL REFERENCES paper_accounts(id),
    symbol TEXT NOT NULL,
    average_cost TEXT,
    cumulative_realized_cents INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (account_id, symbol)
);

CREATE TABLE IF NOT EXISTS paper_pnl_processed_events (
    account_id INTEGER NOT NULL REFERENCES paper_accounts(id),
    symbol TEXT NOT NULL,
    event_key TEXT NOT NULL,
    event_type TEXT NOT NULL,
    event_time TEXT NOT NULL,
    processed_at TEXT NOT NULL,
    PRIMARY KEY (account_id, symbol, event_key)
);

CREATE TABLE IF NOT EXISTS paper_pnl_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES paper_accounts(id),
    symbol TEXT NOT NULL,
    event_key TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('fill', 'valuation')),
    event_reference TEXT NOT NULL,
    event_time TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    price TEXT,
    price_source TEXT NOT NULL,
    valuation_status TEXT NOT NULL CHECK (
        valuation_status IN ('available', 'unavailable')
    ),
    cash_balance_cents INTEGER NOT NULL CHECK (cash_balance_cents >= 0),
    position_quantity INTEGER NOT NULL CHECK (position_quantity >= 0),
    average_cost TEXT,
    cumulative_realized_cents INTEGER NOT NULL,
    unrealized_pnl_cents INTEGER,
    total_pnl_cents INTEGER,
    fill_id INTEGER UNIQUE REFERENCES paper_fills(id),
    market_observation_id INTEGER REFERENCES market_observations(id),
    UNIQUE (account_id, symbol, event_key)
);

CREATE INDEX IF NOT EXISTS idx_paper_pnl_history_account_symbol
    ON paper_pnl_history (account_id, symbol, id);

CREATE TABLE IF NOT EXISTS decision_snapshots (
    id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    candle_timestamp TEXT,
    decision_time TEXT NOT NULL,
    candle_close TEXT,
    short_window INTEGER NOT NULL CHECK (short_window > 0),
    long_window INTEGER NOT NULL CHECK (long_window > short_window),
    short_sma TEXT,
    long_sma TEXT,
    crossover_status TEXT NOT NULL,
    account_cash_cents INTEGER NOT NULL CHECK (account_cash_cents >= 0),
    account_position_quantity INTEGER NOT NULL CHECK (account_position_quantity >= 0),
    order_size INTEGER NOT NULL CHECK (order_size > 0),
    market_data_label TEXT NOT NULL,
    source_max_observation_id INTEGER REFERENCES market_observations(id),
    eligibility_status TEXT NOT NULL CHECK (
        eligibility_status IN ('eligible', 'ineligible')
    ),
    ineligibility_reason TEXT,
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_decision_snapshots_chart
    ON decision_snapshots (symbol, timeframe, created_at, id);

CREATE TABLE IF NOT EXISTS model_decisions (
    id TEXT PRIMARY KEY,
    snapshot_id TEXT REFERENCES decision_snapshots(id),
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    provider_mode TEXT NOT NULL,
    provider_request_id TEXT,
    proposal TEXT,
    confidence REAL,
    explanation TEXT NOT NULL,
    validation_status TEXT NOT NULL,
    status_detail TEXT NOT NULL,
    answer_json TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_model_decisions_snapshot
    ON model_decisions (snapshot_id, created_at, id);

CREATE TABLE IF NOT EXISTS decision_chart_analyses (
    decision_id TEXT PRIMARY KEY REFERENCES model_decisions(id),
    snapshot_id TEXT NOT NULL REFERENCES decision_snapshots(id),
    image_path TEXT,
    image_sha256 TEXT,
    image_bytes INTEGER,
    image_width INTEGER,
    image_height INTEGER,
    chart_context_json TEXT NOT NULL,
    questions_json TEXT NOT NULL,
    answers_json TEXT,
    visual_crossover TEXT,
    crossover_validation TEXT NOT NULL,
    evidence_status TEXT,
    automation_eligible INTEGER NOT NULL DEFAULT 0 CHECK (automation_eligible IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_decision_chart_analyses_snapshot
    ON decision_chart_analyses (snapshot_id, created_at, decision_id);

CREATE TABLE IF NOT EXISTS decision_reviews (
    decision_id TEXT PRIMARY KEY REFERENCES model_decisions(id),
    snapshot_id TEXT NOT NULL REFERENCES decision_snapshots(id),
    analyst_provider TEXT NOT NULL,
    analyst_model TEXT NOT NULL,
    analyst_mode TEXT NOT NULL,
    analyst_request_id TEXT,
    analyst_output_json TEXT NOT NULL,
    reviewer_provider TEXT NOT NULL,
    reviewer_model TEXT NOT NULL,
    reviewer_mode TEXT NOT NULL,
    reviewer_request_id TEXT,
    reviewer_verdict TEXT,
    reviewer_confidence REAL,
    reviewer_output_json TEXT,
    reviewer_status TEXT NOT NULL,
    reviewer_detail TEXT NOT NULL,
    account_check_json TEXT NOT NULL,
    strategy_check_json TEXT NOT NULL,
    final_eligible INTEGER NOT NULL CHECK (final_eligible IN (0, 1)),
    final_status TEXT NOT NULL,
    final_detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_decision_reviews_snapshot
    ON decision_reviews (snapshot_id, created_at, decision_id);

CREATE TABLE IF NOT EXISTS paper_automation_sessions (
    id TEXT PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES paper_accounts(id),
    strategy TEXT NOT NULL,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    active INTEGER NOT NULL CHECK (active IN (0, 1)),
    started_at TEXT NOT NULL,
    stopped_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_paper_automation_sessions_active
    ON paper_automation_sessions (account_id, symbol, timeframe, active, started_at);

CREATE TABLE IF NOT EXISTS paper_automation_executions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES paper_automation_sessions(id),
    account_id INTEGER NOT NULL REFERENCES paper_accounts(id),
    strategy TEXT NOT NULL,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    candle_timestamp TEXT NOT NULL,
    snapshot_id TEXT REFERENCES decision_snapshots(id),
    decision_id TEXT UNIQUE REFERENCES model_decisions(id),
    provider_mode TEXT,
    requested_action TEXT,
    decision_created_at TEXT,
    max_age_seconds INTEGER NOT NULL CHECK (max_age_seconds > 0),
    outcome TEXT NOT NULL CHECK (
        outcome IN ('pending', 'filled', 'no_order', 'skipped')
    ),
    reason TEXT NOT NULL,
    order_id INTEGER UNIQUE REFERENCES paper_orders(id),
    fill_id INTEGER UNIQUE REFERENCES paper_fills(id),
    pnl_history_id INTEGER UNIQUE REFERENCES paper_pnl_history(id),
    cash_after_cents INTEGER CHECK (cash_after_cents >= 0),
    position_after_quantity INTEGER CHECK (position_after_quantity >= 0),
    trace_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (account_id, strategy, symbol, timeframe, candle_timestamp)
);

CREATE INDEX IF NOT EXISTS idx_paper_automation_executions_trace
    ON paper_automation_executions (
        account_id, strategy, symbol, timeframe, candle_timestamp, id
    );

CREATE VIEW IF NOT EXISTS current_market_observations AS
SELECT observation.*
FROM market_observations AS observation
WHERE NOT EXISTS (
    SELECT 1
    FROM market_observations AS revision
    WHERE revision.supersedes_id = observation.id
);
"""


@dataclass(frozen=True)
class RecordResult:
    observation_id: int
    inserted: bool
    exact_repeat: bool
    duplicate_count: int


def _canonical_payload(message: dict[str, Any]) -> str:
    return json.dumps(message, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _optional_float(value: Any) -> float | None:
    return None if value in (None, "") else float(value)


def _optional_int(value: Any) -> int | None:
    return None if value in (None, "") else int(value)


class ObservationRecorder:
    """Own one SQLite connection and record source messages without data loss."""

    def __init__(self, database_path: str | Path = DEFAULT_DATABASE_PATH):
        self.database_path = Path(database_path).expanduser().resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.database_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript(SCHEMA)

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "ObservationRecorder":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def record(
        self,
        source_message: dict[str, Any],
        *,
        backend_receipt_time: str,
        source_time_utc: str | None,
        source_time_unit: str | None,
        is_test_data: bool = False,
        supersedes_id: int | None = None,
    ) -> RecordResult:
        ticker = str(source_message.get("id") or source_message.get("ticker") or "")
        source_time_raw = str(source_message.get("time") or "")
        if not ticker or not source_time_raw:
            raise ValueError("source message requires ticker/id and time")

        payload_json = _canonical_payload(source_message)
        payload_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()

        with self.connection:
            existing = self.connection.execute(
                """
                SELECT id, duplicate_count
                FROM market_observations
                WHERE ticker = ? AND source_time_raw = ? AND payload_hash = ?
                """,
                (ticker, source_time_raw, payload_hash),
            ).fetchone()

            if existing is not None:
                duplicate_count = int(existing["duplicate_count"]) + 1
                self.connection.execute(
                    """
                    UPDATE market_observations
                    SET duplicate_count = ?, last_repeat_receipt_time = ?
                    WHERE id = ?
                    """,
                    (duplicate_count, backend_receipt_time, existing["id"]),
                )
                return RecordResult(
                    observation_id=int(existing["id"]),
                    inserted=False,
                    exact_repeat=True,
                    duplicate_count=duplicate_count,
                )

            if supersedes_id is not None:
                earlier = self.connection.execute(
                    """
                    SELECT ticker, source_time_raw
                    FROM market_observations
                    WHERE id = ?
                    """,
                    (supersedes_id,),
                ).fetchone()
                if earlier is None:
                    raise ValueError("supersedes_id does not identify an earlier observation")
                if earlier["ticker"] != ticker or earlier["source_time_raw"] != source_time_raw:
                    raise ValueError("a revision must share ticker and source time")

            cursor = self.connection.execute(
                """
                INSERT INTO market_observations (
                    ticker,
                    source_time_raw,
                    source_time_utc,
                    source_time_unit,
                    backend_receipt_time,
                    price,
                    day_volume,
                    last_size,
                    exchange,
                    market_hours,
                    source_payload_json,
                    payload_hash,
                    is_test_data,
                    supersedes_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ticker,
                    source_time_raw,
                    source_time_utc,
                    source_time_unit,
                    backend_receipt_time,
                    _optional_float(source_message.get("price")),
                    _optional_int(source_message.get("day_volume")),
                    _optional_int(source_message.get("last_size")),
                    source_message.get("exchange"),
                    _optional_int(source_message.get("market_hours")),
                    payload_json,
                    payload_hash,
                    int(is_test_data),
                    supersedes_id,
                ),
            )
            return RecordResult(
                observation_id=int(cursor.lastrowid),
                inserted=True,
                exact_repeat=False,
                duplicate_count=0,
            )

    def list_observations(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            """
            SELECT *
            FROM market_observations
            ORDER BY id
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def list_current_observations(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            """
            SELECT *
            FROM current_market_observations
            ORDER BY id
            """
        ).fetchall()
        return [dict(row) for row in rows]


def initialize_database(database_path: str | Path = DEFAULT_DATABASE_PATH) -> Path:
    with ObservationRecorder(database_path) as recorder:
        return recorder.database_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("init", "list"))
    parser.add_argument("--database", default=str(DEFAULT_DATABASE_PATH))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    with ObservationRecorder(args.database) as recorder:
        if args.command == "init":
            print(json.dumps({"event": "database_initialized", "path": str(recorder.database_path)}))
        else:
            print(json.dumps(recorder.list_observations(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

