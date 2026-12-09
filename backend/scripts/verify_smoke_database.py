"""Verify the final Prompt 14 disposable SQLite state directly."""

import argparse
import sqlite3
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    return parser.parse_args()


def scalar(connection: sqlite3.Connection, query: str, parameters=()):
    return connection.execute(query, parameters).fetchone()[0]


def main() -> int:
    path = parse_args().database.expanduser().resolve()
    with sqlite3.connect(path) as connection:
        connection.row_factory = sqlite3.Row
        assert scalar(connection, "PRAGMA integrity_check") == "ok"
        account = connection.execute(
            "SELECT starting_cash_cents, cash_cents FROM paper_accounts WHERE id = 1"
        ).fetchone()
        assert tuple(account) == (100_000, 102_500)
        position = scalar(
            connection,
            "SELECT COALESCE(MAX(quantity), 0) FROM paper_positions WHERE symbol = 'AAPL'",
        )
        assert position == 0
        assert scalar(connection, "SELECT COUNT(*) FROM paper_orders") == 3
        assert scalar(connection, "SELECT COUNT(*) FROM paper_fills") == 3
        assert scalar(
            connection,
            "SELECT COALESCE(SUM(duplicate_count), 0) FROM market_observations",
        ) == 1
        assert scalar(
            connection,
            "SELECT COUNT(*) FROM paper_automation_sessions WHERE active = 1",
        ) == 0
        assert scalar(connection, "SELECT COUNT(*) FROM paper_automation_executions") == 5
        assert scalar(
            connection,
            "SELECT COUNT(*) FROM paper_automation_executions WHERE order_id IS NOT NULL",
        ) == 3
        latest = connection.execute(
            """
            SELECT cash_balance_cents, position_quantity,
                   cumulative_realized_cents, unrealized_pnl_cents
            FROM paper_pnl_history
            WHERE symbol = 'AAPL'
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()
        assert tuple(latest) == (102_500, 0, 2_500, 0)
        assert scalar(
            connection,
            """
            SELECT COUNT(*) FROM paper_automation_executions
            WHERE candle_timestamp = '2026-11-09T14:41:00Z'
            """,
        ) == 0
    print(
        "SQLite verified: integrity ok; $1,025 cash; 0 shares; 3 fills; "
        "$25 realized; $0 unrealized; veto/duplicate/stop added no fill."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
