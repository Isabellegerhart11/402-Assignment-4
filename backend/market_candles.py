"""Form UTC one-minute candles from traceable market observations."""

import argparse
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from market_db import DEFAULT_DATABASE_PATH, ObservationRecorder


UTC = timezone.utc
CANDLE_FIELDS = ("timestamp", "open", "high", "low", "close", "volume")


@dataclass(frozen=True)
class FormedCandle:
    """Keep the six-field candle separate from completion metadata."""

    candle: dict[str, str | float | int | None]
    complete: bool
    volume_status: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "candle": self.candle,
            "complete": self.complete,
            "volume_status": self.volume_status,
        }


def parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        raise ValueError(f"timestamp is not UTC: {value}")
    return parsed.astimezone(UTC)


def minute_start(value: datetime) -> datetime:
    return value.replace(second=0, microsecond=0)


def utc_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _volume_for_minute(
    ordered: list[tuple[datetime, int, dict[str, Any]]],
    start: datetime,
    minute_rows: list[tuple[datetime, int, dict[str, Any]]],
) -> tuple[int | None, str]:
    earlier_volumes = [
        row["day_volume"]
        for source_time, _, row in ordered
        if source_time < start and row.get("day_volume") is not None
    ]
    if not earlier_volumes:
        return None, "unknown: cumulative baseline unavailable"

    if any(row.get("day_volume") is None for _, _, row in minute_rows):
        return None, "unknown: cumulative volume missing"

    totals = [int(earlier_volumes[-1])] + [
        int(row["day_volume"]) for _, _, row in minute_rows
    ]
    if any(current < previous for previous, current in zip(totals, totals[1:])):
        return None, "unknown: cumulative session total reset"

    return totals[-1] - totals[0], "known: final cumulative total minus prior baseline"


def form_one_minute_candles(
    observations: list[dict[str, Any]],
    *,
    ticker: str,
    as_of: datetime,
) -> list[FormedCandle]:
    """Recompute one ticker's candles from current, non-superseded observations."""
    as_of = as_of.astimezone(UTC)
    ordered: list[tuple[datetime, int, dict[str, Any]]] = []

    for row in observations:
        if row.get("ticker") != ticker:
            continue
        source_time_text = row.get("source_time_utc")
        if not source_time_text:
            raise ValueError("observation is missing source_time_utc")
        ordered.append((parse_utc(source_time_text), int(row["id"]), row))

    ordered.sort(key=lambda item: (item[0], item[1]))
    grouped: dict[datetime, list[tuple[datetime, int, dict[str, Any]]]] = {}
    for source_time, receipt_order, row in ordered:
        if row.get("price") is None:
            continue
        grouped.setdefault(minute_start(source_time), []).append(
            (source_time, receipt_order, row)
        )

    formed: list[FormedCandle] = []
    for start in sorted(grouped):
        minute_rows = grouped[start]
        prices = [float(row["price"]) for _, _, row in minute_rows]
        volume, volume_status = _volume_for_minute(ordered, start, minute_rows)
        candle = {
            "timestamp": utc_text(start),
            "open": prices[0],
            "high": max(prices),
            "low": min(prices),
            "close": prices[-1],
            "volume": volume,
        }
        if tuple(candle) != CANDLE_FIELDS:
            raise AssertionError("candle field order changed")
        formed.append(
            FormedCandle(
                candle=candle,
                complete=as_of >= start + timedelta(minutes=1),
                volume_status=volume_status,
            )
        )

    return formed


def form_candles_from_database(
    database_path: str | Path,
    *,
    ticker: str,
    as_of: datetime,
) -> list[FormedCandle]:
    with ObservationRecorder(database_path) as recorder:
        observations = recorder.list_current_observations()
    return form_one_minute_candles(observations, ticker=ticker, as_of=as_of)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", default=str(DEFAULT_DATABASE_PATH))
    parser.add_argument("--ticker", default="AAPL")
    parser.add_argument("--as-of", required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    formed = form_candles_from_database(
        args.database,
        ticker=args.ticker,
        as_of=parse_utc(args.as_of),
    )
    print(json.dumps([item.as_dict() for item in formed], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

