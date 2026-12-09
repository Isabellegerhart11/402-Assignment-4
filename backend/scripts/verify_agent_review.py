"""Verify separate analyst/reviewer calls, Python enforcement, and persistence."""

import json
import sqlite3
import tempfile
from pathlib import Path

from decision_api import ControlledDecisionProvider, create_snapshot, list_decisions, request_decision
from scripts.verify_chart_decision import chart_png, context, data_url
from scripts.verify_decision_api import paper_counts, seed_fixed_market


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="assignment4-agent-review-") as temporary:
        database_path = Path(temporary) / "agent-review.db"
        seed_fixed_market(database_path)
        before = paper_counts(database_path)

        snapshot = create_snapshot(
            database_path,
            symbol="AAPL",
            timeframe="1m",
            candle_timestamp="2026-11-09T14:51:00Z",
            short_window=5,
            long_window=20,
            order_size=1,
        )
        assert snapshot["indicators"]["crossover"] == "upward"

        agreed_provider = ControlledDecisionProvider(
            "buy",
            review_verdict="accept",
        )
        agreed = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=agreed_provider,
        )
        assert agreed["validation_status"] == "validated"
        assert agreed["agent_review"]["analyst"]["action"] == "buy"
        assert agreed["agent_review"]["reviewer"]["verdict"] == "accept"
        assert agreed["agent_review"]["final_check"]["eligible"] is True
        assert agreed_provider.analyst_call_count == 1
        assert agreed_provider.review_call_count == 1
        assert agreed_provider.last_review_payload["snapshot"] == snapshot
        assert agreed_provider.last_review_payload["analyst_action"] == "buy"

        rejecting_provider = ControlledDecisionProvider(
            "buy",
            review_verdict="reject_unsupported_signal",
        )
        rejected = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=rejecting_provider,
        )
        assert rejected["validation_status"] == "reviewer_rejected"
        assert rejected["agent_review"]["reviewer"]["verdict"] == "reject_unsupported_signal"
        assert rejected["agent_review"]["final_check"]["eligible"] is False
        assert rejecting_provider.analyst_call_count == 1
        assert rejecting_provider.review_call_count == 1

        expensive_snapshot = create_snapshot(
            database_path,
            symbol="AAPL",
            timeframe="1m",
            candle_timestamp="2026-11-09T14:51:00Z",
            short_window=5,
            long_window=20,
            order_size=100,
        )
        unaffordable_provider = ControlledDecisionProvider(
            "buy",
            review_verdict="accept",
        )
        unaffordable = request_decision(
            database_path,
            snapshot_id=expensive_snapshot["id"],
            provider=unaffordable_provider,
        )
        assert unaffordable["agent_review"]["reviewer"]["verdict"] == "accept"
        assert unaffordable["agent_review"]["backend_checks"]["account"]["passed"] is False
        assert unaffordable["validation_status"] == "rejected_by_backend"
        assert unaffordable["agent_review"]["final_check"]["eligible"] is False
        assert "13,000.00" in unaffordable["status_detail"]
        assert unaffordable_provider.analyst_call_count == 1
        assert unaffordable_provider.review_call_count == 1

        timeout_provider = ControlledDecisionProvider(
            "buy",
            review_failure="timeout",
        )
        timed_out = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=timeout_provider,
        )
        assert timed_out["validation_status"] == "reviewer_timeout"
        assert timed_out["agent_review"]["final_check"]["eligible"] is False

        image = chart_png()
        image_data_url = data_url(image)
        chart_provider = ControlledDecisionProvider(
            "buy",
            chart_crossover="upward",
            chart_evidence="sufficient",
            review_verdict="accept",
        )
        chart_review = request_decision(
            database_path,
            snapshot_id=snapshot["id"],
            provider=chart_provider,
            chart_image=image_data_url,
            chart_context=context(snapshot),
        )
        assert chart_review["validation_status"] == "validated"
        assert chart_provider.received_image_sha256 == chart_provider.review_received_image_sha256
        assert chart_provider.last_review_payload["image_attached"] is True
        assert set(chart_provider.last_review_payload["analyst_answers"]) == {
            "action",
            "crossover",
            "evidence",
        }
        assert chart_provider.analyst_call_count == 1
        assert chart_provider.review_call_count == 1

        saved = list_decisions(database_path, symbol="AAPL", timeframe="1m", limit=20)
        for result in (agreed, rejected, unaffordable, timed_out, chart_review):
            stored = next(item for item in saved if item["id"] == result["id"])
            assert stored["agent_review"] == result["agent_review"]
            assert stored["validation_status"] == result["validation_status"]

        after = paper_counts(database_path)
        assert before == after == (0, 0, 0, 0)
        with sqlite3.connect(database_path) as connection:
            review_rows = connection.execute(
                "SELECT decision_id, reviewer_verdict, reviewer_status, final_status, final_eligible "
                "FROM decision_reviews ORDER BY rowid"
            ).fetchall()
            assert len(review_rows) == 5
            assert review_rows[0][1:] == ("accept", "answered", "validated", 1)
            assert review_rows[1][1:] == (
                "reject_unsupported_signal",
                "answered",
                "reviewer_rejected",
                0,
            )
            assert review_rows[2][1:] == ("accept", "answered", "rejected_by_backend", 0)
            assert review_rows[3][1:] == (None, "timeout", "reviewer_timeout", 0)
            assert connection.execute("SELECT COUNT(*) FROM paper_orders").fetchone()[0] == 0
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]

        print(
            json.dumps(
                {
                    "status": "passed",
                    "fixture": "RECORDED TEST INPUT",
                    "agreed_status": agreed["validation_status"],
                    "rejection_status": rejected["validation_status"],
                    "unaffordable_status": unaffordable["validation_status"],
                    "reviewer_timeout_status": timed_out["validation_status"],
                    "chart_status": chart_review["validation_status"],
                    "same_chart_png_for_both_roles": True,
                    "one_call_per_role": True,
                    "review_rows": len(review_rows),
                    "paper_account_untouched": before == after,
                    "sqlite_integrity": integrity,
                },
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    run()
