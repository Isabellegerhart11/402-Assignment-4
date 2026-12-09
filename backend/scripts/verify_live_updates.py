"""Verify stored observations become same-interval and next-interval updates."""

import argparse
import asyncio
import json
from pathlib import Path

from live_market import ClientSubscription, LiveMarketService
from market_db import ObservationRecorder


class CapturingWebSocket:
    def __init__(self):
        self.messages: list[dict] = []

    async def send_json(self, message: dict) -> None:
        self.messages.append(message)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    return parser.parse_args()


async def verify(database: Path) -> dict:
    service = LiveMarketService(database, mode="recorded-test")
    socket = CapturingWebSocket()
    client = ClientSubscription(socket, "AAPL", "1m", 5, 20)
    service.clients.append(client)
    service.feed_status = "recorded replay"

    messages = [
        ("2026-11-09T14:29:59Z", 99, 1000),
        ("2026-11-09T14:30:05Z", 100, 1004),
        ("2026-11-09T14:30:20Z", 103, 1009),
        ("2026-11-09T14:30:50Z", 101, 1011),
    ]
    for source_time, price, day_volume in messages:
        await service.process_source_message(
            {
                "id": "AAPL",
                "time": source_time,
                "price": price,
                "day_volume": day_volume,
                "test_data_label": "RECORDED TEST INPUT",
            },
            is_test_data=True,
        )

    same_interval = socket.messages[-1]
    assert same_interval["symbol"] == "AAPL"
    assert same_interval["interval"] == "1m"
    assert same_interval["source"] == "Recorded test input"
    assert same_interval["feed_status"] == "recorded replay"
    assert same_interval["source_observation_time"] == "2026-11-09T14:30:50Z"
    assert same_interval["complete"] is False
    assert same_interval["candle"] == {
        "timestamp": "2026-11-09T14:30:00Z",
        "open": 100.0,
        "high": 103.0,
        "low": 100.0,
        "close": 101.0,
        "volume": 11,
    }

    await service.process_source_message(
        {
            "id": "AAPL",
            "time": "2026-11-09T14:31:05Z",
            "price": 102,
            "day_volume": 1015,
            "test_data_label": "RECORDED TEST INPUT",
        },
        is_test_data=True,
    )
    next_interval = socket.messages[-1]
    assert next_interval["candle"] == {
        "timestamp": "2026-11-09T14:31:00Z",
        "open": 102.0,
        "high": 102.0,
        "low": 102.0,
        "close": 102.0,
        "volume": 4,
    }
    assert next_interval["complete"] is False

    five_minute = service.snapshot(ClientSubscription(socket, "AAPL", "5m", 5, 20))
    assert five_minute["candle"] == {
        "timestamp": "2026-11-09T14:30:00Z",
        "open": 100.0,
        "high": 103.0,
        "low": 100.0,
        "close": 102.0,
        "volume": 15,
    }
    assert five_minute["interval"] == "5m"

    await service.set_feed_status("disconnected")
    disconnected = socket.messages[-1]
    assert disconnected["feed_status"] == "disconnected"
    assert disconnected["candle"] == next_interval["candle"]

    service.clients.clear()
    await service.stop()

    with ObservationRecorder(database) as recorder:
        stored = recorder.list_observations()
    assert len(stored) == 5
    assert all(row["is_test_data"] == 1 for row in stored)
    assert stored[-1]["source_time_utc"] == next_interval["source_observation_time"]

    yahoo_service = LiveMarketService(database, mode="yahoo")
    yahoo_snapshot = yahoo_service.snapshot(
        ClientSubscription(socket, "AAPL", "1m", 5, 20)
    )
    assert yahoo_snapshot["source"] == "Yahoo Finance live"
    assert yahoo_snapshot["candle"] is None
    assert yahoo_service.last_source_time is None
    await yahoo_service.stop()

    return {
        "event": "live_update_verification",
        "data_label": "RECORDED TEST INPUT",
        "database_path": str(database),
        "same_interval": same_interval,
        "next_interval": next_interval,
        "five_minute": five_minute,
        "upstream_disconnected_while_client_remained": disconnected,
        "stored_observations": len(stored),
        "yahoo_mode_excluded_test_observations": True,
    }


def main() -> int:
    database = Path(parse_args().database).resolve()
    if database.exists():
        raise RuntimeError("disposable verification database must not already exist")
    result = asyncio.run(verify(database))
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
