"""Verify the extensible indicator interface and persisted range instances."""

import argparse
import json
from pathlib import Path

from indicator_config import (
    IndicatorConfigurationNotFound,
    create_indicator_configuration,
    delete_indicator_configuration,
    list_indicator_configurations,
)
from market_db import ObservationRecorder
from market_indicators import (
    calculate_configured_indicators,
    calculate_indicator,
    indicator_type_catalog,
)
from market_timeframes import AggregatedCandle


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    parser.add_argument("--browser-database", required=True)
    return parser.parse_args()


def candle(timestamp: str, high: float, low: float, close: float) -> AggregatedCandle:
    return AggregatedCandle(
        candle={
            "timestamp": timestamp,
            "open": close,
            "high": high,
            "low": low,
            "close": close,
            "volume": 1,
        },
        complete=True,
        coverage={
            "session_date": "2026-11-09",
            "observed_minutes": 1,
            "expected_minutes": 1,
            "missing_minutes": 0,
            "status": "complete",
        },
        volume_status="known",
    )


def reference_candles() -> list[AggregatedCandle]:
    return [
        candle("2026-11-09T14:30:00Z", 12, 9, 11),
        candle("2026-11-09T14:31:00Z", 15, 10, 14),
        candle("2026-11-09T14:32:00Z", 13, 11, 12),
    ]


def test_message(source_time: str, price: float, volume: int) -> dict:
    return {
        "id": "RANGE-FIXTURE",
        "time": source_time,
        "price": price,
        "day_volume": volume,
        "test_data_label": "CONSTRUCTED RANGE INDICATOR FIXTURE",
    }


def create_browser_fixture(database: Path) -> None:
    if database.exists():
        raise RuntimeError("browser fixture database must not already exist")
    rows = [
        ("2026-11-09T14:29:59Z", 10, 1000),
        ("2026-11-09T14:30:05Z", 9, 1001),
        ("2026-11-09T14:30:50Z", 12, 1002),
        ("2026-11-09T14:31:05Z", 10, 1003),
        ("2026-11-09T14:31:50Z", 15, 1004),
        ("2026-11-09T14:32:05Z", 11, 1005),
        ("2026-11-09T14:32:50Z", 13, 1006),
        ("2026-11-09T14:33:01Z", 13, 1007),
    ]
    with ObservationRecorder(database) as recorder:
        for source_time, price, volume in rows:
            recorder.record(
                test_message(source_time, price, volume),
                backend_receipt_time=source_time,
                source_time_utc=source_time,
                source_time_unit="ISO-8601 UTC test timestamp",
                is_test_data=True,
            )


def verify(database: Path, browser_database: Path) -> dict:
    catalog = {definition["type"]: definition for definition in indicator_type_catalog()}
    assert set(catalog) == {"sma", "rolling_range"}
    for definition in catalog.values():
        assert definition["inputs"]
        assert definition["units"] == "instrument price"
        assert definition["output"] == "one value or a warm-up gap at each candle time"
        assert definition["settings"][0]["kind"] == "positive_integer"

    candles = reference_candles()
    range_two = calculate_indicator(
        candles,
        indicator_type="rolling_range",
        settings={"window": 2},
    )
    range_three = calculate_indicator(
        candles,
        indicator_type="rolling_range",
        settings={"window": 3},
    )
    assert [point.value for point in range_two.points] == [None, 6.0, 5.0]
    assert [point.value for point in range_three.points] == [None, None, 6.0]

    sma = calculate_indicator(candles, indicator_type="sma", settings={"window": 2})
    assert [point.value for point in sma.points] == [None, 12.5, 13.0]

    forming = AggregatedCandle(
        candle=dict(candles[-1].candle),
        complete=False,
        coverage=candles[-1].coverage,
        volume_status=candles[-1].volume_status,
    )
    forming_range = calculate_indicator(
        [*candles[:2], forming],
        indicator_type="rolling_range",
        settings={"window": 2},
    )
    assert forming_range.points[-1].value is None
    assert forming_range.points[-1].status == "forming"

    if database.exists():
        raise RuntimeError("indicator verification database must not already exist")
    with ObservationRecorder(database):
        pass
    range_two_config = create_indicator_configuration(
        database,
        symbol="RANGE-FIXTURE",
        timeframe="1m",
        indicator_type="rolling_range",
        name="Range 2",
        settings={"window": 2},
    )
    range_three_config = create_indicator_configuration(
        database,
        symbol="RANGE-FIXTURE",
        timeframe="1m",
        indicator_type="rolling_range",
        name="Range 3",
        settings={"window": 3},
    )
    try:
        create_indicator_configuration(
            database,
            symbol="RANGE-FIXTURE",
            timeframe="1m",
            indicator_type="rolling_range",
            name="Invalid zero",
            settings={"window": 0},
        )
    except ValueError as error:
        zero_error = str(error)
    else:
        raise AssertionError("zero indicator window was accepted")

    reopened = list_indicator_configurations(
        database,
        symbol="RANGE-FIXTURE",
        timeframe="1m",
    )
    assert [item["name"] for item in reopened] == ["Range 2", "Range 3"]
    assert [item["settings"]["window"] for item in reopened] == [2, 3]
    configured = calculate_configured_indicators(candles, reopened)
    assert configured[0]["points"][-1]["value"] == 5.0
    assert configured[1]["points"][-1]["value"] == 6.0

    try:
        delete_indicator_configuration(
            database,
            indicator_id=range_three_config["id"],
            symbol="OTHER",
            timeframe="1m",
        )
    except IndicatorConfigurationNotFound as error:
        scoped_delete_error = str(error)
    else:
        raise AssertionError("an indicator was deleted through the wrong chart identity")

    deleted = delete_indicator_configuration(
        database,
        indicator_id=range_two_config["id"],
        symbol="RANGE-FIXTURE",
        timeframe="1m",
    )
    assert deleted["name"] == "Range 2"
    remaining = list_indicator_configurations(
        database,
        symbol="RANGE-FIXTURE",
        timeframe="1m",
    )
    assert [item["name"] for item in remaining] == ["Range 3"]
    try:
        delete_indicator_configuration(
            database,
            indicator_id=range_two_config["id"],
            symbol="RANGE-FIXTURE",
            timeframe="1m",
        )
    except IndicatorConfigurationNotFound as error:
        repeated_delete_error = str(error)
    else:
        raise AssertionError("a previously removed indicator was deleted twice")

    create_browser_fixture(browser_database)
    return {
        "event": "chart_indicator_verification",
        "types": list(catalog),
        "catalog_documented": True,
        "range_two_values": [point.value for point in range_two.points],
        "range_three_values": [point.value for point in range_three.points],
        "sma_reused_values": [point.value for point in sma.points],
        "forming_value": forming_range.points[-1].value,
        "stored_names": [range_two_config["name"], range_three_config["name"]],
        "reopened_names": [item["name"] for item in reopened],
        "configured_third_values": [
            indicator["points"][-1]["value"] for indicator in configured
        ],
        "zero_error": zero_error,
        "stored_after_zero": len(reopened),
        "deleted_name": deleted["name"],
        "remaining_names": [item["name"] for item in remaining],
        "scoped_delete_error": scoped_delete_error,
        "repeated_delete_error": repeated_delete_error,
        "database": str(database),
        "browser_database": str(browser_database),
    }


def main() -> int:
    args = parse_args()
    result = verify(
        Path(args.database).resolve(),
        Path(args.browser_database).resolve(),
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
