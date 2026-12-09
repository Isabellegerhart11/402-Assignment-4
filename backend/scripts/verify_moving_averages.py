"""Verify SMA warm-up, ties, crossovers, replay, revisions, and forming bars."""

import argparse
import asyncio
import json
from pathlib import Path

from market_candles import parse_utc
from market_db import ObservationRecorder
from market_indicators import calculate_moving_averages, validate_sma_windows
from market_replay import ReplaySelection, ReplayService
from market_timeframes import AggregatedCandle


REFERENCE_CLOSES = [13, 10, 7, 13, 19, 7, 1]
REFERENCE_TIMES = [f"2026-11-09T14:{minute:02d}:00Z" for minute in range(30, 37)]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    parser.add_argument("--browser-database")
    return parser.parse_args()


def candle(timestamp: str, close: float, *, complete: bool = True) -> AggregatedCandle:
    return AggregatedCandle(
        candle={
            "timestamp": timestamp,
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
            "status": "complete",
        },
        volume_status="known",
    )


def reference_candles(*, last_complete: bool = True) -> list[AggregatedCandle]:
    return [
        candle(timestamp, close, complete=last_complete or index < 6)
        for index, (timestamp, close) in enumerate(zip(REFERENCE_TIMES, REFERENCE_CLOSES))
    ]


def values(result, field: str):
    return [getattr(point, field) for point in result.points]


def verify_reference() -> tuple[dict, list[dict]]:
    expected_short = [None, 11.5, 8.5, 10.0, 16.0, 13.0, 4.0]
    expected_long = [None, None, 10.0, 10.0, 13.0, 13.0, 9.0]
    expected_signals = [None, None, None, None, "upward", None, "downward"]
    expected_sides = [None, None, "below", "below", "above", "above", "below"]

    all_at_once = calculate_moving_averages(
        reference_candles(), short_window=2, long_window=3
    )
    assert values(all_at_once, "short") == expected_short
    assert values(all_at_once, "long") == expected_long
    assert values(all_at_once, "signal") == expected_signals
    assert values(all_at_once, "side") == expected_sides

    incremental = []
    source = reference_candles()
    for count in range(1, len(source) + 1):
        revealed = calculate_moving_averages(
            source[:count], short_window=2, long_window=3
        )
        assert revealed.points == all_at_once.points[:count]
        incremental.append(revealed.as_dict())

    forming = calculate_moving_averages(
        reference_candles(last_complete=False), short_window=2, long_window=3
    )
    assert forming.points[-1].comparison == "forming"
    assert forming.points[-1].short is None
    assert forming.points[-1].long is None
    assert forming.points[-1].signal is None
    assert [point.signal for point in forming.points if point.signal] == ["upward"]

    precise = calculate_moving_averages(
        [
            candle("2026-11-09T15:00:00Z", 1.0),
            candle("2026-11-09T15:01:00Z", 0.9999998),
            candle("2026-11-09T15:02:00Z", 1.0000002),
        ],
        short_window=1,
        long_window=2,
    )
    assert precise.points[-1].signal == "upward"
    assert round(precise.points[-1].short, 2) == round(precise.points[-1].long, 2)

    for invalid in [(0, 3), (2, 2), (3, 2), (-1, 3)]:
        try:
            validate_sma_windows(*invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(f"invalid SMA windows accepted: {invalid}")

    return all_at_once.as_dict(), incremental


def test_message(source_time: str, price: float, volume: int) -> dict:
    return {
        "id": "SMA-REFERENCE",
        "time": source_time,
        "price": price,
        "day_volume": volume,
        "test_data_label": "CONSTRUCTED SMA REPLAY TEST DATA",
    }


def create_replay_database(database: Path, *, include_revision: bool = True) -> None:
    if database.exists():
        raise RuntimeError("SMA verification database must not already exist")
    with ObservationRecorder(database) as recorder:
        original_ids: list[int] = []
        for index, close in enumerate(REFERENCE_CLOSES):
            minute = 30 + index
            source_time = f"2026-11-09T14:{minute:02d}:59Z"
            result = recorder.record(
                test_message(source_time, close, 1001 + index),
                backend_receipt_time=source_time,
                source_time_utc=source_time,
                source_time_unit="ISO-8601 UTC test timestamp",
                is_test_data=True,
            )
            original_ids.append(result.observation_id)

        recorder.record(
            test_message("2026-11-09T14:37:01Z", 1, 1008),
            backend_receipt_time="2026-11-09T14:37:01Z",
            source_time_utc="2026-11-09T14:37:01Z",
            source_time_unit="ISO-8601 UTC test timestamp",
            is_test_data=True,
        )
        if include_revision:
            recorder.record(
                test_message("2026-11-09T14:34:59Z", 17, 1005),
                backend_receipt_time="2026-11-09T14:37:05Z",
                source_time_utc="2026-11-09T14:34:59Z",
                source_time_unit="ISO-8601 UTC test timestamp",
                is_test_data=True,
                supersedes_id=original_ids[4],
            )


async def verify_replay(database: Path) -> dict:
    create_replay_database(database)
    selection = ReplaySelection(
        symbol="SMA-REFERENCE",
        start=parse_utc("2026-11-09T14:30:00Z"),
        end=parse_utc("2026-11-09T14:37:59Z"),
        timeframe="1m",
        speed=1000,
        short_window=2,
        long_window=3,
    )
    messages = [message async for message in ReplayService(database).messages(selection)]
    updates = [message for message in messages if message["type"] == "replay_update"]
    assert len(updates) == 9

    completed_counts = [
        sum(point["complete"] for point in update["moving_averages"]["points"])
        for update in updates[:8]
    ]
    assert completed_counts == [0, 1, 2, 3, 4, 5, 6, 7]

    before_revision = updates[7]["moving_averages"]["points"][:7]
    assert [point["short"] for point in before_revision] == [
        None,
        11.5,
        8.5,
        10.0,
        16.0,
        13.0,
        4.0,
    ]
    assert [point["signal"] for point in before_revision] == [
        None,
        None,
        None,
        None,
        "upward",
        None,
        "downward",
    ]

    after_revision = updates[8]["moving_averages"]["points"][:7]
    assert before_revision[4]["short"] == 16.0
    assert after_revision[4]["short"] == 15.0
    assert after_revision[4]["long"] == 37 / 3
    assert [point["signal"] for point in after_revision] == [
        None,
        None,
        None,
        None,
        "upward",
        "downward",
        None,
    ]

    return {
        "database": str(database),
        "updates": len(updates),
        "completed_counts": completed_counts,
        "signals_before_revision": [
            point["signal"] for point in before_revision if point["signal"]
        ],
        "signals_after_revision": [
            point["signal"] for point in after_revision if point["signal"]
        ],
        "fifth_short_before_revision": before_revision[4]["short"],
        "fifth_short_after_revision": after_revision[4]["short"],
        "fifth_long_after_revision": after_revision[4]["long"],
    }


async def verify(database: Path, browser_database: Path | None) -> dict:
    all_at_once, incremental = verify_reference()
    replay = await verify_replay(database)
    if browser_database is not None:
        create_replay_database(browser_database, include_revision=False)
    return {
        "event": "moving_average_verification",
        "all_at_once": all_at_once,
        "incremental_last": incremental[-1],
        "replay": replay,
        "forming_candle_confirmed_signal": False,
        "full_precision_comparison": "passed",
        "window_validation": "passed",
        "browser_database": str(browser_database) if browser_database else None,
    }


def main() -> int:
    args = parse_args()
    result = asyncio.run(
        verify(
            Path(args.database).resolve(),
            Path(args.browser_database).resolve() if args.browser_database else None,
        )
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
