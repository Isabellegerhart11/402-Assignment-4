"""Verify deterministic long-only paper execution and create a browser fixture."""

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
)


SYMBOL = "PAPER-FIXTURE"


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
            "test_data_label": "CONSTRUCTED PAPER TRADING FIXTURE",
        },
        backend_receipt_time=receipt_time,
        source_time_utc=source_time,
        source_time_unit="ISO-8601 UTC test timestamp",
        is_test_data=True,
    )
    return result.observation_id


def create_browser_fixture(database: Path) -> None:
    if database.exists():
        raise RuntimeError("browser fixture database must not already exist")
    rows = [
        ("2026-11-09T14:29:00Z", "2026-11-09T17:00:00Z", 90, 1000),
        ("2026-11-09T14:30:00Z", "2026-11-09T17:00:06Z", 100, 1001),
        ("2026-11-09T14:31:00Z", "2026-11-09T17:00:12Z", 110, 1002),
        ("2026-11-09T14:32:00Z", "2026-11-09T17:00:18Z", 105, 1003),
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


def verify_fill_rechecks(database: Path) -> dict:
    """Prove accepted orders recheck shared cash and shares at fill time."""
    if database.exists():
        raise RuntimeError("fill-recheck database must not already exist")
    initialize_paper_account(database, starting_cash="1000.00")
    with ObservationRecorder(database) as recorder:
        baseline_id = record_price(
            recorder,
            source_time="2026-11-09T14:29:00Z",
            receipt_time="2026-11-09T17:00:00Z",
            price=90,
            volume=1000,
        )
    process_market_observation(database, observation_id=baseline_id)

    for request_id in ("cash-first", "cash-second"):
        submitted = execute_paper_action(
            database,
            request_id=request_id,
            action="buy",
            symbol=SYMBOL,
            quantity=8,
            starting_cash="1000.00",
        )
        assert submitted["order"]["status"] == "pending"
    with ObservationRecorder(database) as recorder:
        cash_observation_id = record_price(
            recorder,
            source_time="2026-11-09T14:30:00Z",
            receipt_time="2026-11-09T17:00:06Z",
            price=100,
            volume=1001,
        )
    cash_results = process_market_observation(database, observation_id=cash_observation_id)
    assert [order["status"] for order in cash_results] == ["filled", "rejected"]
    assert "Insufficient cash" in cash_results[1]["rejection_reason"]
    after_cash = get_paper_account(database, symbol=SYMBOL)
    assert after_cash["cash_balance"] == 200
    assert after_cash["shares_held"] == 8

    for request_id in ("shares-first", "shares-second"):
        submitted = execute_paper_action(
            database,
            request_id=request_id,
            action="sell",
            symbol=SYMBOL,
            quantity=8,
            starting_cash="1000.00",
        )
        assert submitted["order"]["status"] == "pending"
    with ObservationRecorder(database) as recorder:
        shares_observation_id = record_price(
            recorder,
            source_time="2026-11-09T14:31:00Z",
            receipt_time="2026-11-09T17:00:12Z",
            price=110,
            volume=1002,
        )
    share_results = process_market_observation(
        database, observation_id=shares_observation_id
    )
    assert [order["status"] for order in share_results] == ["filled", "rejected"]
    assert "position holds 0" in share_results[1]["rejection_reason"]
    after_shares = get_paper_account(database, symbol=SYMBOL)
    assert after_shares["cash_balance"] == 1080
    assert after_shares["shares_held"] == 0
    return {
        "cash_recheck": cash_results[1]["rejection_reason"],
        "share_recheck": share_results[1]["rejection_reason"],
        "final_cash": after_shares["cash_balance"],
        "final_shares": after_shares["shares_held"],
    }


def verify(database: Path, browser_database: Path) -> dict:
    if database.exists():
        raise RuntimeError("paper verification database must not already exist")
    initialize_paper_account(database, starting_cash="1000.00")

    hold = execute_paper_action(
        database,
        request_id="hold-does-not-persist",
        action="hold",
        symbol=SYMBOL,
        starting_cash="1000.00",
    )
    wait = execute_paper_action(
        database,
        request_id="wait-does-not-persist",
        action="wait",
        symbol=SYMBOL,
        starting_cash="1000.00",
    )
    assert hold["outcome"] == "no_order"
    assert wait["outcome"] == "no_order"
    assert get_paper_account(database, symbol=SYMBOL)["orders"] == []

    with ObservationRecorder(database) as recorder:
        baseline_id = record_price(
            recorder,
            source_time="2026-11-09T14:29:00Z",
            receipt_time="2026-11-09T17:00:00Z",
            price=90,
            volume=1000,
        )
    process_market_observation(
        database,
        observation_id=baseline_id,
        executed_at="2026-11-09T17:00:00Z",
        starting_cash="1000.00",
    )

    buy = execute_paper_action(
        database,
        request_id="buy-four",
        action="buy",
        symbol=SYMBOL,
        quantity=4,
        submitted_at="2026-11-09T17:00:01Z",
        starting_cash="1000.00",
    )
    assert buy["order"]["status"] == "pending"
    retry_pending = execute_paper_action(
        database,
        request_id="buy-four",
        action="buy",
        symbol=SYMBOL,
        quantity=4,
        submitted_at="2026-11-09T17:00:02Z",
        starting_cash="1000.00",
    )
    assert retry_pending["idempotent_replay"] is True
    assert retry_pending["order"]["id"] == buy["order"]["id"]

    with ObservationRecorder(database) as recorder:
        buy_observation_id = record_price(
            recorder,
            source_time="2026-11-09T14:30:00Z",
            receipt_time="2026-11-09T17:00:06Z",
            price=100,
            volume=1001,
        )
    process_market_observation(
        database,
        observation_id=buy_observation_id,
        executed_at="2026-11-09T17:00:06Z",
        starting_cash="1000.00",
    )
    after_buy = get_paper_account(database, symbol=SYMBOL)
    assert after_buy["cash_balance"] == 600
    assert after_buy["shares_held"] == 4

    retry_filled = execute_paper_action(
        database,
        request_id="buy-four",
        action="buy",
        symbol=SYMBOL,
        quantity=4,
        starting_cash="1000.00",
    )
    assert retry_filled["idempotent_replay"] is True
    assert retry_filled["order"]["fill"]["price"] == 100

    sell = execute_paper_action(
        database,
        request_id="sell-one",
        action="sell",
        symbol=SYMBOL,
        quantity=1,
        submitted_at="2026-11-09T17:00:07Z",
        starting_cash="1000.00",
    )
    assert sell["order"]["status"] == "pending"
    with ObservationRecorder(database) as recorder:
        sell_observation_id = record_price(
            recorder,
            source_time="2026-11-09T14:31:00Z",
            receipt_time="2026-11-09T17:00:12Z",
            price=110,
            volume=1002,
        )
    process_market_observation(
        database,
        observation_id=sell_observation_id,
        executed_at="2026-11-09T17:00:12Z",
        starting_cash="1000.00",
    )
    after_sell = get_paper_account(database, symbol=SYMBOL)
    assert after_sell["cash_balance"] == 710
    assert after_sell["shares_held"] == 3

    close = execute_paper_action(
        database,
        request_id="close-three",
        action="close",
        symbol=SYMBOL,
        submitted_at="2026-11-09T17:00:13Z",
        starting_cash="1000.00",
    )
    assert close["order"]["status"] == "pending"
    assert close["order"]["quantity"] == 3
    with ObservationRecorder(database) as recorder:
        close_observation_id = record_price(
            recorder,
            source_time="2026-11-09T14:32:00Z",
            receipt_time="2026-11-09T17:00:18Z",
            price=105,
            volume=1003,
        )
    process_market_observation(
        database,
        observation_id=close_observation_id,
        executed_at="2026-11-09T17:00:18Z",
        starting_cash="1000.00",
    )

    empty_sale = execute_paper_action(
        database,
        request_id="sell-empty",
        action="sell",
        symbol=SYMBOL,
        quantity=1,
        submitted_at="2026-11-09T17:00:19Z",
        starting_cash="1000.00",
    )
    assert empty_sale["order"]["status"] == "rejected"
    assert "position holds 0" in empty_sale["order"]["rejection_reason"]
    invalid_zero = execute_paper_action(
        database,
        request_id="invalid-zero",
        action="buy",
        symbol=SYMBOL,
        quantity=0,
        submitted_at="2026-11-09T17:00:20Z",
        starting_cash="1000.00",
    )
    assert invalid_zero["order"]["status"] == "rejected"
    assert invalid_zero["order"]["rejection_reason"] == (
        "Quantity must be a positive whole number."
    )

    reopened = get_paper_account(database, symbol=SYMBOL)
    fills = [order["fill"] for order in reopened["orders"] if order["fill"]]
    assert reopened["cash_balance"] == 1025
    assert reopened["shares_held"] == 0
    assert len(fills) == 3
    assert sorted(fill["price"] for fill in fills) == [100, 105, 110]
    with sqlite3.connect(database) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        fill_count = connection.execute("SELECT COUNT(*) FROM paper_fills").fetchone()[0]
        order_count = connection.execute("SELECT COUNT(*) FROM paper_orders").fetchone()[0]
    assert integrity == "ok"
    assert fill_count == 3
    assert order_count == 5

    recheck_database = database.with_name(f"{database.stem}-rechecks.db")
    fill_rechecks = verify_fill_rechecks(recheck_database)
    create_browser_fixture(browser_database)
    return {
        "event": "paper_trading_verification",
        "hold_created_order": False,
        "wait_created_order": False,
        "idempotent_order_id": buy["order"]["id"],
        "after_buy": {"cash": 600, "shares": 4},
        "after_sell": {"cash": 710, "shares": 3},
        "after_close": {"cash": reopened["cash_balance"], "shares": reopened["shares_held"]},
        "empty_sale_rejection": empty_sale["order"]["rejection_reason"],
        "invalid_quantity_rejection": invalid_zero["order"]["rejection_reason"],
        "order_count": order_count,
        "fill_count_after_reopen": fill_count,
        "fill_prices": sorted(fill["price"] for fill in fills),
        "fill_rechecks": fill_rechecks,
        "integrity_check": integrity,
        "database": str(database),
        "recheck_database": str(recheck_database),
        "browser_database": str(browser_database),
    }


def main() -> int:
    args = parse_args()
    result = verify(Path(args.database).resolve(), Path(args.browser_database).resolve())
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
