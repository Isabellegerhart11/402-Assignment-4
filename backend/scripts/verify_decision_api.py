"""Verify immutable snapshots, typed proposals, failure states, and no execution."""

import os
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from decision_api import (
    ControlledDecisionProvider,
    OpenAIDecisionsProvider,
    create_snapshot,
    list_decisions,
    request_decision,
)
from market_db import ObservationRecorder, SCHEMA


UTC = timezone.utc


def utc_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def seed_fixed_market(database_path: Path) -> int:
    start = datetime(2026, 11, 9, 14, 30, 10, tzinfo=UTC)
    closes = [120 - index for index in range(18)] + [104, 110, 120, 130]
    target_observation_id = 0
    with ObservationRecorder(database_path) as recorder:
        recorder.record(
            {
                "id": "AAPL",
                "time": "2026-11-09T14:29:50Z",
                "price": 121,
                "day_volume": 1000,
                "test_data_label": "RECORDED TEST INPUT",
            },
            backend_receipt_time="2026-11-09T14:29:50Z",
            source_time_utc="2026-11-09T14:29:50Z",
            source_time_unit="ISO-8601 UTC timestamp",
            is_test_data=True,
        )
        for index, close in enumerate(closes):
            timestamp = utc_text(start + timedelta(minutes=index))
            result = recorder.record(
                {
                    "id": "AAPL",
                    "time": timestamp,
                    "price": close,
                    "day_volume": 1010 + index * 10,
                    "test_data_label": "RECORDED TEST INPUT",
                },
                backend_receipt_time=timestamp,
                source_time_utc=timestamp,
                source_time_unit="ISO-8601 UTC timestamp",
                is_test_data=True,
            )
            if index == len(closes) - 1:
                target_observation_id = result.observation_id
        recorder.record(
            {
                "id": "AAPL",
                "time": utc_text(start + timedelta(minutes=len(closes) - 1)),
                "price": 90,
                "day_volume": 1300,
                "test_data_label": "RECORDED TEST INPUT · FUTURE REVISION",
            },
            backend_receipt_time="2026-11-09T15:00:00Z",
            source_time_utc=utc_text(start + timedelta(minutes=len(closes) - 1)),
            source_time_unit="ISO-8601 UTC timestamp",
            is_test_data=True,
            supersedes_id=target_observation_id,
        )
    return target_observation_id


def paper_counts(database_path: Path) -> tuple[int, int, int, int]:
    with sqlite3.connect(database_path) as connection:
        connection.executescript(SCHEMA)
        return tuple(
            int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for table in (
                "paper_accounts",
                "paper_positions",
                "paper_orders",
                "paper_fills",
            )
        )


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="assignment4-decision-") as temporary:
        database_path = Path(temporary) / "decision.db"
        seed_fixed_market(database_path)
        before = paper_counts(database_path)

        snapshot = create_snapshot(
            database_path,
            symbol="AAPL",
            timeframe="1m",
            decision_time="2026-11-09T14:52:00Z",
            short_window=5,
            long_window=20,
            order_size=2,
        )
        assert snapshot["eligibility"]["status"] == "eligible"
        assert snapshot["market_data"]["label"] == "RECORDED TEST INPUT"
        assert snapshot["market_data"]["candle"]["timestamp"] == "2026-11-09T14:51:00Z"
        assert snapshot["market_data"]["candle"]["close"] == 130
        assert snapshot["paper_account"] == {
            "label": "SIMULATED PAPER ACCOUNT",
            "cash_balance": 1000.0,
            "position_quantity": 0,
            "order_size": 2,
        }

        after_revision = create_snapshot(
            database_path,
            symbol="AAPL",
            timeframe="1m",
            decision_time="2026-11-09T15:01:00Z",
            short_window=5,
            long_window=20,
            order_size=2,
        )
        assert after_revision["market_data"]["candle"]["close"] == 90

        incomplete = create_snapshot(
            database_path,
            symbol="AAPL",
            timeframe="1m",
            decision_time="2026-11-09T14:35:30Z",
            short_window=5,
            long_window=20,
            order_size=2,
        )
        assert incomplete["eligibility"]["status"] == "ineligible"
        ineligible = request_decision(
            database_path,
            snapshot_id=incomplete["id"],
            provider=ControlledDecisionProvider(failure="timeout"),
        )
        assert ineligible["validation_status"] == "snapshot_ineligible"

        success = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=ControlledDecisionProvider("buy"),
        )
        assert success["validation_status"] == "validated"
        assert success["model_proposal"]["action"] == "buy"
        assert success["account_untouched"] is True
        assert success["model_call"]["mode"] == "controlled-test"
        assert "Model proposal: BUY" in success["explanation"]
        assert "Backend facts:" in success["explanation"]

        rejected = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=ControlledDecisionProvider("sell"),
        )
        assert rejected["validation_status"] == "rejected_by_backend"

        timeout = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=ControlledDecisionProvider(failure="timeout"),
        )
        assert timeout["validation_status"] == "provider_timeout"

        malformed = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=ControlledDecisionProvider(failure="malformed"),
        )
        assert malformed["validation_status"] == "malformed_answer"

        unconfigured = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=OpenAIDecisionsProvider(api_key=""),
        )
        assert unconfigured["validation_status"] == "provider_configuration"

        missing = request_decision(
            database_path,
            snapshot_id=None,
            provider=ControlledDecisionProvider("wait"),
        )
        assert missing["validation_status"] == "missing_input"

        saved = list_decisions(database_path, symbol="AAPL", timeframe="1m")
        stored_success = next(item for item in saved if item["id"] == success["id"])
        assert stored_success["model_proposal"] == success["model_proposal"]
        assert stored_success["validation_status"] == success["validation_status"]
        assert stored_success["backend_facts"] == success["backend_facts"]

        after = paper_counts(database_path)
        assert before == after == (0, 0, 0, 0)

        os.environ["MARKET_DATABASE_PATH"] = str(database_path)
        os.environ["MARKET_FEED_MODE"] = "off"
        os.environ["DECISION_PROVIDER_MODE"] = "controlled-test"
        os.environ["DECISION_TEST_CHOICE"] = "buy"
        from fastapi.testclient import TestClient
        from main import app

        client = TestClient(app)
        snapshot_response = client.post(
            "/api/decision-snapshots",
            json={
                "symbol": "AAPL",
                "timeframe": "1m",
                "decision_time": "2026-11-09T14:52:00Z",
                "short_window": 5,
                "long_window": 20,
                "order_size": 2,
            },
        )
        assert snapshot_response.status_code == 201
        api_snapshot = snapshot_response.json()
        decision_response = client.post(
            "/api/decisions",
            json={"snapshot_id": api_snapshot["id"]},
        )
        assert decision_response.status_code == 200
        api_decision = decision_response.json()
        assert api_decision["validation_status"] == "validated"
        assert api_decision["model_call"]["mode"] == "controlled-test"
        assert client.get(
            "/api/decisions?symbol=AAPL&timeframe=1m&limit=1"
        ).json()["items"][0]["id"] == api_decision["id"]
        assert paper_counts(database_path) == before

        with sqlite3.connect(database_path) as connection:
            counts = {
                "snapshots": connection.execute(
                    "SELECT COUNT(*) FROM decision_snapshots"
                ).fetchone()[0],
                "decisions": connection.execute(
                    "SELECT COUNT(*) FROM model_decisions"
                ).fetchone()[0],
                "paper_orders": connection.execute(
                    "SELECT COUNT(*) FROM paper_orders"
                ).fetchone()[0],
            }
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]

        print(
            {
                "status": "passed",
                "market_data": "RECORDED TEST INPUT",
                "model_call": "CONTROLLED TEST PROVIDER",
                "snapshot_close_before_future_revision": 130,
                "snapshot_close_after_revision": 90,
                "success_status": success["validation_status"],
                "failure_status": timeout["validation_status"],
                "malformed_status": malformed["validation_status"],
                "unconfigured_status": unconfigured["validation_status"],
                "missing_status": missing["validation_status"],
                "ineligible_status": ineligible["validation_status"],
                "fastapi_status": api_decision["validation_status"],
                "counts": counts,
                "paper_account_untouched": before == after,
                "sqlite_integrity": integrity,
            }
        )


if __name__ == "__main__":
    run()
