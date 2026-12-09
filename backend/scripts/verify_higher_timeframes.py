"""Verify exchange-session timeframe derivation from one-minute candles."""

import json
from datetime import date

from main import history, load_history
from market_candles import CANDLE_FIELDS, parse_utc
from market_timeframes import NYSECalendar, derive_timeframe_candles


EXPECTED_FIVE_MINUTE = {
    "timestamp": "2026-11-09T14:30:00Z",
    "open": 100.0,
    "high": 105.0,
    "low": 99.0,
    "close": 104.0,
    "volume": 3550,
}


def minute(
    timestamp: str,
    open_price: float,
    high: float,
    low: float,
    close: float,
    volume: int | None,
    *,
    available_at: str | None = None,
) -> dict:
    result = {
        "timestamp": timestamp,
        "open": open_price,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
    }
    if available_at is not None:
        result["available_at"] = available_at
    return result


def main() -> int:
    supplied = load_history()
    five = derive_timeframe_candles(supplied, timeframe="5m")
    assert len(five) == 1
    assert tuple(five[0].candle) == CANDLE_FIELDS
    assert five[0].candle == EXPECTED_FIVE_MINUTE
    assert not five[0].complete
    assert five[0].coverage["observed_minutes"] == 3
    assert five[0].coverage["expected_minutes"] == 5
    assert five[0].coverage["status"] == "incomplete"

    larger_expected_minutes = {"15m": 15, "1h": 60, "1d": 390}
    for timeframe, expected_minutes in larger_expected_minutes.items():
        derived = derive_timeframe_candles(supplied, timeframe=timeframe)
        assert len(derived) == 1
        assert derived[0].candle == EXPECTED_FIVE_MINUTE
        assert derived[0].coverage["expected_minutes"] == expected_minutes

    at_1435 = minute("2026-11-09T14:35:00Z", 104, 106, 103, 105, 600)
    with_second_group = derive_timeframe_candles(
        [*supplied, at_1435],
        timeframe="5m",
        as_of=parse_utc("2026-11-09T14:36:00Z"),
    )
    assert [item.candle["timestamp"] for item in with_second_group] == [
        "2026-11-09T14:30:00Z",
        "2026-11-09T14:35:00Z",
    ]
    assert with_second_group[0].complete
    assert not with_second_group[1].complete

    next_session = minute("2026-11-10T14:30:00Z", 106, 108, 105, 107, 700)
    daily = derive_timeframe_candles(
        [*supplied, at_1435, next_session],
        timeframe="1d",
        as_of=parse_utc("2026-11-10T14:31:00Z"),
    )
    assert len(daily) == 2
    assert [item.candle["timestamp"] for item in daily] == [
        "2026-11-09T14:30:00Z",
        "2026-11-10T14:30:00Z",
    ]
    assert daily[0].complete and not daily[1].complete
    assert daily[0].coverage["observed_minutes"] == 4
    assert daily[0].coverage["expected_minutes"] == 390

    original = {
        **supplied[1],
        "available_at": "2026-11-09T14:32:00Z",
    }
    revised = {
        **supplied[1],
        "high": 110.0,
        "volume": 900,
        "available_at": "2026-11-09T14:34:00Z",
    }
    before_revision = derive_timeframe_candles(
        [supplied[0], original, supplied[2], revised],
        timeframe="5m",
        as_of=parse_utc("2026-11-09T14:33:00Z"),
    )[0]
    after_revision = derive_timeframe_candles(
        [supplied[0], original, supplied[2], revised],
        timeframe="5m",
        as_of=parse_utc("2026-11-09T14:34:00Z"),
    )[0]
    assert before_revision.candle == EXPECTED_FIVE_MINUTE
    assert after_revision.candle["high"] == 110.0
    assert after_revision.candle["volume"] == 3600
    assert after_revision.coverage["observed_minutes"] == 3

    unknown = derive_timeframe_candles(
        [{**supplied[0], "volume": None}, supplied[1]],
        timeframe="5m",
    )[0]
    known_zero = derive_timeframe_candles(
        [{**supplied[0], "volume": 0}],
        timeframe="5m",
    )[0]
    assert unknown.candle["volume"] is None
    assert unknown.volume_status.startswith("unknown")
    assert known_zero.candle["volume"] == 0
    assert known_zero.volume_status.startswith("known")
    assert known_zero.coverage["status"] == "incomplete"

    # Instructor aggregation example: 9:30 through 9:34 make the completed
    # 9:30–9:35 candle. The 9:35 and 9:36 rows begin the next forming candle.
    instructor_minutes = [
        minute("2026-11-09T14:30:00Z", 100, 103, 99, 102, 120),
        minute("2026-11-09T14:31:00Z", 102, 104, 101, 103, 180),
        minute("2026-11-09T14:32:00Z", 103, 105, 100, 101, 150),
        minute("2026-11-09T14:33:00Z", 101, 104, 100, 104, 200),
        minute("2026-11-09T14:34:00Z", 104, 106, 103, 105, 250),
        minute("2026-11-09T14:35:00Z", 105, 107, 104, 106, 160),
        minute("2026-11-09T14:36:00Z", 106, 107, 103, 104, 190),
    ]
    instructor_five = derive_timeframe_candles(
        instructor_minutes,
        timeframe="5m",
        as_of=parse_utc("2026-11-09T14:37:00Z"),
    )
    assert [item.candle for item in instructor_five] == [
        {
            "timestamp": "2026-11-09T14:30:00Z",
            "open": 100.0,
            "high": 106.0,
            "low": 99.0,
            "close": 105.0,
            "volume": 900,
        },
        {
            "timestamp": "2026-11-09T14:35:00Z",
            "open": 105.0,
            "high": 107.0,
            "low": 103.0,
            "close": 104.0,
            "volume": 350,
        },
    ]
    assert instructor_five[0].complete
    assert not instructor_five[1].complete
    assert instructor_five[0].coverage["observed_minutes"] == 5
    assert instructor_five[1].coverage["observed_minutes"] == 2

    calendar = NYSECalendar()
    before_dst = calendar.session_for_date(date(2026, 10, 30))
    after_dst = calendar.session_for_date(date(2026, 11, 2))
    early_close = calendar.session_for_date(date(2026, 11, 27))
    assert before_dst and before_dst.opens_at == parse_utc("2026-10-30T13:30:00Z")
    assert after_dst and after_dst.opens_at == parse_utc("2026-11-02T14:30:00Z")
    assert early_close and early_close.closes_at == parse_utc("2026-11-27T18:00:00Z")
    assert early_close.scheduled_minutes == 210

    default_response = history()
    assert default_response["timeframe"] == "1m"
    assert len(default_response["items"]) == 3
    for timeframe in ("5m", "15m", "1h", "1d"):
        api_response = history(symbol="SAMPLE", timeframe=timeframe)
        assert api_response["timeframe"] == timeframe
        assert api_response["items"][0]["candle"] == EXPECTED_FIVE_MINUTE

    print(
        json.dumps(
            {
                "event": "higher_timeframe_verification",
                "five_minute": five[0].as_dict(),
                "second_five_minute_start": with_second_group[1].candle[
                    "timestamp"
                ],
                "daily_starts": [item.candle["timestamp"] for item in daily],
                "before_revision": before_revision.as_dict(),
                "after_revision": after_revision.as_dict(),
                "unknown_volume": unknown.as_dict(),
                "known_zero_volume": known_zero.as_dict(),
                "dst_opens_utc": [
                    before_dst.opens_at.isoformat(),
                    after_dst.opens_at.isoformat(),
                ],
                "early_close_utc": early_close.closes_at.isoformat(),
                "api_default_timeframe": default_response["timeframe"],
                "instructor_five_minute": [
                    item.as_dict() for item in instructor_five
                ],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
