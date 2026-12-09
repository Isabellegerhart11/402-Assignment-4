"""Verify one-minute candle formation with constructed test observations."""

import argparse
import json
from datetime import datetime
from pathlib import Path

from market_candles import CANDLE_FIELDS, form_candles_from_database, parse_utc
from market_db import ObservationRecorder


BASELINE_TIME = "2026-11-09T14:59:59Z"
MINUTE_START = "2026-11-09T15:00:00Z"
EXPECTED_CANDLE = {
    "timestamp": MINUTE_START,
    "open": 100.0,
    "high": 103.0,
    "low": 100.0,
    "close": 101.0,
    "volume": 11,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    return parser.parse_args()


def observation(ticker: str, source_time: str, price: float, volume: int) -> dict:
    return {
        "id": ticker,
        "time": source_time,
        "price": price,
        "day_volume": volume,
        "exchange": "TEST",
        "market_hours": 1,
        "test_data_label": "CONSTRUCTED TEST DATA",
    }


def record(
    recorder: ObservationRecorder,
    message: dict,
    receipt_time: str,
    *,
    supersedes_id: int | None = None,
) -> int:
    result = recorder.record(
        message,
        backend_receipt_time=receipt_time,
        source_time_utc=message["time"],
        source_time_unit="ISO-8601 UTC test timestamp",
        is_test_data=True,
        supersedes_id=supersedes_id,
    )
    return result.observation_id


def candle_for(database: Path, ticker: str, as_of: str):
    candles = form_candles_from_database(
        database,
        ticker=ticker,
        as_of=parse_utc(as_of),
    )
    return next(item for item in candles if item.candle["timestamp"] == MINUTE_START)


def main() -> int:
    database = Path(parse_args().database).resolve()

    ordered_ticker = "TEST-ORDERED"
    late_ticker = "TEST-LATE"
    correction_ticker = "TEST-CORRECTION"
    missing_baseline_ticker = "TEST-NO-BASELINE"
    reset_ticker = "TEST-RESET"

    with ObservationRecorder(database) as recorder:
        if recorder.list_observations():
            raise RuntimeError("disposable verification database must start empty")

        ordered_rows = [
            (BASELINE_TIME, 99, 1000, "2026-11-09T14:59:59.100000Z"),
            ("2026-11-09T15:00:05Z", 100, 1004, "2026-11-09T15:00:05.100000Z"),
            ("2026-11-09T15:00:20Z", 103, 1009, "2026-11-09T15:00:20.100000Z"),
            ("2026-11-09T15:00:50Z", 101, 1011, "2026-11-09T15:00:50.100000Z"),
        ]
        for source_time, price, volume, receipt_time in ordered_rows:
            record(
                recorder,
                observation(ordered_ticker, source_time, price, volume),
                receipt_time,
            )

        late_rows = (ordered_rows[0], ordered_rows[1], ordered_rows[3])
        for source_time, price, volume, receipt_time in late_rows:
            record(
                recorder,
                observation(late_ticker, source_time, price, volume),
                receipt_time,
            )

        for source_time, price, volume, receipt_time in ordered_rows:
            correction_message = observation(
                correction_ticker, source_time, price, volume
            )
            original_id = record(recorder, correction_message, receipt_time)
            if source_time == "2026-11-09T15:00:20Z":
                corrected = {**correction_message, "price": 104.0}
                record(
                    recorder,
                    corrected,
                    "2026-11-09T15:01:10Z",
                    supersedes_id=original_id,
                )

        for source_time, price, volume, receipt_time in ordered_rows[1:]:
            record(
                recorder,
                observation(missing_baseline_ticker, source_time, price, volume),
                receipt_time,
            )

        reset_rows = [
            ordered_rows[0],
            ordered_rows[1],
            ("2026-11-09T15:00:20Z", 103, 3, "2026-11-09T15:00:20.100000Z"),
            ("2026-11-09T15:00:50Z", 101, 5, "2026-11-09T15:00:50.100000Z"),
        ]
        for source_time, price, volume, receipt_time in reset_rows:
            record(
                recorder,
                observation(reset_ticker, source_time, price, volume),
                receipt_time,
            )

    before_end = candle_for(database, ordered_ticker, "2026-11-09T15:00:55Z")
    after_end = candle_for(database, ordered_ticker, "2026-11-09T15:01:00Z")
    late_before = candle_for(database, late_ticker, "2026-11-09T15:01:05Z")

    with ObservationRecorder(database) as recorder:
        record(
            recorder,
            observation(late_ticker, "2026-11-09T15:00:20Z", 103, 1009),
            "2026-11-09T15:01:10Z",
        )

    late_after = candle_for(database, late_ticker, "2026-11-09T15:01:11Z")
    corrected = candle_for(database, correction_ticker, "2026-11-09T15:01:11Z")
    missing_baseline = candle_for(
        database, missing_baseline_ticker, "2026-11-09T15:01:00Z"
    )
    reset = candle_for(database, reset_ticker, "2026-11-09T15:01:00Z")

    assert tuple(before_end.candle) == CANDLE_FIELDS
    assert before_end.candle == EXPECTED_CANDLE and not before_end.complete
    assert after_end.candle == EXPECTED_CANDLE and after_end.complete
    assert late_before.candle == {
        **EXPECTED_CANDLE,
        "high": 101.0,
    }
    assert late_after.candle == EXPECTED_CANDLE and late_after.complete
    assert corrected.candle["high"] == 104.0
    assert corrected.candle["volume"] == 11
    assert missing_baseline.candle["volume"] is None
    assert reset.candle["volume"] is None

    print(
        json.dumps(
            {
                "event": "market_candle_verification",
                "data_label": "CONSTRUCTED TEST DATA",
                "database_path": str(database),
                "before_minute_end": before_end.as_dict(),
                "after_minute_end": after_end.as_dict(),
                "before_late_middle_observation": late_before.as_dict(),
                "after_late_middle_observation": late_after.as_dict(),
                "after_identified_correction": corrected.as_dict(),
                "missing_volume_baseline": missing_baseline.as_dict(),
                "session_volume_reset": reset.as_dict(),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

