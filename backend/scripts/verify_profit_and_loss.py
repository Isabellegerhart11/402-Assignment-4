"""Verify weighted-average realized and unrealized paper-account P&L."""

import argparse
import json
import sqlite3
from pathlib import Path

from market_db import ObservationRecorder
from paper_trading import (
    execute_paper_action,
    get_paper_account,
    initialize_paper_account,
    process_market_observation,
    record_completed_candle_valuation,
)


SYMBOL = "PNL-FIXTURE"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    parser.add_argument("--browser-database", required=True)
    return parser.parse_args()


def record_price(
    recorder: ObservationRecorder,
    *,
    source_time: str,
    receipt_time: str,
    price: float,
    volume: int,
) -> int:
    result = recorder.record(
        {
            "id": SYMBOL,
            "time": source_time,
            "price": price,
            "day_volume": volume,
            "test_data_label": "CONSTRUCTED PNL FIXTURE",
        },
        backend_receipt_time=receipt_time,
        source_time_utc=source_time,
        source_time_unit="ISO-8601 UTC test timestamp",
        is_test_data=True,
    )
    return result.observation_id


def add_and_process(
    database: Path,
    *,
    source_time: str,
    receipt_time: str,
    price: float,
    volume: int,
) -> int:
    with ObservationRecorder(database) as recorder:
        observation_id = record_price(
            recorder,
            source_time=source_time,
            receipt_time=receipt_time,
            price=price,
            volume=volume,
        )
    process_market_observation(
        database,
        observation_id=observation_id,
        executed_at=receipt_time,
        starting_cash="1000.00",
    )
    return observation_id


def assert_row(
    row: dict,
    *,
    cash: float,
    shares: int,
    realized: float,
    unrealized: float,
    total: float,
    price: float,
) -> None:
    assert row["cash_balance"] == cash
    assert row["position_quantity"] == shares
    assert row["realized_pnl"] == realized
    assert row["unrealized_pnl"] == unrealized
    assert row["total_pnl"] == total
    assert row["price"] == price
    assert row["valuation_status"] == "available"


def create_browser_fixture(database: Path) -> None:
    if database.exists():
        raise RuntimeError("browser P&L fixture database must not already exist")
    rows = [
        ("2026-11-09T14:29:50Z", "2026-11-09T17:00:00Z", 90, 1000),
        ("2026-11-09T14:30:05Z", "2026-11-09T17:00:06Z", 100, 1001),
        ("2026-11-09T14:30:50Z", "2026-11-09T17:00:12Z", 110, 1002),
        ("2026-11-09T14:31:00Z", "2026-11-09T17:00:18Z", 110, 1003),
        ("2026-11-09T14:31:50Z", "2026-11-09T17:00:24Z", 95, 1004),
        ("2026-11-09T14:32:00Z", "2026-11-09T17:00:30Z", 105, 1005),
    ]
    with ObservationRecorder(database) as recorder:
        for source_time, receipt_time, price, volume in rows:
            record_price(
                recorder,
                source_time=source_time,
                receipt_time=receipt_time,
                price=price,
                volume=volume,
            )
    initialize_paper_account(database, starting_cash="1000.00")


def verify_weighted_average(database: Path) -> dict:
    if database.exists():
        raise RuntimeError("weighted-average database must not already exist")
    initialize_paper_account(database, starting_cash="1000.00")
    add_and_process(
        database,
        source_time="2026-11-09T14:29:50Z",
        receipt_time="2026-11-09T17:00:00Z",
        price=90,
        volume=1000,
    )
    execute_paper_action(
        database,
        request_id="weighted-buy-100",
        action="buy",
        symbol=SYMBOL,
        quantity=2,
        starting_cash="1000.00",
    )
    add_and_process(
        database,
        source_time="2026-11-09T14:30:05Z",
        receipt_time="2026-11-09T17:00:06Z",
        price=100,
        volume=1001,
    )
    execute_paper_action(
        database,
        request_id="weighted-buy-120",
        action="buy",
        symbol=SYMBOL,
        quantity=2,
        starting_cash="1000.00",
    )
    add_and_process(
        database,
        source_time="2026-11-09T14:30:20Z",
        receipt_time="2026-11-09T17:00:12Z",
        price=120,
        volume=1002,
    )
    execute_paper_action(
        database,
        request_id="weighted-sell-130",
        action="sell",
        symbol=SYMBOL,
        quantity=1,
        starting_cash="1000.00",
    )
    add_and_process(
        database,
        source_time="2026-11-09T14:30:40Z",
        receipt_time="2026-11-09T17:00:18Z",
        price=130,
        volume=1003,
    )
    account = get_paper_account(database, symbol=SYMBOL)
    last = account["pnl_history"][-1]
    assert last["average_cost"] == 110
    assert last["realized_pnl"] == 20
    assert last["unrealized_pnl"] == 60
    assert last["total_pnl"] == 80
    assert last["position_quantity"] == 3
    return {
        "average_cost": last["average_cost"],
        "realized": last["realized_pnl"],
        "unrealized": last["unrealized_pnl"],
        "total": last["total_pnl"],
        "shares": last["position_quantity"],
    }


def verify_unavailable(database: Path) -> dict:
    if database.exists():
        raise RuntimeError("unavailable-valuation database must not already exist")
    initialize_paper_account(database, starting_cash="1000.00")
    add_and_process(
        database,
        source_time="2026-11-09T14:29:50Z",
        receipt_time="2026-11-09T17:00:00Z",
        price=90,
        volume=1000,
    )
    execute_paper_action(
        database,
        request_id="unavailable-buy",
        action="buy",
        symbol=SYMBOL,
        quantity=1,
        starting_cash="1000.00",
    )
    observation_id = add_and_process(
        database,
        source_time="2026-11-09T14:30:05Z",
        receipt_time="2026-11-09T17:00:06Z",
        price=100,
        volume=1001,
    )
    row = record_completed_candle_valuation(
        database,
        symbol=SYMBOL,
        timeframe="1m",
        candle_timestamp="2026-11-09T14:30:00Z",
        price=None,
        market_observation_id=observation_id,
        recorded_at="2026-11-09T17:00:07Z",
        starting_cash="1000.00",
    )
    assert row is not None
    assert row["valuation_status"] == "unavailable"
    assert row["price"] is None
    assert row["unrealized_pnl"] is None
    assert row["total_pnl"] is None
    return {
        "status": row["valuation_status"],
        "price": row["price"],
        "unrealized": row["unrealized_pnl"],
        "total": row["total_pnl"],
    }


def verify(database: Path, browser_database: Path) -> dict:
    if database.exists():
        raise RuntimeError("P&L verification database must not already exist")
    initialize_paper_account(database, starting_cash="1000.00")
    add_and_process(
        database,
        source_time="2026-11-09T14:29:50Z",
        receipt_time="2026-11-09T17:00:00Z",
        price=90,
        volume=1000,
    )

    execute_paper_action(
        database,
        request_id="pnl-buy-four",
        action="buy",
        symbol=SYMBOL,
        quantity=4,
        submitted_at="2026-11-09T17:00:01Z",
        starting_cash="1000.00",
    )
    buy_observation_id = add_and_process(
        database,
        source_time="2026-11-09T14:30:05Z",
        receipt_time="2026-11-09T17:00:06Z",
        price=100,
        volume=1001,
    )
    after_buy = get_paper_account(database, symbol=SYMBOL)
    assert len(after_buy["pnl_history"]) == 1
    assert_row(
        after_buy["pnl_history"][0],
        cash=600,
        shares=4,
        realized=0,
        unrealized=0,
        total=0,
        price=100,
    )

    value_110_observation_id = add_and_process(
        database,
        source_time="2026-11-09T14:30:50Z",
        receipt_time="2026-11-09T17:00:12Z",
        price=110,
        volume=1002,
    )
    valuation_110 = record_completed_candle_valuation(
        database,
        symbol=SYMBOL,
        timeframe="1m",
        candle_timestamp="2026-11-09T14:30:00Z",
        price=110,
        market_observation_id=value_110_observation_id,
        recorded_at="2026-11-09T17:00:13Z",
        starting_cash="1000.00",
    )
    duplicate_valuation = record_completed_candle_valuation(
        database,
        symbol=SYMBOL,
        timeframe="1m",
        candle_timestamp="2026-11-09T14:30:00Z",
        price=110,
        market_observation_id=value_110_observation_id,
        recorded_at="2026-11-09T17:00:14Z",
        starting_cash="1000.00",
    )
    assert valuation_110 is not None
    assert duplicate_valuation is not None
    assert valuation_110["id"] == duplicate_valuation["id"]

    execute_paper_action(
        database,
        request_id="pnl-sell-one",
        action="sell",
        symbol=SYMBOL,
        quantity=1,
        submitted_at="2026-11-09T17:00:15Z",
        starting_cash="1000.00",
    )
    add_and_process(
        database,
        source_time="2026-11-09T14:31:00Z",
        receipt_time="2026-11-09T17:00:18Z",
        price=110,
        volume=1003,
    )

    value_95_observation_id = add_and_process(
        database,
        source_time="2026-11-09T14:31:50Z",
        receipt_time="2026-11-09T17:00:24Z",
        price=95,
        volume=1004,
    )
    record_completed_candle_valuation(
        database,
        symbol=SYMBOL,
        timeframe="1m",
        candle_timestamp="2026-11-09T14:31:00Z",
        price=95,
        market_observation_id=value_95_observation_id,
        recorded_at="2026-11-09T17:00:25Z",
        starting_cash="1000.00",
    )
    execute_paper_action(
        database,
        request_id="pnl-close-three",
        action="close",
        symbol=SYMBOL,
        submitted_at="2026-11-09T17:00:26Z",
        starting_cash="1000.00",
    )
    close_observation_id = add_and_process(
        database,
        source_time="2026-11-09T14:32:00Z",
        receipt_time="2026-11-09T17:00:30Z",
        price=105,
        volume=1005,
    )
    process_market_observation(
        database,
        observation_id=close_observation_id,
        starting_cash="1000.00",
    )

    reopened = get_paper_account(database, symbol=SYMBOL)
    history = reopened["pnl_history"]
    assert len(history) == 5
    expected = [
        (600, 4, 0, 0, 0, 100),
        (600, 4, 0, 40, 40, 110),
        (710, 3, 10, 30, 40, 110),
        (710, 3, 10, -15, -5, 95),
        (1025, 0, 25, 0, 25, 105),
    ]
    for row, values in zip(history, expected, strict=True):
        assert_row(
            row,
            cash=values[0],
            shares=values[1],
            realized=values[2],
            unrealized=values[3],
            total=values[4],
            price=values[5],
        )
    assert [row["event_type"] for row in history] == [
        "fill",
        "valuation",
        "fill",
        "valuation",
        "fill",
    ]
    assert all(row["price_source"] for row in history)
    assert all(row["event_time"] for row in history)
    assert reopened["cash_balance"] == 1025
    assert reopened["shares_held"] == 0

    with sqlite3.connect(database) as connection:
        direct_rows = connection.execute(
            """
            SELECT cash_balance_cents, position_quantity,
                   cumulative_realized_cents, unrealized_pnl_cents,
                   total_pnl_cents, price, valuation_status
            FROM paper_pnl_history
            ORDER BY id
            """
        ).fetchall()
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    assert len(direct_rows) == 5
    assert integrity == "ok"

    weighted_database = database.with_name(f"{database.stem}-weighted.db")
    unavailable_database = database.with_name(f"{database.stem}-unavailable.db")
    weighted = verify_weighted_average(weighted_database)
    unavailable = verify_unavailable(unavailable_database)
    create_browser_fixture(browser_database)
    return {
        "event": "profit_and_loss_verification",
        "rows": [
            {
                "cash": row["cash_balance"],
                "shares": row["position_quantity"],
                "realized": row["realized_pnl"],
                "unrealized": row["unrealized_pnl"],
                "total": row["total_pnl"],
                "price": row["price"],
                "source": row["price_source"],
            }
            for row in history
        ],
        "idempotent_valuation_id": valuation_110["id"],
        "history_count_after_reopen": len(history),
        "final_cash": reopened["cash_balance"],
        "final_shares": reopened["shares_held"],
        "weighted_average": weighted,
        "unavailable_valuation": unavailable,
        "integrity_check": integrity,
        "buy_observation_id": buy_observation_id,
        "database": str(database),
        "weighted_database": str(weighted_database),
        "unavailable_database": str(unavailable_database),
        "browser_database": str(browser_database),
    }


def main() -> int:
    args = parse_args()
    result = verify(Path(args.database).resolve(), Path(args.browser_database).resolve())
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
