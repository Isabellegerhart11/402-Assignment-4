"""Verify SMA backtest timing, trades, accounting, drawdown, and read-only replay."""

import argparse
import asyncio
import json
from pathlib import Path

from market_db import ObservationRecorder
from market_replay import stored_observation_count
from market_timeframes import AggregatedCandle
from sma_backtest import run_historical_sma_backtest, simulate_sma_strategy


CLOSES = [13, 10, 7, 13, 19, 7, 1, 10]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    return parser.parse_args()


def candle(index: int, close: float, *, complete: bool = True) -> AggregatedCandle:
    minute = 30 + index
    return AggregatedCandle(
        candle={
            "timestamp": f"2026-11-09T14:{minute:02d}:00Z",
            "open": float(close),
            "high": float(close),
            "low": float(close),
            "close": float(close),
            "volume": 1,
        },
        complete=complete,
        coverage={
            "session_date": "2026-11-09",
            "observed_minutes": 1,
            "expected_minutes": 1,
            "missing_minutes": 0,
            "status": "complete" if complete else "partial",
        },
        volume_status="known",
    )


def expected_result(result: dict) -> None:
    assert [trade["side"] for trade in result["trades"]] == ["buy", "sell"]
    assert [trade["signal_time"] for trade in result["trades"]] == [
        "2026-11-09T14:34:00Z",
        "2026-11-09T14:36:00Z",
    ]
    assert [trade["fill_time"] for trade in result["trades"]] == [
        "2026-11-09T14:35:00Z",
        "2026-11-09T14:37:00Z",
    ]
    assert [trade["price"] for trade in result["trades"]] == [7.0, 10.0]
    performance = result["performance"]
    assert performance["starting_cash"] == 1000.0
    assert performance["ending_cash"] == 1030.0
    assert performance["ending_shares"] == 0
    assert performance["ending_equity"] == 1030.0
    assert performance["net_profit"] == 30.0
    assert performance["total_return_pct"] == 3.0
    assert performance["realized_pnl"] == 30.0
    assert performance["unrealized_pnl"] == 0.0
    assert performance["max_drawdown_pct"] == 6.0
    assert performance["trade_count"] == 2
    assert performance["completed_round_trips"] == 1
    assert performance["winning_round_trips"] == 1
    assert performance["win_rate_pct"] == 100.0
    assert result["pending_signal"] is None


def build_database(path: Path) -> None:
    if path.exists():
        raise RuntimeError("backtest verification database must not already exist")
    with ObservationRecorder(path) as recorder:
        for index, close in enumerate(CLOSES):
            minute = 30 + index
            source_time = f"2026-11-09T14:{minute:02d}:59Z"
            recorder.record(
                {
                    "id": "BACKTEST",
                    "time": source_time,
                    "price": close,
                    "day_volume": 1000 + index,
                    "test_data_label": "CONSTRUCTED BACKTEST TEST DATA",
                },
                backend_receipt_time=source_time,
                source_time_utc=source_time,
                source_time_unit="ISO-8601 UTC test timestamp",
                is_test_data=True,
            )
        recorder.record(
            {
                "id": "BACKTEST",
                "time": "2026-11-09T14:38:00Z",
                "price": 10,
                "day_volume": 1008,
                "test_data_label": "CONSTRUCTED BACKTEST TEST DATA",
            },
            backend_receipt_time="2026-11-09T14:38:00Z",
            source_time_utc="2026-11-09T14:38:00Z",
            source_time_unit="ISO-8601 UTC test timestamp",
            is_test_data=True,
        )


async def verify(database: Path) -> dict:
    fixture = [candle(index, close) for index, close in enumerate(CLOSES)]
    fixture.append(candle(8, 999, complete=False))
    batch = simulate_sma_strategy(
        fixture,
        symbol="BACKTEST",
        timeframe="1m",
        short_window=2,
        long_window=3,
        starting_cash=1000,
        order_size=10,
    )
    expected_result(batch)
    assert batch["data"]["completed_candle_count"] == 8

    build_database(database)
    count_before = stored_observation_count(database)
    replay = await run_historical_sma_backtest(
        database,
        symbol="BACKTEST",
        timeframe="1m",
        start="2026-11-09T14:30:00Z",
        end="2026-11-09T14:38:00Z",
        short_window=2,
        long_window=3,
        starting_cash=1000,
        order_size=10,
    )
    expected_result(replay)
    assert replay["data"]["completed_candle_count"] == 8
    assert stored_observation_count(database) == count_before
    assert replay["trades"] == batch["trades"]
    assert replay["performance"] == batch["performance"]

    return {
        "event": "sma_backtest_verification",
        "database": str(database),
        "observation_count": count_before,
        "completed_candles": replay["data"]["completed_candle_count"],
        "trades": replay["trades"],
        "performance": replay["performance"],
        "read_only_observation_count": stored_observation_count(database),
        "batch_matches_incremental": True,
        "forming_candle_ignored": True,
    }


def main() -> int:
    args = parse_args()
    result = asyncio.run(verify(Path(args.database).resolve()))
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
