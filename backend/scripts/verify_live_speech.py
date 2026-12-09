"""Verify Prompt 13 read-only summaries and a mocked GPT-Live SDP exchange."""

import hashlib
import io
import json
import os
import sqlite3
import tempfile
import urllib.error
from pathlib import Path
from unittest.mock import patch

from decision_api import create_snapshot
from market_db import ObservationRecorder
from paper_automation import apply_reviewed_decision, start_automation
from paper_trading import process_market_observation
from scripts.verify_decision_api import seed_fixed_market
from scripts.verify_reviewed_paper_decision import reviewed_chart_decision
from voice_session import (
    OpenAILiveProvider,
    VoiceConfigurationError,
    VoiceDecisionNotFound,
    VoiceProviderError,
    create_live_voice_session,
    get_voice_decision_summary,
    voice_configuration,
)


class FakeResponse:
    def __init__(self, payload: dict):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


def database_hash(database_path: Path) -> str:
    return hashlib.sha256(database_path.read_bytes()).hexdigest()


def row_counts(database_path: Path) -> dict[str, int]:
    with sqlite3.connect(database_path) as connection:
        return {
            table: int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for table in (
                "model_decisions",
                "decision_reviews",
                "paper_automation_executions",
                "paper_orders",
                "paper_fills",
                "paper_pnl_history",
            )
        }


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="assignment4-live-speech-") as temporary:
        database_path = Path(temporary) / "live-speech.db"
        seed_fixed_market(database_path)
        os.environ["PAPER_AUTOMATION_TEST_MODE"] = "1"
        os.environ["PAPER_STARTING_CASH"] = "1000.00"

        snapshot = create_snapshot(
            database_path,
            symbol="AAPL",
            timeframe="1m",
            candle_timestamp="2026-11-09T14:51:00Z",
            short_window=5,
            long_window=20,
            order_size=1,
        )
        filled_decision = reviewed_chart_decision(database_path, snapshot)
        session = start_automation(
            database_path,
            symbol="AAPL",
            timeframe="1m",
            strategy="sma-crossover-v1",
        )
        pending = apply_reviewed_decision(
            database_path,
            session_id=session["id"],
            decision_id=filled_decision["id"],
        )
        assert pending["outcome"] == "pending"
        with ObservationRecorder(database_path) as recorder:
            observation = recorder.record(
                {
                    "id": "AAPL",
                    "time": "2026-11-09T14:52:10Z",
                    "price": 140,
                    "day_volume": 1400,
                    "test_data_label": "RECORDED TEST INPUT",
                },
                backend_receipt_time="2026-11-09T14:52:10Z",
                source_time_utc="2026-11-09T14:52:10Z",
                source_time_unit="ISO-8601 UTC timestamp",
                is_test_data=True,
            )
        assert len(
            process_market_observation(
                database_path,
                observation_id=observation.observation_id,
            )
        ) == 1

        analysis_only_decision = reviewed_chart_decision(database_path, snapshot)

        os.environ["MARKET_DATABASE_PATH"] = str(database_path)
        os.environ["MARKET_FEED_MODE"] = "off"
        os.environ["OPENAI_API_KEY"] = ""
        from fastapi.testclient import TestClient

        import main as main_module

        client = TestClient(main_module.app)
        summary_response = client.get(
            f"/api/voice/decisions/{filled_decision['id']}"
        )
        assert summary_response.status_code == 200
        assert summary_response.json()["paper_outcome"]["outcome"] == "filled"
        configuration_response = client.get("/api/voice/configuration")
        assert configuration_response.status_code == 200
        assert configuration_response.json()["configured"] is False
        no_origin = client.post(
            "/api/voice/sessions",
            json={"decision_id": filled_decision["id"], "sdp": "v=0\r\na=offer"},
        )
        assert no_origin.status_code == 403
        missing_key = client.post(
            "/api/voice/sessions",
            headers={"Origin": "http://127.0.0.1:5175"},
            json={"decision_id": filled_decision["id"], "sdp": "v=0\r\na=offer"},
        )
        assert missing_key.status_code == 503
        client.close()
        main_module.live_market.recorder.close()

        counts_before = row_counts(database_path)
        hash_before = database_hash(database_path)

        filled = get_voice_decision_summary(database_path, filled_decision["id"])
        assert filled["read_only"] is True
        assert filled["symbol"] == "AAPL"
        assert filled["agents"]["analyst_proposal"] == "buy"
        assert filled["agents"]["reviewer_verdict"] == "accept"
        assert filled["paper_outcome"]["outcome"] == "filled"
        assert filled["paper_outcome"]["fill"]["price"] == 140
        assert filled["paper_outcome"]["resulting_account"] == {
            "cash_balance": 860,
            "position_quantity": 1,
        }

        analysis_only = get_voice_decision_summary(
            database_path,
            analysis_only_decision["id"],
        )
        assert analysis_only["paper_outcome"]["recorded"] is False
        assert analysis_only["paper_outcome"]["outcome"] == "analysis_only"

        try:
            get_voice_decision_summary(database_path, "missing-decision")
        except VoiceDecisionNotFound:
            pass
        else:
            raise AssertionError("An unknown decision ID should fail.")

        captured: dict = {}

        def fake_urlopen(request, timeout):
            captured["url"] = request.full_url
            captured["authorization"] = request.get_header("Authorization")
            captured["timeout"] = timeout
            captured["body"] = json.loads(request.data.decode("utf-8"))
            return FakeResponse(
                {
                    "session": {"id": "live_test_session"},
                    "transport": {"type": "webrtc", "sdp": "v=0\r\na=answer"},
                }
            )

        provider = OpenAILiveProvider(
            api_key="test-secret-key",
            model="gpt-live-test",
            timeout_seconds=3,
        )
        with patch("voice_session.urllib.request.urlopen", fake_urlopen):
            live = create_live_voice_session(
                database_path,
                decision_id=filled_decision["id"],
                sdp="v=0\r\na=offer\r\n",
                provider=provider,
            )
        assert live["session"]["id"] == "live_test_session"
        assert live["selected_decision_id"] == filled_decision["id"]
        assert captured["url"] == "https://api.openai.com/v1/live/sessions"
        assert captured["authorization"] == "Bearer test-secret-key"
        assert captured["timeout"] == 3
        assert captured["body"]["session"]["model"] == "gpt-live-test"
        assert captured["body"]["transport"] == {
            "type": "webrtc",
            "sdp": "v=0\r\na=offer\r\n",
        }
        instructions = captured["body"]["session"]["instructions"]
        assert filled_decision["id"] in instructions
        assert "missing" in instructions.lower()
        assert "read-only" in instructions.lower()
        assert "test-secret-key" not in instructions

        assert voice_configuration(OpenAILiveProvider(api_key=""))["configured"] is False
        try:
            OpenAILiveProvider(api_key="").create(sdp="v=0", instructions="test")
        except VoiceConfigurationError:
            pass
        else:
            raise AssertionError("A missing backend API key should fail safely.")

        provider_error = urllib.error.HTTPError(
            "https://api.openai.com/v1/live/sessions",
            400,
            "Bad Request",
            hdrs=None,
            fp=io.BytesIO(
                json.dumps(
                    {"error": {"message": "The supplied live session is invalid."}}
                ).encode("utf-8")
            ),
        )
        with patch(
            "voice_session.urllib.request.urlopen",
            side_effect=provider_error,
        ):
            try:
                provider.create(sdp="v=0\r\n", instructions="test")
            except VoiceProviderError as error:
                assert str(error) == (
                    "OpenAI GPT-Live returned HTTP 400: "
                    "The supplied live session is invalid."
                )
            else:
                raise AssertionError("A provider HTTP error should retain safe detail.")

        assert row_counts(database_path) == counts_before
        assert database_hash(database_path) == hash_before
        with sqlite3.connect(database_path) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]

        print(
            json.dumps(
                {
                    "status": "passed",
                    "fixture": "RECORDED TEST INPUT",
                    "provider_exchange": "mocked",
                    "fastapi_routes": True,
                    "filled_decision": filled_decision["id"],
                    "filled_price": filled["paper_outcome"]["fill"]["price"],
                    "resulting_cash": filled["paper_outcome"]["resulting_account"]["cash_balance"],
                    "resulting_position": filled["paper_outcome"]["resulting_account"]["position_quantity"],
                    "analysis_only_decision": analysis_only_decision["id"],
                    "read_only_hash_unchanged": True,
                    "missing_key_rejected": True,
                    "sqlite_integrity": integrity,
                },
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    run()
