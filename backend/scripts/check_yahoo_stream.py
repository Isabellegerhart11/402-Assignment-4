"""Run one bounded, credential-free Yahoo Finance WebSocket observation."""

import argparse
import asyncio
import json
import os
from contextlib import suppress
from datetime import datetime, timezone
from typing import Any

import certifi

from market_db import DEFAULT_DATABASE_PATH, ObservationRecorder

# The python.org macOS framework does not currently expose a default CA file.
# Keep TLS verification enabled by explicitly using certifi's trusted CA bundle.
os.environ.setdefault("SSL_CERT_FILE", certifi.where())

import yfinance as yf


CONNECT_TIMEOUT_SECONDS = 10


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def decode_source_time(raw_time: Any) -> tuple[str | None, str | None]:
    """Return an ISO UTC time and the detected Unix-epoch unit."""
    if raw_time in (None, ""):
        return None, None

    numeric_time = int(raw_time)
    if numeric_time >= 1_000_000_000_000:
        seconds = numeric_time / 1_000
        unit = "milliseconds since Unix epoch"
    else:
        seconds = numeric_time
        unit = "seconds since Unix epoch"

    source_time = datetime.fromtimestamp(seconds, tz=timezone.utc)
    return source_time.isoformat().replace("+00:00", "Z"), unit


async def receive_one_update(
    symbol: str,
    timeout_seconds: float,
    database_path: str,
) -> int:
    client = yf.AsyncWebSocket(verbose=False)
    recorder = ObservationRecorder(database_path)
    received = asyncio.Event()
    result: dict[str, Any] = {}
    listen_task: asyncio.Task[None] | None = None
    connection_opened = False

    async def handle_message(message: dict[str, Any]) -> None:
        if message.get("id") != symbol:
            return

        source_time, source_time_unit = decode_source_time(message.get("time"))
        backend_receipt_time = utc_now()
        recorded = recorder.record(
            message,
            backend_receipt_time=backend_receipt_time,
            source_time_utc=source_time,
            source_time_unit=source_time_unit,
        )
        result.update(
            {
                "ticker": message.get("id"),
                "price": message.get("price"),
                "source_time_raw": message.get("time"),
                "source_time": source_time,
                "source_time_unit": source_time_unit,
                "backend_receipt_time": backend_receipt_time,
                "day_volume": message.get("day_volume"),
                "last_size": message.get("last_size"),
                "exchange": message.get("exchange"),
                "market_hours": message.get("market_hours"),
                "database_path": str(recorder.database_path),
                "observation_id": recorded.observation_id,
                "inserted": recorded.inserted,
                "exact_repeat": recorded.exact_repeat,
            }
        )
        received.set()

    try:
        await asyncio.wait_for(
            client.subscribe(symbol),
            timeout=CONNECT_TIMEOUT_SECONDS,
        )
        connection_opened = True
        print(
            json.dumps(
                {
                    "event": "subscription_opened",
                    "ticker": symbol,
                    "connection_opened": True,
                    "credentials_used": False,
                    "database_path": str(recorder.database_path),
                }
            )
        )

        listen_task = asyncio.create_task(client.listen(handle_message))
        try:
            await asyncio.wait_for(received.wait(), timeout=timeout_seconds)
        except TimeoutError:
            print(
                json.dumps(
                    {
                        "event": "receipt_timeout",
                        "ticker": symbol,
                        "connection_opened": connection_opened,
                        "timeout_seconds": timeout_seconds,
                        "receipt_verified": False,
                    }
                )
            )
            return 1

        print(
            json.dumps(
                {
                    "event": "price_update",
                    "connection_opened": connection_opened,
                    "receipt_verified": True,
                    **result,
                },
                sort_keys=True,
            )
        )
        return 0
    except Exception as error:
        print(
            json.dumps(
                {
                    "event": "connection_error",
                    "ticker": symbol,
                    "connection_opened": connection_opened,
                    "receipt_verified": False,
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            )
        )
        return 2
    finally:
        if listen_task is not None:
            listen_task.cancel()
            with suppress(asyncio.CancelledError):
                await listen_task
        await client.close()
        recorder.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default="AAPL")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--database", default=str(DEFAULT_DATABASE_PATH))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    return asyncio.run(
        receive_one_update(args.symbol.upper(), args.timeout, args.database)
    )


if __name__ == "__main__":
    raise SystemExit(main())
