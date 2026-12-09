"""Apply reviewed chart decisions to the local simulated account exactly once."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from market_candles import parse_utc
from paper_trading import (
    ACCOUNT_ID,
    ORDER_QUERY,
    _account_payload,
    _connect,
    _ensure_account,
    _order_payload,
    _shares,
    configured_starting_cash,
    utc_now,
)


DEFAULT_STRATEGY = "sma-crossover-v1"
ALLOWED_ACTIONS = {"buy", "sell", "close", "hold", "wait"}


def configured_max_decision_age_seconds() -> int:
    raw = os.environ.get("PAPER_DECISION_MAX_AGE_SECONDS", "300")
    try:
        value = int(raw)
    except (TypeError, ValueError) as error:
        raise ValueError("PAPER_DECISION_MAX_AGE_SECONDS must be a positive integer") from error
    if value <= 0 or str(value) != str(raw).strip():
        raise ValueError("PAPER_DECISION_MAX_AGE_SECONDS must be a positive integer")
    return value


def _normalized_context(
    *,
    symbol: str,
    timeframe: str,
    strategy: str,
) -> tuple[str, str, str]:
    normalized_symbol = str(symbol or "").strip().upper()
    normalized_timeframe = str(timeframe or "").strip()
    normalized_strategy = str(strategy or "").strip()
    if not normalized_symbol or len(normalized_symbol) > 32:
        raise ValueError("symbol is required and must be at most 32 characters")
    if normalized_timeframe not in {"1m", "5m", "15m", "1h", "1d"}:
        raise ValueError("unsupported timeframe")
    if not normalized_strategy or len(normalized_strategy) > 64:
        raise ValueError("strategy is required and must be at most 64 characters")
    return normalized_symbol, normalized_timeframe, normalized_strategy


def _account_state(connection: sqlite3.Connection, symbol: str) -> tuple[int, int]:
    cash_cents = int(
        connection.execute(
            "SELECT cash_cents FROM paper_accounts WHERE id = ?", (ACCOUNT_ID,)
        ).fetchone()["cash_cents"]
    )
    return cash_cents, _shares(connection, symbol)


def _execution_payload(
    connection: sqlite3.Connection,
    row: sqlite3.Row,
    *,
    idempotent_replay: bool = False,
) -> dict[str, Any]:
    order = None
    if row["order_id"] is not None:
        order_row = connection.execute(
            f"{ORDER_QUERY} WHERE orders.id = ?", (row["order_id"],)
        ).fetchone()
        order = _order_payload(order_row) if order_row is not None else None
    return {
        "id": int(row["id"]),
        "session_id": row["session_id"],
        "account_id": int(row["account_id"]),
        "strategy": row["strategy"],
        "symbol": row["symbol"],
        "timeframe": row["timeframe"],
        "candle_timestamp": row["candle_timestamp"],
        "snapshot_id": row["snapshot_id"],
        "decision_id": row["decision_id"],
        "provider_mode": row["provider_mode"],
        "requested_action": row["requested_action"],
        "decision_created_at": row["decision_created_at"],
        "max_age_seconds": int(row["max_age_seconds"]),
        "outcome": row["outcome"],
        "reason": row["reason"],
        "order": order,
        "fill_id": int(row["fill_id"]) if row["fill_id"] is not None else None,
        "pnl_history_id": (
            int(row["pnl_history_id"]) if row["pnl_history_id"] is not None else None
        ),
        "resulting_account": {
            "cash_balance": (
                int(row["cash_after_cents"]) / 100
                if row["cash_after_cents"] is not None
                else None
            ),
            "position_quantity": row["position_after_quantity"],
        },
        "trace": json.loads(str(row["trace_json"])),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "idempotent_replay": idempotent_replay,
    }


def _session_payload(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "id": row["id"],
        "account_id": int(row["account_id"]),
        "strategy": row["strategy"],
        "symbol": row["symbol"],
        "timeframe": row["timeframe"],
        "active": bool(row["active"]),
        "started_at": row["started_at"],
        "stopped_at": row["stopped_at"],
    }


def _cancel_pending_session_orders(
    connection: sqlite3.Connection,
    *,
    session_id: str,
    timestamp: str,
    reason: str,
) -> None:
    rows = connection.execute(
        """
        SELECT execution.id, execution.order_id, execution.symbol
        FROM paper_automation_executions AS execution
        JOIN paper_orders AS orders ON orders.id = execution.order_id
        WHERE execution.session_id = ?
          AND execution.outcome = 'pending'
          AND orders.status = 'pending'
        """,
        (session_id,),
    ).fetchall()
    for row in rows:
        cash_cents, shares = _account_state(connection, str(row["symbol"]))
        connection.execute(
            """
            UPDATE paper_orders
            SET status = 'rejected', rejection_reason = ?
            WHERE id = ? AND status = 'pending'
            """,
            (reason, row["order_id"]),
        )
        connection.execute(
            """
            UPDATE paper_automation_executions
            SET outcome = 'skipped', reason = ?, cash_after_cents = ?,
                position_after_quantity = ?, updated_at = ?
            WHERE id = ? AND outcome = 'pending'
            """,
            (reason, cash_cents, shares, timestamp, row["id"]),
        )


def start_automation(
    database_path: str | Path,
    *,
    symbol: str,
    timeframe: str,
    strategy: str = DEFAULT_STRATEGY,
) -> dict[str, Any]:
    normalized_symbol, normalized_timeframe, normalized_strategy = _normalized_context(
        symbol=symbol,
        timeframe=timeframe,
        strategy=strategy,
    )
    timestamp = utc_now()
    session_id = f"automation_{uuid.uuid4().hex}"
    with _connect(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            _ensure_account(
                connection,
                starting_cash=configured_starting_cash(),
                timestamp=timestamp,
            )
            active_rows = connection.execute(
                """
                SELECT * FROM paper_automation_sessions
                WHERE account_id = ? AND active = 1
                """,
                (ACCOUNT_ID,),
            ).fetchall()
            for row in active_rows:
                _cancel_pending_session_orders(
                    connection,
                    session_id=str(row["id"]),
                    timestamp=timestamp,
                    reason="Paper automation was superseded by a new Start request before fill.",
                )
            connection.execute(
                """
                UPDATE paper_automation_sessions
                SET active = 0, stopped_at = ?
                WHERE account_id = ? AND active = 1
                """,
                (timestamp, ACCOUNT_ID),
            )
            connection.execute(
                """
                INSERT INTO paper_automation_sessions (
                    id, account_id, strategy, symbol, timeframe,
                    active, started_at, stopped_at
                ) VALUES (?, ?, ?, ?, ?, 1, ?, NULL)
                """,
                (
                    session_id,
                    ACCOUNT_ID,
                    normalized_strategy,
                    normalized_symbol,
                    normalized_timeframe,
                    timestamp,
                ),
            )
            row = connection.execute(
                "SELECT * FROM paper_automation_sessions WHERE id = ?", (session_id,)
            ).fetchone()
            connection.commit()
            return _session_payload(row) or {}
        except Exception:
            connection.rollback()
            raise


def stop_automation(
    database_path: str | Path,
    *,
    session_id: str,
) -> dict[str, Any]:
    normalized_session_id = str(session_id or "").strip()
    if not normalized_session_id:
        raise ValueError("session_id is required")
    timestamp = utc_now()
    with _connect(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            row = connection.execute(
                "SELECT * FROM paper_automation_sessions WHERE id = ?",
                (normalized_session_id,),
            ).fetchone()
            if row is None:
                raise ValueError("paper automation session was not found")
            _cancel_pending_session_orders(
                connection,
                session_id=normalized_session_id,
                timestamp=timestamp,
                reason="Paper automation was stopped before the pending order filled.",
            )
            connection.execute(
                """
                UPDATE paper_automation_sessions
                SET active = 0, stopped_at = COALESCE(stopped_at, ?)
                WHERE id = ?
                """,
                (timestamp, normalized_session_id),
            )
            updated = connection.execute(
                "SELECT * FROM paper_automation_sessions WHERE id = ?",
                (normalized_session_id,),
            ).fetchone()
            connection.commit()
            return _session_payload(updated) or {}
        except Exception:
            connection.rollback()
            raise


def get_active_automation(
    database_path: str | Path,
    *,
    symbol: str,
    timeframe: str,
    strategy: str = DEFAULT_STRATEGY,
) -> dict[str, Any] | None:
    normalized_symbol, normalized_timeframe, normalized_strategy = _normalized_context(
        symbol=symbol,
        timeframe=timeframe,
        strategy=strategy,
    )
    with _connect(database_path) as connection:
        row = connection.execute(
            """
            SELECT * FROM paper_automation_sessions
            WHERE account_id = ? AND strategy = ? AND symbol = ?
              AND timeframe = ? AND active = 1
            ORDER BY started_at DESC
            LIMIT 1
            """,
            (
                ACCOUNT_ID,
                normalized_strategy,
                normalized_symbol,
                normalized_timeframe,
            ),
        ).fetchone()
    return _session_payload(row)


def _insert_skip(
    connection: sqlite3.Connection,
    *,
    session: sqlite3.Row,
    candle_timestamp: str,
    reason: str,
    timestamp: str,
    snapshot_id: str | None = None,
    decision_id: str | None = None,
    provider_mode: str | None = None,
    requested_action: str | None = None,
    decision_created_at: str | None = None,
    trace: dict[str, Any] | None = None,
) -> sqlite3.Row:
    existing = connection.execute(
        """
        SELECT * FROM paper_automation_executions
        WHERE account_id = ? AND strategy = ? AND symbol = ?
          AND timeframe = ? AND candle_timestamp = ?
        """,
        (
            ACCOUNT_ID,
            session["strategy"],
            session["symbol"],
            session["timeframe"],
            candle_timestamp,
        ),
    ).fetchone()
    if existing is not None:
        return existing
    cash_cents, shares = _account_state(connection, str(session["symbol"]))
    cursor = connection.execute(
        """
        INSERT INTO paper_automation_executions (
            session_id, account_id, strategy, symbol, timeframe,
            candle_timestamp, snapshot_id, decision_id, provider_mode,
            requested_action, decision_created_at, max_age_seconds,
            outcome, reason, order_id, fill_id, pnl_history_id,
            cash_after_cents, position_after_quantity, trace_json,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'skipped', ?,
                  NULL, NULL, NULL, ?, ?, ?, ?, ?)
        """,
        (
            session["id"],
            ACCOUNT_ID,
            session["strategy"],
            session["symbol"],
            session["timeframe"],
            candle_timestamp,
            snapshot_id,
            decision_id,
            provider_mode,
            requested_action,
            decision_created_at,
            configured_max_decision_age_seconds(),
            reason,
            cash_cents,
            shares,
            json.dumps(trace or {}, sort_keys=True),
            timestamp,
            timestamp,
        ),
    )
    return connection.execute(
        "SELECT * FROM paper_automation_executions WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()


def record_automation_skip(
    database_path: str | Path,
    *,
    session_id: str,
    candle_timestamp: str,
    reason: str,
) -> dict[str, Any]:
    normalized_reason = str(reason or "").strip()
    if not normalized_reason:
        raise ValueError("a skip reason is required")
    normalized_candle = str(candle_timestamp or "").strip()
    parse_utc(normalized_candle)
    timestamp = utc_now()
    with _connect(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            session = connection.execute(
                "SELECT * FROM paper_automation_sessions WHERE id = ?",
                (str(session_id or "").strip(),),
            ).fetchone()
            if session is None:
                raise ValueError("paper automation session was not found")
            existing = connection.execute(
                """
                SELECT * FROM paper_automation_executions
                WHERE account_id = ? AND strategy = ? AND symbol = ?
                  AND timeframe = ? AND candle_timestamp = ?
                """,
                (
                    ACCOUNT_ID,
                    session["strategy"],
                    session["symbol"],
                    session["timeframe"],
                    normalized_candle,
                ),
            ).fetchone()
            row = _insert_skip(
                connection,
                session=session,
                candle_timestamp=normalized_candle,
                reason=normalized_reason,
                timestamp=timestamp,
                trace={
                    "crossover": None,
                    "proposal": None,
                    "reviewer_verdict": None,
                    "python_validation": "analysis_failed",
                },
            )
            connection.commit()
            return _execution_payload(
                connection,
                row,
                idempotent_replay=existing is not None,
            )
        except Exception:
            connection.rollback()
            raise


def _decision_age_seconds(created_at: str, now: str) -> float:
    return (parse_utc(now) - parse_utc(created_at)).total_seconds()


def apply_reviewed_decision(
    database_path: str | Path,
    *,
    session_id: str,
    decision_id: str,
) -> dict[str, Any]:
    normalized_session_id = str(session_id or "").strip()
    normalized_decision_id = str(decision_id or "").strip()
    if not normalized_session_id or not normalized_decision_id:
        raise ValueError("session_id and decision_id are required")
    timestamp = utc_now()
    max_age_seconds = configured_max_decision_age_seconds()
    with _connect(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            session = connection.execute(
                "SELECT * FROM paper_automation_sessions WHERE id = ?",
                (normalized_session_id,),
            ).fetchone()
            if session is None:
                raise ValueError("paper automation session was not found")
            existing_decision = connection.execute(
                "SELECT * FROM paper_automation_executions WHERE decision_id = ?",
                (normalized_decision_id,),
            ).fetchone()
            if existing_decision is not None:
                connection.commit()
                return _execution_payload(
                    connection,
                    existing_decision,
                    idempotent_replay=True,
                )

            decision = connection.execute(
                """
                SELECT
                    decisions.id AS decision_id,
                    decisions.snapshot_id,
                    decisions.provider_mode,
                    decisions.proposal,
                    decisions.validation_status,
                    decisions.status_detail,
                    decisions.created_at AS decision_created_at,
                    snapshots.symbol,
                    snapshots.timeframe,
                    snapshots.candle_timestamp,
                    snapshots.order_size,
                    snapshots.market_data_label,
                    snapshots.snapshot_json,
                    chart.automation_eligible,
                    chart.crossover_validation,
                    review.reviewer_verdict,
                    review.reviewer_status,
                    review.final_eligible,
                    review.final_status,
                    review.final_detail
                FROM model_decisions AS decisions
                JOIN decision_snapshots AS snapshots ON snapshots.id = decisions.snapshot_id
                LEFT JOIN decision_chart_analyses AS chart
                    ON chart.decision_id = decisions.id
                LEFT JOIN decision_reviews AS review
                    ON review.decision_id = decisions.id
                WHERE decisions.id = ?
                """,
                (normalized_decision_id,),
            ).fetchone()
            if decision is None:
                raise ValueError("reviewed decision was not found")
            candle_timestamp = str(decision["candle_timestamp"] or "")
            if not candle_timestamp:
                raise ValueError("reviewed decision has no completed candle")

            existing_candle = connection.execute(
                """
                SELECT * FROM paper_automation_executions
                WHERE account_id = ? AND strategy = ? AND symbol = ?
                  AND timeframe = ? AND candle_timestamp = ?
                """,
                (
                    ACCOUNT_ID,
                    session["strategy"],
                    session["symbol"],
                    session["timeframe"],
                    candle_timestamp,
                ),
            ).fetchone()
            if existing_candle is not None:
                connection.commit()
                return _execution_payload(
                    connection,
                    existing_candle,
                    idempotent_replay=True,
                )

            snapshot = json.loads(str(decision["snapshot_json"]))
            action = str(decision["proposal"] or "").lower()
            trace = {
                "crossover": snapshot.get("indicators", {}).get("crossover"),
                "proposal": action or None,
                "reviewer_verdict": decision["reviewer_verdict"],
                "reviewer_status": decision["reviewer_status"],
                "python_validation": decision["validation_status"],
                "python_validation_detail": decision["status_detail"],
                "snapshot_account": snapshot.get("paper_account"),
                "chart_crossover_validation": decision["crossover_validation"],
            }

            skip_reason = None
            if not bool(session["active"]):
                skip_reason = "Paper automation was stopped before the model reply was applied."
            elif (
                decision["symbol"] != session["symbol"]
                or decision["timeframe"] != session["timeframe"]
            ):
                skip_reason = "Decision symbol or interval does not match the active paper automation."
            elif action not in ALLOWED_ACTIONS:
                skip_reason = "Decision did not contain an allowed paper action."
            elif decision["validation_status"] != "validated":
                skip_reason = "Python validation did not approve the reviewed decision."
            elif not bool(decision["final_eligible"]):
                skip_reason = "The independent review did not mark the decision eligible."
            elif not bool(decision["automation_eligible"]):
                skip_reason = "The frozen chart analysis was not eligible for automation."
            elif str(decision["reviewer_verdict"] or "") != "accept":
                skip_reason = "The independent reviewer vetoed the analyst proposal."
            elif str(decision["market_data_label"]) == "RECORDED TEST INPUT" and os.environ.get(
                "PAPER_AUTOMATION_TEST_MODE", ""
            ).strip() != "1":
                skip_reason = (
                    "Recorded test input is restricted to a disposable test account."
                )
            else:
                age_seconds = _decision_age_seconds(
                    str(decision["decision_created_at"]), timestamp
                )
                if age_seconds < -60 or age_seconds > max_age_seconds:
                    skip_reason = (
                        f"Decision age {age_seconds:.0f}s is outside the allowed "
                        f"{max_age_seconds}s window."
                    )

            if skip_reason is not None:
                row = _insert_skip(
                    connection,
                    session=session,
                    candle_timestamp=candle_timestamp,
                    reason=skip_reason,
                    timestamp=timestamp,
                    snapshot_id=decision["snapshot_id"],
                    decision_id=normalized_decision_id,
                    provider_mode=decision["provider_mode"],
                    requested_action=action or None,
                    decision_created_at=decision["decision_created_at"],
                    trace=trace,
                )
                connection.commit()
                return _execution_payload(connection, row)

            cash_cents, shares = _account_state(connection, str(session["symbol"]))
            if action in {"hold", "wait"}:
                reason = (
                    "Hold kept the existing position and created no order."
                    if action == "hold"
                    else "Wait kept the flat paper account in cash and created no order."
                )
                cursor = connection.execute(
                    """
                    INSERT INTO paper_automation_executions (
                        session_id, account_id, strategy, symbol, timeframe,
                        candle_timestamp, snapshot_id, decision_id, provider_mode,
                        requested_action, decision_created_at, max_age_seconds,
                        outcome, reason, order_id, fill_id, pnl_history_id,
                        cash_after_cents, position_after_quantity, trace_json,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'no_order', ?,
                              NULL, NULL, NULL, ?, ?, ?, ?, ?)
                    """,
                    (
                        session["id"],
                        ACCOUNT_ID,
                        session["strategy"],
                        session["symbol"],
                        session["timeframe"],
                        candle_timestamp,
                        decision["snapshot_id"],
                        normalized_decision_id,
                        decision["provider_mode"],
                        action,
                        decision["decision_created_at"],
                        max_age_seconds,
                        reason,
                        cash_cents,
                        shares,
                        json.dumps(trace, sort_keys=True),
                        timestamp,
                        timestamp,
                    ),
                )
                row = connection.execute(
                    "SELECT * FROM paper_automation_executions WHERE id = ?",
                    (cursor.lastrowid,),
                ).fetchone()
                connection.commit()
                return _execution_payload(connection, row)

            order_size = int(decision["order_size"])
            quantity = shares if action == "close" else order_size
            state_reason = None
            if action == "close" and shares <= 0:
                state_reason = "The position became empty before the close order was submitted."
            elif action == "sell" and order_size > shares:
                state_reason = (
                    f"The position has {shares} share(s), below the configured sale of "
                    f"{order_size}."
                )
            elif action == "buy":
                close = Decimal(str(snapshot["market_data"]["candle"]["close"]))
                estimated_cost = int(
                    (close * order_size * 100).quantize(
                        Decimal("1"), rounding=ROUND_HALF_UP
                    )
                )
                if estimated_cost > cash_cents:
                    state_reason = (
                        "Available paper cash changed and no longer covers the configured buy."
                    )
            if state_reason is not None:
                row = _insert_skip(
                    connection,
                    session=session,
                    candle_timestamp=candle_timestamp,
                    reason=state_reason,
                    timestamp=timestamp,
                    snapshot_id=decision["snapshot_id"],
                    decision_id=normalized_decision_id,
                    provider_mode=decision["provider_mode"],
                    requested_action=action,
                    decision_created_at=decision["decision_created_at"],
                    trace=trace,
                )
                connection.commit()
                return _execution_payload(connection, row)

            sequence = int(
                connection.execute(
                    "SELECT market_event_sequence FROM paper_accounts WHERE id = ?",
                    (ACCOUNT_ID,),
                ).fetchone()["market_event_sequence"]
            )
            order_cursor = connection.execute(
                """
                INSERT INTO paper_orders (
                    account_id, request_id, requested_action, symbol, side,
                    quantity, requested_quantity, submission_time,
                    submitted_after_event_sequence, status, rejection_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', NULL)
                """,
                (
                    ACCOUNT_ID,
                    f"automation:{normalized_decision_id}",
                    action,
                    session["symbol"],
                    "buy" if action == "buy" else "sell",
                    quantity,
                    str(order_size) if action != "close" else None,
                    timestamp,
                    sequence,
                ),
            )
            reason = "Approved decision submitted to the simulator for the next eligible price."
            execution_cursor = connection.execute(
                """
                INSERT INTO paper_automation_executions (
                    session_id, account_id, strategy, symbol, timeframe,
                    candle_timestamp, snapshot_id, decision_id, provider_mode,
                    requested_action, decision_created_at, max_age_seconds,
                    outcome, reason, order_id, fill_id, pnl_history_id,
                    cash_after_cents, position_after_quantity, trace_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?,
                          NULL, NULL, ?, ?, ?, ?, ?)
                """,
                (
                    session["id"],
                    ACCOUNT_ID,
                    session["strategy"],
                    session["symbol"],
                    session["timeframe"],
                    candle_timestamp,
                    decision["snapshot_id"],
                    normalized_decision_id,
                    decision["provider_mode"],
                    action,
                    decision["decision_created_at"],
                    max_age_seconds,
                    reason,
                    order_cursor.lastrowid,
                    cash_cents,
                    shares,
                    json.dumps(trace, sort_keys=True),
                    timestamp,
                    timestamp,
                ),
            )
            row = connection.execute(
                "SELECT * FROM paper_automation_executions WHERE id = ?",
                (execution_cursor.lastrowid,),
            ).fetchone()
            connection.commit()
            return _execution_payload(connection, row)
        except Exception:
            connection.rollback()
            raise


def list_automation_executions(
    database_path: str | Path,
    *,
    symbol: str | None = None,
    timeframe: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    normalized_limit = min(max(int(limit), 1), 100)
    clauses = ["account_id = ?"]
    parameters: list[Any] = [ACCOUNT_ID]
    if symbol:
        clauses.append("symbol = ?")
        parameters.append(str(symbol).upper().strip())
    if timeframe:
        clauses.append("timeframe = ?")
        parameters.append(str(timeframe).strip())
    with _connect(database_path) as connection:
        rows = connection.execute(
            f"""
            SELECT * FROM paper_automation_executions
            WHERE {' AND '.join(clauses)}
            ORDER BY id DESC
            LIMIT ?
            """,
            (*parameters, normalized_limit),
        ).fetchall()
        return [_execution_payload(connection, row) for row in rows]
