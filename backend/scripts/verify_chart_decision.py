"""Verify Prompt 10A image grounding, named answers, persistence, and no orders."""

import base64
import hashlib
import json
import os
import sqlite3
import struct
import tempfile
import zlib
from pathlib import Path
from unittest.mock import patch

from decision_api import (
    ControlledDecisionProvider,
    OpenAIDecisionsProvider,
    create_snapshot,
    get_chart_image_path,
    list_decisions,
    request_decision,
)
from market_db import SCHEMA
from scripts.verify_decision_api import paper_counts, seed_fixed_market


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    checksum = zlib.crc32(chunk_type)
    checksum = zlib.crc32(data, checksum) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", checksum)


def chart_png(width: int = 640, height: int = 360) -> bytes:
    row = b"\x00" + b"\x0d\x16\x27" * width
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + _png_chunk(b"IDAT", zlib.compress(row * height, level=9))
        + _png_chunk(b"IEND", b"")
    )


def data_url(image: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(image).decode("ascii")


def context(snapshot: dict) -> dict:
    return {
        "snapshot_id": snapshot["id"],
        "symbol": "AAPL",
        "timeframe": "1m",
        "cutoff": "2026-11-09T14:51:00Z",
        "range_from": "2026-11-09T14:30:00Z",
        "range_to": "2026-11-09T14:51:00Z",
        "candle_count": 22,
        "selected_complete": True,
        "short_window": 5,
        "long_window": 20,
        "indicator_names": [],
    }


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="assignment4-chart-decision-") as temporary:
        database_path = Path(temporary) / "chart-decision.db"
        seed_fixed_market(database_path)
        before = paper_counts(database_path)
        snapshot = create_snapshot(
            database_path,
            symbol="AAPL",
            timeframe="1m",
            candle_timestamp="2026-11-09T14:51:00Z",
            short_window=5,
            long_window=20,
        )
        assert snapshot["decision_time"] == "2026-11-09T14:52:00Z"
        assert snapshot["indicators"]["crossover"] == "upward"
        assert snapshot["eligibility"]["status"] == "eligible"

        image = chart_png()
        encoded = data_url(image)
        image_hash = hashlib.sha256(image).hexdigest()

        captured_request: dict = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def read(self):
                return json.dumps(
                    {
                        "id": "decision_live-shape-test",
                        "model": "gpt-6-luna",
                        "answers": [
                            {"type": "choice", "name": "action", "choice": "buy"},
                            {"type": "choice", "name": "crossover", "choice": "upward"},
                            {"type": "choice", "name": "evidence", "choice": "sufficient"},
                        ],
                    }
                ).encode("utf-8")

        def fake_urlopen(request, timeout):
            captured_request.update(json.loads(request.data.decode("utf-8")))
            assert timeout == 2
            return FakeResponse()

        with patch("decision_api.urllib.request.urlopen", fake_urlopen):
            shaped_answer = OpenAIDecisionsProvider(
                api_key="test-only-key",
                timeout_seconds=2,
            ).decide_chart(snapshot, encoded)
        content = captured_request["input"][0]["content"]
        assert [part["type"] for part in content] == [
            "input_text",
            "input_image",
            "input_json",
        ]
        assert content[1]["image_url"] == encoded
        assert content[2]["data"] == snapshot
        assert [question["name"] for question in captured_request["questions"]] == [
            "action",
            "crossover",
            "evidence",
        ]
        assert shaped_answer.crossover == "upward"

        provider = ControlledDecisionProvider(
            "buy",
            chart_crossover="upward",
            chart_evidence="sufficient",
        )
        success = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=provider,
            chart_image=encoded,
            chart_context=context(snapshot),
        )
        assert success["validation_status"] == "validated"
        assert success["chart_analysis"]["visual_crossover"] == "upward"
        assert success["chart_analysis"]["python_crossover"] == "upward"
        assert success["chart_analysis"]["crossover_validation"] == "match"
        assert success["chart_analysis"]["automation_eligible"] is True
        assert success["chart_analysis"]["image_sha256"] == image_hash
        assert provider.received_image_sha256 == image_hash
        assert provider.received_image_bytes == len(image)
        saved_path = get_chart_image_path(database_path, success["id"])
        assert saved_path is not None and saved_path.read_bytes() == image

        conflict = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=ControlledDecisionProvider("buy", chart_crossover="downward"),
            chart_image=encoded,
            chart_context=context(snapshot),
        )
        assert conflict["validation_status"] == "conflicting_signal"
        assert conflict["chart_analysis"]["automation_eligible"] is False

        unreadable = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=ControlledDecisionProvider("buy", chart_crossover="unreadable"),
            chart_image=encoded,
            chart_context=context(snapshot),
        )
        assert unreadable["validation_status"] == "chart_ineligible"

        insufficient = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=ControlledDecisionProvider(
                "buy", chart_crossover="upward", chart_evidence="insufficient"
            ),
            chart_image=encoded,
            chart_context=context(snapshot),
        )
        assert insufficient["validation_status"] == "chart_ineligible"

        malformed = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=ControlledDecisionProvider(failure="chart_missing_answer"),
            chart_image=encoded,
            chart_context=context(snapshot),
        )
        assert malformed["validation_status"] == "malformed_answer"

        bad_image = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=provider,
            chart_image="data:image/png;base64,bm90IGEgcG5n",
            chart_context=context(snapshot),
        )
        assert bad_image["validation_status"] == "chart_input_invalid"

        mismatched_context = context(snapshot)
        mismatched_context["symbol"] = "MSFT"
        mismatch = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=provider,
            chart_image=encoded,
            chart_context=mismatched_context,
        )
        assert mismatch["validation_status"] == "chart_input_invalid"

        saved = list_decisions(database_path, symbol="AAPL", timeframe="1m", limit=20)
        stored_success = next(item for item in saved if item["id"] == success["id"])
        assert stored_success["chart_analysis"]["image_sha256"] == image_hash
        assert stored_success["chart_analysis"]["answers"]["action"]["choice"] == "buy"

        os.environ["MARKET_DATABASE_PATH"] = str(database_path)
        os.environ["MARKET_FEED_MODE"] = "off"
        os.environ["DECISION_PROVIDER_MODE"] = "controlled-test"
        os.environ["DECISION_TEST_CHOICE"] = "buy"
        os.environ["DECISION_TEST_CHART_CROSSOVER"] = "upward"
        from fastapi.testclient import TestClient
        from main import app

        client = TestClient(app)
        api_snapshot_response = client.post(
            "/api/decision-snapshots",
            json={
                "symbol": "AAPL",
                "timeframe": "1m",
                "candle_timestamp": "2026-11-09T14:51:00Z",
                "short_window": 5,
                "long_window": 20,
            },
        )
        assert api_snapshot_response.status_code == 201
        api_snapshot = api_snapshot_response.json()
        api_context = context(api_snapshot)
        api_response = client.post(
            "/api/decisions",
            json={
                "snapshot_id": api_snapshot["id"],
                "chart_image": encoded,
                "chart_context": api_context,
            },
        )
        assert api_response.status_code == 200
        api_decision = api_response.json()
        assert api_decision["validation_status"] == "validated"
        image_response = client.get(api_decision["chart_analysis"]["image_url"])
        assert image_response.status_code == 200
        assert image_response.headers["content-type"] == "image/png"
        assert image_response.content == image

        after = paper_counts(database_path)
        assert before == after == (0, 0, 0, 0)
        with sqlite3.connect(database_path) as connection:
            connection.executescript(SCHEMA)
            counts = {
                "chart_analyses": connection.execute(
                    "SELECT COUNT(*) FROM decision_chart_analyses"
                ).fetchone()[0],
                "paper_orders": connection.execute(
                    "SELECT COUNT(*) FROM paper_orders"
                ).fetchone()[0],
            }
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            persisted = connection.execute(
                "SELECT chart_context_json, answers_json FROM decision_chart_analyses WHERE decision_id = ?",
                (success["id"],),
            ).fetchone()
            assert json.loads(persisted[0])["cutoff"] == "2026-11-09T14:51:00Z"
            assert set(json.loads(persisted[1])) == {
                "action",
                "crossover",
                "evidence",
            }

        print(
            {
                "status": "passed",
                "fixture": "RECORDED TEST INPUT",
                "snapshot_crossover": "upward",
                "controlled_visual_answer": "upward",
                "png_sha256_matches_provider_and_saved_file": True,
                "conflict_status": conflict["validation_status"],
                "unreadable_status": unreadable["validation_status"],
                "insufficient_status": insufficient["validation_status"],
                "malformed_status": malformed["validation_status"],
                "bad_image_status": bad_image["validation_status"],
                "mismatch_status": mismatch["validation_status"],
                "api_status": api_decision["validation_status"],
                "counts": counts,
                "paper_account_untouched": before == after,
                "sqlite_integrity": integrity,
            }
        )


if __name__ == "__main__":
    run()
