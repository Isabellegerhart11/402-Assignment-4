"""Verify duplicate, ambiguous-change, revision, and reopen behavior."""

import argparse
import json
from pathlib import Path

from market_db import ObservationRecorder


TEST_SOURCE_TIME = "1796236200000"
TEST_SOURCE_TIME_UTC = "2026-12-02T18:30:00Z"
TEST_SOURCE_TIME_UNIT = "milliseconds since Unix epoch"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    return parser.parse_args()


def summarized_rows(rows: list[dict]) -> list[dict]:
    fields = (
        "id",
        "ticker",
        "source_time_raw",
        "source_time_utc",
        "backend_receipt_time",
        "price",
        "day_volume",
        "is_test_data",
        "supersedes_id",
        "duplicate_count",
        "last_repeat_receipt_time",
    )
    return [{field: row[field] for field in fields} for row in rows]


def main() -> int:
    args = parse_args()
    database_path = Path(args.database).resolve()

    original = {
        "id": "AAPL",
        "price": 101.0,
        "time": TEST_SOURCE_TIME,
        "day_volume": 1_000,
        "last_size": 10,
        "exchange": "TEST",
        "market_hours": 1,
        "test_data_label": "CONSTRUCTED TEST DATA",
    }
    ambiguous_change = {
        **original,
        "price": 101.25,
        "day_volume": 1_010,
        "test_data_label": "CONSTRUCTED TEST DATA - DISTINCT MESSAGE",
    }
    identified_revision = {
        **ambiguous_change,
        "price": 101.5,
        "day_volume": 1_020,
        "test_data_label": "CONSTRUCTED TEST DATA - IDENTIFIED REVISION",
    }
    late_arrival = {
        **original,
        "price": 100.75,
        "time": "1796236140000",
        "day_volume": 990,
        "test_data_label": "CONSTRUCTED TEST DATA - LATE ARRIVAL",
    }

    with ObservationRecorder(database_path) as recorder:
        if recorder.list_observations():
            raise RuntimeError("disposable verification database must start empty")

        first = recorder.record(
            original,
            backend_receipt_time="2026-12-02T23:50:00Z",
            source_time_utc=TEST_SOURCE_TIME_UTC,
            source_time_unit=TEST_SOURCE_TIME_UNIT,
            is_test_data=True,
        )
        repeat = recorder.record(
            original,
            backend_receipt_time="2026-12-02T23:50:01Z",
            source_time_utc=TEST_SOURCE_TIME_UTC,
            source_time_unit=TEST_SOURCE_TIME_UNIT,
            is_test_data=True,
        )
        distinct = recorder.record(
            ambiguous_change,
            backend_receipt_time="2026-12-02T23:50:02Z",
            source_time_utc=TEST_SOURCE_TIME_UTC,
            source_time_unit=TEST_SOURCE_TIME_UNIT,
            is_test_data=True,
        )
        revision = recorder.record(
            identified_revision,
            backend_receipt_time="2026-12-02T23:50:03Z",
            source_time_utc=TEST_SOURCE_TIME_UTC,
            source_time_unit=TEST_SOURCE_TIME_UNIT,
            is_test_data=True,
            supersedes_id=distinct.observation_id,
        )
        late = recorder.record(
            late_arrival,
            backend_receipt_time="2026-12-02T23:50:04Z",
            source_time_utc="2026-12-02T18:29:00Z",
            source_time_unit=TEST_SOURCE_TIME_UNIT,
            is_test_data=True,
        )
        before_restart = recorder.list_observations()
        current_rows = recorder.list_current_observations()

    with ObservationRecorder(database_path) as reopened:
        after_restart = reopened.list_observations()

    assert first.inserted and first.observation_id == 1
    assert repeat.exact_repeat and repeat.observation_id == first.observation_id
    assert not repeat.inserted and repeat.duplicate_count == 1
    assert distinct.inserted and distinct.observation_id == 2
    assert revision.inserted and revision.observation_id == 3
    assert revision.observation_id != distinct.observation_id
    assert late.inserted and late.observation_id == 4
    assert late_arrival["time"] < original["time"]
    assert len(before_restart) == 4
    assert before_restart == after_restart
    assert [row["id"] for row in current_rows] == [1, 3, 4]

    print(
        json.dumps(
            {
                "event": "recorder_verification",
                "data_label": "CONSTRUCTED TEST DATA",
                "database_path": str(database_path),
                "exact_repeat_reused_id": repeat.observation_id,
                "stored_row_count": len(before_restart),
                "current_reader_row_ids": [row["id"] for row in current_rows],
                "rows_before_restart": summarized_rows(before_restart),
                "rows_after_restart": summarized_rows(after_restart),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

