"""Derive exchange-session timeframes from one-minute stock candles."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from market_candles import CANDLE_FIELDS, parse_utc, utc_text


UTC = timezone.utc
NEW_YORK = ZoneInfo("America/New_York")
TIMEFRAME_MINUTES = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "1d": None}

# Published NYSE calendar dates used by this 2026 assignment. Explicit dates
# avoid guessing about observed holidays and early closes.
NYSE_HOLIDAYS = {
    2026: {
        date(2026, 1, 1),
        date(2026, 1, 19),
        date(2026, 2, 16),
        date(2026, 4, 3),
        date(2026, 5, 25),
        date(2026, 6, 19),
        date(2026, 7, 3),
        date(2026, 9, 7),
        date(2026, 11, 26),
        date(2026, 12, 25),
    },
    2027: {
        date(2027, 1, 1),
        date(2027, 1, 18),
        date(2027, 2, 15),
        date(2027, 3, 26),
        date(2027, 5, 31),
        date(2027, 6, 18),
        date(2027, 7, 5),
        date(2027, 9, 6),
        date(2027, 11, 25),
        date(2027, 12, 24),
    },
    2028: {
        date(2028, 1, 17),
        date(2028, 2, 21),
        date(2028, 4, 14),
        date(2028, 5, 29),
        date(2028, 6, 19),
        date(2028, 7, 4),
        date(2028, 9, 4),
        date(2028, 11, 23),
        date(2028, 12, 25),
    },
}
NYSE_EARLY_CLOSES = {
    2026: {date(2026, 11, 27), date(2026, 12, 24)},
    2027: {date(2027, 11, 26)},
    2028: {date(2028, 7, 3), date(2028, 11, 24)},
}


@dataclass(frozen=True)
class TradingSession:
    session_date: date
    opens_at: datetime
    closes_at: datetime

    @property
    def scheduled_minutes(self) -> int:
        return int((self.closes_at - self.opens_at).total_seconds() // 60)


@dataclass(frozen=True)
class AggregatedCandle:
    """Keep the six candle fields separate from interval metadata."""

    candle: dict[str, str | float | int | None]
    complete: bool
    coverage: dict[str, str | int]
    volume_status: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "candle": self.candle,
            "complete": self.complete,
            "coverage": self.coverage,
            "volume_status": self.volume_status,
        }


class NYSECalendar:
    """NYSE core sessions for the exchange's published 2026–2028 calendar."""

    def session_for_date(self, session_date: date) -> TradingSession | None:
        if session_date.year not in NYSE_HOLIDAYS:
            raise ValueError(
                "NYSE calendar is available only for the published years 2026–2028"
            )
        if session_date.weekday() >= 5:
            return None
        if session_date in NYSE_HOLIDAYS[session_date.year]:
            return None

        close_time = (
            time(13, 0)
            if session_date in NYSE_EARLY_CLOSES[session_date.year]
            else time(16, 0)
        )
        local_open = datetime.combine(session_date, time(9, 30), tzinfo=NEW_YORK)
        local_close = datetime.combine(session_date, close_time, tzinfo=NEW_YORK)
        return TradingSession(
            session_date=session_date,
            opens_at=local_open.astimezone(UTC),
            closes_at=local_close.astimezone(UTC),
        )

    def session_for_minute(self, minute: datetime) -> TradingSession | None:
        minute = minute.astimezone(UTC)
        session = self.session_for_date(minute.astimezone(NEW_YORK).date())
        if session is None or not (session.opens_at <= minute < session.closes_at):
            return None
        return session


def displayed_time_for_minutes(
    minutes: list[dict[str, Any]], as_of: datetime | None
) -> datetime | None:
    """Resolve the replay/live display time without using future minutes."""
    if as_of is not None:
        return as_of.astimezone(UTC)
    if not minutes:
        return None

    available_times = []
    for candle in minutes:
        start = parse_utc(str(candle["timestamp"]))
        available_times.append(
            parse_utc(str(candle["available_at"]))
            if candle.get("available_at")
            else start + timedelta(minutes=1)
        )
    return max(available_times)


def derive_timeframe_candles(
    minutes: list[dict[str, Any]],
    *,
    timeframe: str,
    as_of: datetime | None = None,
    exchange_calendar: NYSECalendar | None = None,
) -> list[AggregatedCandle]:
    """Aggregate available one-minute candles within NYSE core sessions."""
    if timeframe not in TIMEFRAME_MINUTES:
        raise ValueError(f"unsupported timeframe: {timeframe}")

    displayed_at = displayed_time_for_minutes(minutes, as_of)
    if displayed_at is None:
        return []

    # Later available entries at the same timestamp are revisions and replace
    # the earlier minute. Future revisions are excluded during replay.
    current_minutes: dict[datetime, dict[str, Any]] = {}
    for source in minutes:
        start = parse_utc(str(source["timestamp"]))
        available_at = (
            parse_utc(str(source["available_at"]))
            if source.get("available_at")
            else start + timedelta(minutes=1)
        )
        if available_at > displayed_at:
            continue
        current_minutes[start] = source

    calendar = exchange_calendar or NYSECalendar()
    grouped: dict[
        tuple[date, datetime],
        tuple[TradingSession, datetime, datetime, list[dict[str, Any]]],
    ] = {}

    for start in sorted(current_minutes):
        session = calendar.session_for_minute(start)
        if session is None:
            continue

        interval_minutes = TIMEFRAME_MINUTES[timeframe]
        if interval_minutes is None:
            group_start = session.opens_at
            group_end = session.closes_at
        else:
            offset = int((start - session.opens_at).total_seconds() // 60)
            group_start = session.opens_at + timedelta(
                minutes=(offset // interval_minutes) * interval_minutes
            )
            group_end = min(
                group_start + timedelta(minutes=interval_minutes),
                session.closes_at,
            )

        key = (session.session_date, group_start)
        if key not in grouped:
            grouped[key] = (session, group_start, group_end, [])
        grouped[key][3].append(current_minutes[start])

    results: list[AggregatedCandle] = []
    for _, (session, group_start, group_end, rows) in sorted(grouped.items()):
        expected_minutes = int((group_end - group_start).total_seconds() // 60)
        observed_minutes = len(rows)
        missing_minutes = expected_minutes - observed_minutes
        volumes = [row.get("volume") for row in rows]

        if any(volume is None for volume in volumes):
            volume = None
            volume_status = "unknown: at least one available minute has unknown volume"
        else:
            volume = sum(int(value) for value in volumes)
            volume_status = "known: sum of available minute volumes"

        candle = {
            "timestamp": utc_text(group_start),
            "open": float(rows[0]["open"]),
            "high": max(float(row["high"]) for row in rows),
            "low": min(float(row["low"]) for row in rows),
            "close": float(rows[-1]["close"]),
            "volume": volume,
        }
        if tuple(candle) != CANDLE_FIELDS:
            raise AssertionError("aggregated candle field order changed")

        results.append(
            AggregatedCandle(
                candle=candle,
                complete=displayed_at >= group_end,
                coverage={
                    "status": "complete" if missing_minutes == 0 else "incomplete",
                    "observed_minutes": observed_minutes,
                    "expected_minutes": expected_minutes,
                    "missing_minutes": missing_minutes,
                    "session_date": session.session_date.isoformat(),
                },
                volume_status=volume_status,
            )
        )

    return results
