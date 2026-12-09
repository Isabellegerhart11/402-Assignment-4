"""Verify read-only replay against the captured session and constructed edge cases."""

import argparse
import asyncio
import json
from pathlib import Path

from market_db import ObservationRecorder
from market_replay import (
    ReplaySelection,
    ReplayService,
    replay_options,
    stored_observation_count,
)
from market_candles import parse_utc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    parser.add_argument("--constructed-database", required=True)
    return parser.parse_args()


async def collect(service: ReplayService, selection: ReplaySelection) -> list[dict]:
    return [message async for message in service.messages(selection)]


def test_message(source_time: str, price: float, volume: int) -> dict:
    return {
        "id": "TEST-REPLAY",
        "time": source_time,
        "price": price,
        "day_volume": volume,
        "test_data_label": "CONSTRUCTED REPLAY TEST DATA",
    }


def add_constructed_rows(database: Path) -> None:
    if database.exists():
        raise RuntimeError("constructed replay database must not already exist")
    with ObservationRecorder(database) as recorder:
        rows = [
            ("2026-11-09T14:29:59Z", 99, 1000, "2026-11-09T14:29:59Z"),
            ("2026-11-09T14:30:05Z", 100, 1004, "2026-11-09T14:30:05Z"),
            ("2026-11-09T14:30:50Z", 101, 1011, "2026-11-09T14:30:50Z"),
            ("2026-11-09T14:30:20Z", 103, 1009, "2026-11-09T14:31:05Z"),
        ]
        late_id = None
        for source_time, price, volume, receipt_time in rows:
            result = recorder.record(
                test_message(source_time, price, volume),
                backend_receipt_time=receipt_time,
                source_time_utc=source_time,
                source_time_unit="ISO-8601 UTC test timestamp",
                is_test_data=True,
            )
            if source_time == "2026-11-09T14:30:20Z":
                late_id = result.observation_id

        recorder.record(
            test_message("2026-11-09T14:30:20Z", 104, 1009),
            backend_receipt_time="2026-11-09T14:31:10Z",
            source_time_utc="2026-11-09T14:30:20Z",
            source_time_unit="ISO-8601 UTC test timestamp",
            is_test_data=True,
            supersedes_id=late_id,
        )


async def verify(actual_database: Path, constructed_database: Path) -> dict:
    actual_count_before = stored_observation_count(actual_database)
    options = replay_options(actual_database)
    aapl = next(option for option in options if option["symbol"] == "AAPL")
    assert aapl["observation_count"] == actual_count_before == 64

    actual_selection = ReplaySelection(
        symbol="AAPL",
        start=parse_utc("2026-12-03T18:01:00Z"),
        end=parse_utc("2026-12-03T18:01:48Z"),
        timeframe="1m",
        speed=1000,
    )
    actual_service = ReplayService(actual_database)
    first_run = await collect(actual_service, actual_selection)
    count_after_first = stored_observation_count(actual_database)
    second_run = await collect(actual_service, actual_selection)
    count_after_second = stored_observation_count(actual_database)
    assert first_run == second_run
    assert actual_count_before == count_after_first == count_after_second == 64

    actual_updates = [message for message in first_run if message["type"] == "replay_update"]
    actual_final = actual_updates[-1]
    assert actual_final["observation_id"] == 64
    assert actual_final["replay_observation_time"] == "2026-12-03T18:01:48Z"
    assert actual_final["candle"] == {
        "timestamp": "2026-12-03T18:01:00Z",
        "open": 345.49,
        "high": 345.55,
        "low": 345.44,
        "close": 345.53,
        "volume": 22389,
    }
    assert first_run[-1]["replay_status"] == "completed"

    empty_selection = ReplaySelection(
        symbol="AAPL",
        start=parse_utc("2026-12-03T19:00:00Z"),
        end=parse_utc("2026-12-03T19:01:00Z"),
        timeframe="1m",
        speed=1000,
    )
    empty = await collect(actual_service, empty_selection)
    assert empty == [
        {
            "type": "replay_status",
            "mode": "Replay",
            "symbol": "AAPL",
            "interval": "1m",
            "replay_status": "empty",
            "message": "This selection has no recorded observations.",
            "position": 0,
            "total": 0,
            "candle": None,
            "moving_averages": {
                "short_window": 5,
                "long_window": 20,
                "points": [],
            },
            "configured_indicators": [],
        }
    ]

    add_constructed_rows(constructed_database)
    constructed_count_before = stored_observation_count(constructed_database)
    constructed_selection = ReplaySelection(
        symbol="TEST-REPLAY",
        start=parse_utc("2026-11-09T14:30:00Z"),
        end=parse_utc("2026-11-09T14:30:59Z"),
        timeframe="1m",
        speed=1000,
    )
    constructed_service = ReplayService(constructed_database)
    constructed = await collect(constructed_service, constructed_selection)
    constructed_updates = [
        message for message in constructed if message["type"] == "replay_update"
    ]
    assert [message["candle"]["high"] for message in constructed_updates] == [
        100.0,
        101.0,
        103.0,
        104.0,
    ]
    assert [message["candle"]["close"] for message in constructed_updates] == [
        100.0,
        101.0,
        101.0,
        101.0,
    ]
    assert constructed_updates[-1]["candle"]["volume"] == 11
    assert stored_observation_count(constructed_database) == constructed_count_before == 5

    return {
        "event": "market_replay_verification",
        "actual_database": str(actual_database),
        "actual_selection": {
            "symbol": "AAPL",
            "start": "2026-12-03T18:01:00Z",
            "end": "2026-12-03T18:01:48Z",
            "updates": len(actual_updates),
        },
        "actual_final": actual_final,
        "actual_row_counts": [
            actual_count_before,
            count_after_first,
            count_after_second,
        ],
        "runs_identical": first_run == second_run,
        "empty_selection": empty[0],
        "constructed_database": str(constructed_database),
        "constructed_highs": [
            message["candle"]["high"] for message in constructed_updates
        ],
        "constructed_closes": [
            message["candle"]["close"] for message in constructed_updates
        ],
        "constructed_row_count": constructed_count_before,
    }


def main() -> int:
    args = parse_args()
    result = asyncio.run(
        verify(Path(args.database).resolve(), Path(args.constructed_database).resolve())
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
