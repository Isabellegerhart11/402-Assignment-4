"""Long-only, local paper-account execution with idempotent SQLite orders."""

import os
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from market_db import SCHEMA


ACCOUNT_ID = 1
DEFAULT_STARTING_CASH = Decimal("1000.00")
FILL_RULE = (
    "Accepted orders stay pending and fill at the next eligible observed price "
    "after submission. Replay uses only observations as they arrive. Fees are zero."
)


class RequestIdConflict(ValueError):
    """Raised when one stable request ID is reused for a different action."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def configured_starting_cash() -> Decimal:
    raw = os.environ.get("PAPER_STARTING_CASH", str(DEFAULT_STARTING_CASH))
    try:
        value = Decimal(raw)
    except InvalidOperation as error:
        raise ValueError("PAPER_STARTING_CASH must be a non-negative dollar amount") from error
    if not value.is_finite() or value < 0:
        raise ValueError("PAPER_STARTING_CASH must be a non-negative dollar amount")
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _cash_cents(value: Decimal | str | int | float) -> int:
    try:
        decimal_value = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("cash must be a valid dollar amount") from error
    if not decimal_value.is_finite() or decimal_value < 0:
        raise ValueError("cash must be a non-negative dollar amount")
    return int((decimal_value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _connect(database_path: str | Path) -> sqlite3.Connection:
    path = Path(database_path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(SCHEMA)
    return connection


def _ensure_account(
    connection: sqlite3.Connection,
    *,
    starting_cash: Decimal | str | int | float,
    timestamp: str,
) -> None:
    cents = _cash_cents(starting_cash)
    connection.execute(
        """
        INSERT OR IGNORE INTO paper_accounts (
            id, starting_cash_cents, cash_cents, market_event_sequence,
            created_at, updated_at
        ) VALUES (?, ?, ?, 0, ?, ?)
        """,
        (ACCOUNT_ID, cents, cents, timestamp, timestamp),
    )


def initialize_paper_account(
    database_path: str | Path,
    *,
    starting_cash: Decimal | str | int | float | None = None,
) -> dict[str, Any]:
    """Create the one local account if absent without resetting persisted state."""
    timestamp = utc_now()
    with _connect(database_path) as connection:
        _ensure_account(
            connection,
            starting_cash=configured_starting_cash() if starting_cash is None else starting_cash,
            timestamp=timestamp,
        )
    return get_paper_account(database_path)


def _fill_payload(row: sqlite3.Row) -> dict[str, Any] | None:
    if row["fill_id"] is None:
        return None
    return {
        "id": int(row["fill_id"]),
        "order_id": int(row["id"]),
        "price": float(Decimal(str(row["fill_price"]))),
        "gross_amount": int(row["gross_amount_cents"]) / 100,
        "market_observation_id": int(row["market_observation_id"]),
        "execution_time": row["execution_time"],
    }


def _order_payload(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "request_id": row["request_id"],
        "requested_action": row["requested_action"],
        "symbol": row["symbol"],
        "side": row["side"],
        "quantity": int(row["quantity"]) if row["quantity"] is not None else None,
        "requested_quantity": row["requested_quantity"],
        "submission_time": row["submission_time"],
        "status": row["status"],
        "rejection_reason": row["rejection_reason"],
        "fill": _fill_payload(row),
    }


ORDER_QUERY = """
SELECT
    orders.*,
    fills.id AS fill_id,
    fills.price AS fill_price,
    fills.gross_amount_cents,
    fills.market_observation_id,
    fills.execution_time
FROM paper_orders AS orders
LEFT JOIN paper_fills AS fills ON fills.order_id = orders.id
"""

PNL_QUERY = """
SELECT
    history.*,
    orders.requested_action AS order_action,
    orders.quantity AS order_quantity
FROM paper_pnl_history AS history
LEFT JOIN paper_fills AS fills ON fills.id = history.fill_id
LEFT JOIN paper_orders AS orders ON orders.id = fills.order_id
"""


def _pnl_payload(row: sqlite3.Row) -> dict[str, Any]:
    average_cost = (
        float(Decimal(str(row["average_cost"])))
        if row["average_cost"] is not None
        else None
    )
    price = float(Decimal(str(row["price"]))) if row["price"] is not None else None
    if row["event_type"] == "fill":
        action = str(row["order_action"] or "fill")
        quantity = int(row["order_quantity"] or 0)
        event_label = f"{action.title()} {quantity} at fill"
    else:
        event_label = "Completed candle valuation"
    return {
        "id": int(row["id"]),
        "symbol": row["symbol"],
        "event_key": row["event_key"],
        "event_type": row["event_type"],
        "event_label": event_label,
        "event_reference": row["event_reference"],
        "event_time": row["event_time"],
        "recorded_at": row["recorded_at"],
        "price": price,
        "price_source": row["price_source"],
        "valuation_status": row["valuation_status"],
        "cash_balance": int(row["cash_balance_cents"]) / 100,
        "position_quantity": int(row["position_quantity"]),
        "average_cost": average_cost,
        "realized_pnl": int(row["cumulative_realized_cents"]) / 100,
        "unrealized_pnl": (
            int(row["unrealized_pnl_cents"]) / 100
            if row["unrealized_pnl_cents"] is not None
            else None
        ),
        "total_pnl": (
            int(row["total_pnl_cents"]) / 100
            if row["total_pnl_cents"] is not None
            else None
        ),
        "fill_id": int(row["fill_id"]) if row["fill_id"] is not None else None,
        "market_observation_id": (
            int(row["market_observation_id"])
            if row["market_observation_id"] is not None
            else None
        ),
    }


def _account_payload(
    connection: sqlite3.Connection,
    *,
    symbol: str | None = None,
) -> dict[str, Any]:
    account = connection.execute(
        "SELECT * FROM paper_accounts WHERE id = ?", (ACCOUNT_ID,)
    ).fetchone()
    if account is None:
        raise RuntimeError("paper account is not initialized")
    positions = connection.execute(
        """
        SELECT symbol, quantity, updated_at
        FROM paper_positions
        WHERE account_id = ? AND quantity > 0
        ORDER BY symbol
        """,
        (ACCOUNT_ID,),
    ).fetchall()
    orders = connection.execute(
        f"{ORDER_QUERY} WHERE orders.account_id = ? ORDER BY orders.id DESC",
        (ACCOUNT_ID,),
    ).fetchall()
    requested_symbol = symbol.upper().strip() if symbol else None
    pnl_rows: list[sqlite3.Row] = []
    shares_held = 0
    if requested_symbol:
        position = connection.execute(
            """
            SELECT quantity FROM paper_positions
            WHERE account_id = ? AND symbol = ?
            """,
            (ACCOUNT_ID, requested_symbol),
        ).fetchone()
        shares_held = int(position["quantity"]) if position else 0
        pnl_rows = connection.execute(
            f"""{PNL_QUERY}
            WHERE history.account_id = ? AND history.symbol = ?
            ORDER BY history.id
            """,
            (ACCOUNT_ID, requested_symbol),
        ).fetchall()
    pnl_history = [_pnl_payload(row) for row in pnl_rows]
    current_pnl = pnl_history[-1] if pnl_history else None
    if requested_symbol and shares_held > 0 and current_pnl is None:
        current_pnl = {
            "symbol": requested_symbol,
            "valuation_status": "unavailable",
            "realized_pnl": 0,
            "unrealized_pnl": None,
            "total_pnl": None,
            "price": None,
            "price_source": "No usable valuation price",
            "event_time": None,
        }
    return {
        "account_id": ACCOUNT_ID,
        "starting_cash": int(account["starting_cash_cents"]) / 100,
        "cash_balance": int(account["cash_cents"]) / 100,
        "symbol": requested_symbol,
        "shares_held": shares_held,
        "positions": [
            {
                "symbol": row["symbol"],
                "quantity": int(row["quantity"]),
                "updated_at": row["updated_at"],
            }
            for row in positions
        ],
        "orders": [_order_payload(row) for row in orders],
        "pnl_history": pnl_history,
        "current_pnl": current_pnl,
        "fill_rule": FILL_RULE,
        "fees": 0,
    }


def get_paper_account(
    database_path: str | Path,
    *,
    symbol: str | None = None,
    starting_cash: Decimal | str | int | float | None = None,
) -> dict[str, Any]:
    timestamp = utc_now()
    with _connect(database_path) as connection:
        _ensure_account(
            connection,
            starting_cash=configured_starting_cash() if starting_cash is None else starting_cash,
            timestamp=timestamp,
        )
        return _account_payload(connection, symbol=symbol)


def get_paper_account_read_only(
    database_path: str | Path,
    *,
    symbol: str | None = None,
) -> dict[str, Any]:
    """Read an existing account without initializing or changing SQLite state."""
    path = Path(database_path).expanduser().resolve()
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        return _account_payload(connection, symbol=symbol)
    finally:
        connection.close()


def _requested_quantity_text(value: Any) -> str | None:
    if value is None or value == "":
        return None
    try:
        decimal_value = Decimal(str(value))
    except InvalidOperation:
        return str(value)
    if decimal_value.is_finite() and decimal_value == decimal_value.to_integral_value():
        return str(int(decimal_value))
    return str(value)


def _positive_whole_quantity(value: Any) -> int:
    try:
        decimal_value = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError("Quantity must be a positive whole number.") from error
    if (
        not decimal_value.is_finite()
        or decimal_value <= 0
        or decimal_value != decimal_value.to_integral_value()
    ):
        raise ValueError("Quantity must be a positive whole number.")
    return int(decimal_value)


def _shares(connection: sqlite3.Connection, symbol: str) -> int:
    row = connection.execute(
        """
        SELECT quantity FROM paper_positions
        WHERE account_id = ? AND symbol = ?
        """,
        (ACCOUNT_ID, symbol),
    ).fetchone()
    return int(row["quantity"]) if row else 0


def execute_paper_action(
    database_path: str | Path,
    *,
    request_id: str | None,
    action: str,
    symbol: str,
    quantity: Any = None,
    submitted_at: str | None = None,
    starting_cash: Decimal | str | int | float | None = None,
) -> dict[str, Any]:
    """Submit one reusable decision action; hold and wait intentionally do nothing."""
    normalized_action = action.lower().strip()
    normalized_symbol = symbol.upper().strip()
    if normalized_action not in {"buy", "sell", "close", "hold", "wait"}:
        raise ValueError("Action must be buy, sell, close, hold, or wait.")
    if not normalized_symbol:
        raise ValueError("Symbol is required.")
    if normalized_action in {"hold", "wait"}:
        return {
            "outcome": "no_order",
            "action": normalized_action,
            "symbol": normalized_symbol,
            "reason": (
                "Hold keeps the existing position without creating an order."
                if normalized_action == "hold"
                else "Wait stays in cash without creating an order."
            ),
        }
    stable_request_id = str(request_id or "").strip()
    if not stable_request_id or len(stable_request_id) > 128:
        raise ValueError("A stable request_id of 1 to 128 characters is required.")

    timestamp = submitted_at or utc_now()
    requested_quantity = _requested_quantity_text(quantity)
    with _connect(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            _ensure_account(
                connection,
                starting_cash=(
                    configured_starting_cash() if starting_cash is None else starting_cash
                ),
                timestamp=timestamp,
            )
            existing = connection.execute(
                f"{ORDER_QUERY} WHERE orders.request_id = ?",
                (stable_request_id,),
            ).fetchone()
            if existing is not None:
                if (
                    existing["requested_action"] != normalized_action
                    or existing["symbol"] != normalized_symbol
                    or existing["requested_quantity"] != requested_quantity
                ):
                    raise RequestIdConflict(
                        "This request_id is already attached to a different paper action."
                    )
                result = {
                    "outcome": "order",
                    "idempotent_replay": True,
                    "order": _order_payload(existing),
                    "account": _account_payload(connection, symbol=normalized_symbol),
                }
                connection.commit()
                return result

            shares = _shares(connection, normalized_symbol)
            rejection_reason: str | None = None
            order_quantity: int | None = None
            if normalized_action == "close":
                if shares <= 0:
                    rejection_reason = "Cannot close an empty position."
                else:
                    order_quantity = shares
            else:
                try:
                    order_quantity = _positive_whole_quantity(quantity)
                except ValueError as error:
                    rejection_reason = str(error)

            side = "buy" if normalized_action == "buy" else "sell"
            if (
                rejection_reason is None
                and side == "sell"
                and order_quantity is not None
                and order_quantity > shares
            ):
                rejection_reason = (
                    f"Cannot sell {order_quantity} "
                    f"{'share' if order_quantity == 1 else 'shares'}; "
                    f"position holds {shares}."
                )
            sequence = connection.execute(
                "SELECT market_event_sequence FROM paper_accounts WHERE id = ?",
                (ACCOUNT_ID,),
            ).fetchone()["market_event_sequence"]
            cursor = connection.execute(
                """
                INSERT INTO paper_orders (
                    account_id, request_id, requested_action, symbol, side,
                    quantity, requested_quantity, submission_time,
                    submitted_after_event_sequence, status, rejection_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ACCOUNT_ID,
                    stable_request_id,
                    normalized_action,
                    normalized_symbol,
                    side,
                    order_quantity,
                    requested_quantity,
                    timestamp,
                    int(sequence),
                    "rejected" if rejection_reason else "pending",
                    rejection_reason,
                ),
            )
            order = connection.execute(
                f"{ORDER_QUERY} WHERE orders.id = ?", (cursor.lastrowid,)
            ).fetchone()
            result = {
                "outcome": "order",
                "idempotent_replay": False,
                "order": _order_payload(order),
                "account": _account_payload(connection, symbol=normalized_symbol),
            }
            connection.commit()
            return result
        except Exception:
            connection.rollback()
            raise


def _price_text(value: Any) -> str:
    try:
        price = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("observed price must be numeric") from error
    if not price.is_finite() or price <= 0:
        raise ValueError("observed price must be positive")
    return format(price.normalize(), "f")


def _signed_cents(value: Decimal) -> int:
    return int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _accounting_state(
    connection: sqlite3.Connection,
    symbol: str,
) -> tuple[Decimal | None, int]:
    row = connection.execute(
        """
        SELECT average_cost, cumulative_realized_cents
        FROM paper_position_accounting
        WHERE account_id = ? AND symbol = ?
        """,
        (ACCOUNT_ID, symbol),
    ).fetchone()
    if row is None:
        return None, 0
    average_cost = (
        Decimal(str(row["average_cost"]))
        if row["average_cost"] is not None
        else None
    )
    return average_cost, int(row["cumulative_realized_cents"])


def _save_accounting_state(
    connection: sqlite3.Connection,
    *,
    symbol: str,
    average_cost: Decimal | None,
    cumulative_realized_cents: int,
    timestamp: str,
) -> None:
    connection.execute(
        """
        INSERT INTO paper_position_accounting (
            account_id, symbol, average_cost,
            cumulative_realized_cents, updated_at
        ) VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(account_id, symbol) DO UPDATE SET
            average_cost = excluded.average_cost,
            cumulative_realized_cents = excluded.cumulative_realized_cents,
            updated_at = excluded.updated_at
        """,
        (
            ACCOUNT_ID,
            symbol,
            _price_text(average_cost) if average_cost is not None else None,
            cumulative_realized_cents,
            timestamp,
        ),
    )


def _automation_fill_guard(
    connection: sqlite3.Connection,
    *,
    order_id: int,
    timestamp: str,
) -> tuple[sqlite3.Row | None, str | None]:
    execution = connection.execute(
        """
        SELECT execution.*, session.active AS session_active
        FROM paper_automation_executions AS execution
        JOIN paper_automation_sessions AS session ON session.id = execution.session_id
        WHERE execution.order_id = ?
        """,
        (order_id,),
    ).fetchone()
    if execution is None:
        return None, None
    if execution["outcome"] != "pending" or execution["fill_id"] is not None:
        return execution, "This automated decision was already handled before fill."
    if not bool(execution["session_active"]):
        return execution, "Paper automation was stopped before the pending order filled."
    created_at = datetime.fromisoformat(
        str(execution["decision_created_at"]).replace("Z", "+00:00")
    )
    fill_time = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
    age_seconds = (fill_time - created_at).total_seconds()
    maximum = int(execution["max_age_seconds"])
    disposable_test_mode = os.environ.get("PAPER_AUTOMATION_TEST_MODE", "").strip() == "1"
    if not disposable_test_mode and (age_seconds < -60 or age_seconds > maximum):
        return execution, (
            f"Decision age {age_seconds:.0f}s is outside the allowed {maximum}s window at fill."
        )
    return execution, None


def _record_automation_skip_at_fill(
    connection: sqlite3.Connection,
    *,
    execution: sqlite3.Row | None,
    reason: str,
    cash_cents: int,
    shares: int,
    timestamp: str,
) -> None:
    if execution is None:
        return
    connection.execute(
        """
        UPDATE paper_automation_executions
        SET outcome = 'skipped', reason = ?, cash_after_cents = ?,
            position_after_quantity = ?, updated_at = ?
        WHERE id = ? AND outcome = 'pending'
        """,
        (reason, cash_cents, shares, timestamp, execution["id"]),
    )


def process_market_observation(
    database_path: str | Path,
    *,
    observation_id: int,
    executed_at: str | None = None,
    starting_cash: Decimal | str | int | float | None = None,
) -> list[dict[str, Any]]:
    """Fill eligible pending orders and update cash/shares in one transaction."""
    timestamp = executed_at or utc_now()
    with _connect(database_path) as connection:
        observation = connection.execute(
            """
            SELECT id, ticker, price FROM market_observations WHERE id = ?
            """,
            (observation_id,),
        ).fetchone()
        if observation is None:
            raise ValueError("market observation does not exist")
        if observation["price"] is None:
            return []
        symbol = str(observation["ticker"]).upper()
        price = Decimal(_price_text(observation["price"]))

        connection.execute("BEGIN IMMEDIATE")
        try:
            _ensure_account(
                connection,
                starting_cash=(
                    configured_starting_cash() if starting_cash is None else starting_cash
                ),
                timestamp=timestamp,
            )
            connection.execute(
                """
                UPDATE paper_accounts
                SET market_event_sequence = market_event_sequence + 1,
                    updated_at = ?
                WHERE id = ?
                """,
                (timestamp, ACCOUNT_ID),
            )
            sequence = int(
                connection.execute(
                    "SELECT market_event_sequence FROM paper_accounts WHERE id = ?",
                    (ACCOUNT_ID,),
                ).fetchone()["market_event_sequence"]
            )
            orders = connection.execute(
                """
                SELECT * FROM paper_orders
                WHERE account_id = ?
                  AND symbol = ?
                  AND status = 'pending'
                  AND submitted_after_event_sequence < ?
                ORDER BY id
                """,
                (ACCOUNT_ID, symbol, sequence),
            ).fetchall()
            processed: list[dict[str, Any]] = []
            for order in orders:
                automation_execution, automation_rejection = _automation_fill_guard(
                    connection,
                    order_id=int(order["id"]),
                    timestamp=timestamp,
                )
                if automation_rejection is not None:
                    cash_cents = int(
                        connection.execute(
                            "SELECT cash_cents FROM paper_accounts WHERE id = ?",
                            (ACCOUNT_ID,),
                        ).fetchone()["cash_cents"]
                    )
                    shares = _shares(connection, symbol)
                    connection.execute(
                        """
                        UPDATE paper_orders
                        SET status = 'rejected', rejection_reason = ?
                        WHERE id = ?
                        """,
                        (automation_rejection, order["id"]),
                    )
                    _record_automation_skip_at_fill(
                        connection,
                        execution=automation_execution,
                        reason=automation_rejection,
                        cash_cents=cash_cents,
                        shares=shares,
                        timestamp=timestamp,
                    )
                    updated = connection.execute(
                        f"{ORDER_QUERY} WHERE orders.id = ?", (order["id"],)
                    ).fetchone()
                    processed.append(_order_payload(updated))
                    continue
                quantity = int(order["quantity"])
                gross_cents = int(
                    (price * quantity * 100).quantize(
                        Decimal("1"), rounding=ROUND_HALF_UP
                    )
                )
                account = connection.execute(
                    "SELECT cash_cents FROM paper_accounts WHERE id = ?",
                    (ACCOUNT_ID,),
                ).fetchone()
                cash_cents = int(account["cash_cents"])
                shares = _shares(connection, symbol)
                average_cost, cumulative_realized_cents = _accounting_state(
                    connection, symbol
                )
                rejection_reason: str | None = None
                if order["side"] == "buy" and gross_cents > cash_cents:
                    rejection_reason = (
                        f"Insufficient cash: order needs ${gross_cents / 100:,.2f} "
                        f"but account has ${cash_cents / 100:,.2f}."
                    )
                elif order["side"] == "sell" and quantity > shares:
                    rejection_reason = (
                        f"Cannot fill sale of {quantity} "
                        f"{'share' if quantity == 1 else 'shares'}; position holds {shares}."
                    )
                elif shares > 0 and average_cost is None:
                    rejection_reason = (
                        "Average purchase cost is unavailable for the existing position."
                    )

                if rejection_reason:
                    connection.execute(
                        """
                        UPDATE paper_orders
                        SET status = 'rejected', rejection_reason = ?
                        WHERE id = ?
                        """,
                        (rejection_reason, order["id"]),
                    )
                    _record_automation_skip_at_fill(
                        connection,
                        execution=automation_execution,
                        reason=rejection_reason,
                        cash_cents=cash_cents,
                        shares=shares,
                        timestamp=timestamp,
                    )
                else:
                    next_cash = (
                        cash_cents - gross_cents
                        if order["side"] == "buy"
                        else cash_cents + gross_cents
                    )
                    next_shares = (
                        shares + quantity
                        if order["side"] == "buy"
                        else shares - quantity
                    )
                    if order["side"] == "buy":
                        existing_cost = (average_cost or Decimal("0")) * shares
                        row_average_cost = (
                            existing_cost + (price * quantity)
                        ) / next_shares
                        next_average_cost = row_average_cost
                        next_realized_cents = cumulative_realized_cents
                    else:
                        if average_cost is None:
                            raise RuntimeError("sale reached fill without an average cost")
                        row_average_cost = average_cost
                        realized_delta_cents = _signed_cents(
                            (price - average_cost) * quantity
                        )
                        next_realized_cents = (
                            cumulative_realized_cents + realized_delta_cents
                        )
                        next_average_cost = average_cost if next_shares else None
                    unrealized_cents = (
                        _signed_cents((price - row_average_cost) * next_shares)
                        if next_shares
                        else 0
                    )
                    total_pnl_cents = next_realized_cents + unrealized_cents
                    connection.execute(
                        """
                        UPDATE paper_accounts
                        SET cash_cents = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (next_cash, timestamp, ACCOUNT_ID),
                    )
                    connection.execute(
                        """
                        INSERT INTO paper_positions (
                            account_id, symbol, quantity, updated_at
                        ) VALUES (?, ?, ?, ?)
                        ON CONFLICT(account_id, symbol) DO UPDATE SET
                            quantity = excluded.quantity,
                            updated_at = excluded.updated_at
                        """,
                        (ACCOUNT_ID, symbol, next_shares, timestamp),
                    )
                    _save_accounting_state(
                        connection,
                        symbol=symbol,
                        average_cost=next_average_cost,
                        cumulative_realized_cents=next_realized_cents,
                        timestamp=timestamp,
                    )
                    connection.execute(
                        "UPDATE paper_orders SET status = 'filled' WHERE id = ?",
                        (order["id"],),
                    )
                    fill_cursor = connection.execute(
                        """
                        INSERT INTO paper_fills (
                            order_id, price, gross_amount_cents,
                            market_observation_id, execution_time
                        ) VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            order["id"],
                            _price_text(price),
                            gross_cents,
                            int(observation["id"]),
                            timestamp,
                        ),
                    )
                    fill_id = int(fill_cursor.lastrowid)
                    pnl_cursor = connection.execute(
                        """
                        INSERT INTO paper_pnl_history (
                            account_id, symbol, event_key, event_type,
                            event_reference, event_time, recorded_at,
                            price, price_source, valuation_status,
                            cash_balance_cents, position_quantity, average_cost,
                            cumulative_realized_cents, unrealized_pnl_cents,
                            total_pnl_cents, fill_id, market_observation_id
                        ) VALUES (?, ?, ?, 'fill', ?, ?, ?, ?, ?, 'available',
                                  ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ACCOUNT_ID,
                            symbol,
                            f"fill:{fill_id}",
                            f"order:{int(order['id'])}:fill:{fill_id}",
                            timestamp,
                            timestamp,
                            _price_text(price),
                            f"Simulated fill from market observation #{int(observation['id'])}",
                            next_cash,
                            next_shares,
                            _price_text(row_average_cost),
                            next_realized_cents,
                            unrealized_cents,
                            total_pnl_cents,
                            fill_id,
                            int(observation["id"]),
                        ),
                    )
                    if automation_execution is not None:
                        connection.execute(
                            """
                            UPDATE paper_automation_executions
                            SET outcome = 'filled',
                                reason = 'Approved reviewed decision filled under simulator rules.',
                                fill_id = ?, pnl_history_id = ?,
                                cash_after_cents = ?, position_after_quantity = ?,
                                updated_at = ?
                            WHERE id = ? AND outcome = 'pending'
                            """,
                            (
                                fill_id,
                                int(pnl_cursor.lastrowid),
                                next_cash,
                                next_shares,
                                timestamp,
                                automation_execution["id"],
                            ),
                        )
                updated = connection.execute(
                    f"{ORDER_QUERY} WHERE orders.id = ?", (order["id"],)
                ).fetchone()
                processed.append(_order_payload(updated))
            connection.commit()
            return processed
        except Exception:
            connection.rollback()
            raise


def record_completed_candle_valuation(
    database_path: str | Path,
    *,
    symbol: str,
    timeframe: str,
    candle_timestamp: str,
    price: Any,
    market_observation_id: int | None = None,
    recorded_at: str | None = None,
    starting_cash: Decimal | str | int | float | None = None,
) -> dict[str, Any] | None:
    """Record one idempotent completed-candle valuation for an open position."""
    normalized_symbol = symbol.upper().strip()
    normalized_timeframe = timeframe.strip()
    if not normalized_symbol or not normalized_timeframe:
        raise ValueError("symbol and timeframe are required for valuation")
    timestamp = recorded_at or utc_now()
    event_key = f"candle:{normalized_timeframe}:{candle_timestamp}"
    event_reference = f"{normalized_timeframe} candle:{candle_timestamp}"
    with _connect(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            _ensure_account(
                connection,
                starting_cash=(
                    configured_starting_cash() if starting_cash is None else starting_cash
                ),
                timestamp=timestamp,
            )
            marker = connection.execute(
                """
                INSERT OR IGNORE INTO paper_pnl_processed_events (
                    account_id, symbol, event_key, event_type,
                    event_time, processed_at
                ) VALUES (?, ?, ?, 'valuation', ?, ?)
                """,
                (
                    ACCOUNT_ID,
                    normalized_symbol,
                    event_key,
                    candle_timestamp,
                    timestamp,
                ),
            )
            if marker.rowcount == 0:
                existing = connection.execute(
                    f"""{PNL_QUERY}
                    WHERE history.account_id = ?
                      AND history.symbol = ?
                      AND history.event_key = ?
                    """,
                    (ACCOUNT_ID, normalized_symbol, event_key),
                ).fetchone()
                connection.commit()
                return _pnl_payload(existing) if existing else None

            shares = _shares(connection, normalized_symbol)
            if shares <= 0:
                connection.commit()
                return None
            average_cost, cumulative_realized_cents = _accounting_state(
                connection, normalized_symbol
            )
            cash_cents = int(
                connection.execute(
                    "SELECT cash_cents FROM paper_accounts WHERE id = ?",
                    (ACCOUNT_ID,),
                ).fetchone()["cash_cents"]
            )
            valuation_price: Decimal | None = None
            if price not in (None, ""):
                try:
                    valuation_price = Decimal(_price_text(price))
                except ValueError:
                    valuation_price = None
            available = valuation_price is not None and average_cost is not None
            if available:
                unrealized_cents = _signed_cents(
                    (valuation_price - average_cost) * shares
                )
                total_pnl_cents = cumulative_realized_cents + unrealized_cents
            else:
                unrealized_cents = None
                total_pnl_cents = None
            cursor = connection.execute(
                """
                INSERT INTO paper_pnl_history (
                    account_id, symbol, event_key, event_type,
                    event_reference, event_time, recorded_at,
                    price, price_source, valuation_status,
                    cash_balance_cents, position_quantity, average_cost,
                    cumulative_realized_cents, unrealized_pnl_cents,
                    total_pnl_cents, fill_id, market_observation_id
                ) VALUES (?, ?, ?, 'valuation', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                          NULL, ?)
                """,
                (
                    ACCOUNT_ID,
                    normalized_symbol,
                    event_key,
                    event_reference,
                    candle_timestamp,
                    timestamp,
                    _price_text(valuation_price) if valuation_price is not None else None,
                    f"Completed {normalized_timeframe} candle close",
                    "available" if available else "unavailable",
                    cash_cents,
                    shares,
                    _price_text(average_cost) if average_cost is not None else None,
                    cumulative_realized_cents,
                    unrealized_cents,
                    total_pnl_cents,
                    market_observation_id,
                ),
            )
            row = connection.execute(
                f"{PNL_QUERY} WHERE history.id = ?", (cursor.lastrowid,)
            ).fetchone()
            connection.commit()
            return _pnl_payload(row)
        except Exception:
            connection.rollback()
            raise
