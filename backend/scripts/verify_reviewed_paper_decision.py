"""Verify Prompt 12 automation, fill atomicity, deduplication, and vetoes."""

import json
import os
import sqlite3
import tempfile
from pathlib import Path

from decision_api import ControlledDecisionProvider, create_snapshot, request_decision
from market_db import ObservationRecorder
from paper_automation import (
    apply_reviewed_decision,
    list_automation_executions,
    start_automation,
    stop_automation,
)
from paper_trading import get_paper_account, process_market_observation
from scripts.verify_chart_decision import chart_png, data_url
from scripts.verify_decision_api import seed_fixed_market


def chart_context(snapshot: dict) -> dict:
    cutoff = snapshot["market_data"]["candle"]["timestamp"]
    return {
        "snapshot_id": snapshot["id"],
        "symbol": snapshot["symbol"],
        "timeframe": snapshot["timeframe"],
        "cutoff": cutoff,
        "range_from": "2026-11-09T14:30:00Z",
        "range_to": cutoff,
        "candle_count": 22,
        "selected_complete": True,
        "short_window": 5,
        "long_window": 20,
        "indicator_names": [],
    }


def reviewed_chart_decision(
    database_path: Path,
    snapshot: dict,
    *,
    reviewer_verdict: str = "accept",
) -> dict:
    crossover = snapshot["indicators"]["crossover"]
    action = "buy" if crossover == "upward" else "wait"
    return request_decision(
        database_path,
        snapshot_id=snapshot["id"],
        provider=ControlledDecisionProvider(
            action,
            chart_crossover=crossover,
            chart_evidence="sufficient",
            review_verdict=reviewer_verdict,
        ),
        chart_image=data_url(chart_png()),
        chart_context=chart_context(snapshot),
    )


def counts(database_path: Path) -> dict[str, int]:
    with sqlite3.connect(database_path) as connection:
        return {
            name: int(connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
            for name in (
                "paper_orders",
                "paper_fills",
                "paper_pnl_history",
                "paper_automation_executions",
            )
        }


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="assignment4-reviewed-paper-") as temporary:
        database_path = Path(temporary) / "reviewed-paper.db"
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
        assert snapshot["market_data"]["label"] == "RECORDED TEST INPUT"
        assert snapshot["indicators"]["crossover"] == "upward"
        approved = reviewed_chart_decision(database_path, snapshot)
        assert approved["validation_status"] == "validated"
        assert approved["agent_review"]["final_check"]["eligible"] is True

        session = start_automation(
            database_path,
            symbol="AAPL",
            timeframe="1m",
            strategy="sma-crossover-v1",
        )
        first = apply_reviewed_decision(
            database_path,
            session_id=session["id"],
            decision_id=approved["id"],
        )
        first_counts = counts(database_path)
        assert first["outcome"] == "pending"
        assert first_counts["paper_orders"] == 1
        assert first_counts["paper_fills"] == 0

        repeated_before_fill = apply_reviewed_decision(
            database_path,
            session_id=session["id"],
            decision_id=approved["id"],
        )
        assert repeated_before_fill["id"] == first["id"]
        assert repeated_before_fill["idempotent_replay"] is True
        assert counts(database_path) == first_counts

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
        filled_orders = process_market_observation(
            database_path,
            observation_id=observation.observation_id,
        )
        assert len(filled_orders) == 1
        assert filled_orders[0]["status"] == "filled"

        after_fill = get_paper_account(database_path, symbol="AAPL")
        filled_counts = counts(database_path)
        assert after_fill["starting_cash"] == 1000
        assert after_fill["cash_balance"] == 860
        assert after_fill["shares_held"] == 1
        assert filled_counts["paper_fills"] == 1
        assert filled_counts["paper_pnl_history"] == 1

        repeated_after_fill = apply_reviewed_decision(
            database_path,
            session_id=session["id"],
            decision_id=approved["id"],
        )
        assert repeated_after_fill["outcome"] == "filled"
        assert repeated_after_fill["resulting_account"] == {
            "cash_balance": 860,
            "position_quantity": 1,
        }
        assert counts(database_path) == filled_counts

        vetoed = reviewed_chart_decision(
            database_path,
            snapshot,
            reviewer_verdict="reject_unsupported_signal",
        )
        assert vetoed["validation_status"] == "reviewer_rejected"
        veto_session = start_automation(
            database_path,
            symbol="AAPL",
            timeframe="1m",
            strategy="sma-crossover-v1-veto-check",
        )
        veto_result = apply_reviewed_decision(
            database_path,
            session_id=veto_session["id"],
            decision_id=vetoed["id"],
        )
        assert veto_result["outcome"] == "skipped"
        assert counts(database_path)["paper_fills"] == 1
        after_veto = get_paper_account(database_path, symbol="AAPL")
        assert after_veto["cash_balance"] == 860
        assert after_veto["shares_held"] == 1

        late_decision = reviewed_chart_decision(database_path, snapshot)
        stopped_session = start_automation(
            database_path,
            symbol="AAPL",
            timeframe="1m",
            strategy="sma-crossover-v1-stop-check",
        )
        stop_automation(database_path, session_id=stopped_session["id"])
        stopped_result = apply_reviewed_decision(
            database_path,
            session_id=stopped_session["id"],
            decision_id=late_decision["id"],
        )
        assert stopped_result["outcome"] == "skipped"
        assert "stopped" in stopped_result["reason"].lower()
        assert counts(database_path)["paper_fills"] == 1

        traces = list_automation_executions(
            database_path,
            symbol="AAPL",
            timeframe="1m",
            limit=20,
        )
        filled_trace = next(item for item in traces if item["decision_id"] == approved["id"])
        assert filled_trace["trace"]["crossover"] == "upward"
        assert filled_trace["trace"]["proposal"] == "buy"
        assert filled_trace["trace"]["reviewer_verdict"] == "accept"
        assert filled_trace["provider_mode"] == "controlled-test"

        with sqlite3.connect(database_path) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            atomic_link = connection.execute(
                """
                SELECT execution.decision_id, execution.fill_id,
                       execution.pnl_history_id, fills.order_id,
                       pnl.cash_balance_cents, pnl.position_quantity
                FROM paper_automation_executions AS execution
                JOIN paper_fills AS fills ON fills.id = execution.fill_id
                JOIN paper_pnl_history AS pnl ON pnl.id = execution.pnl_history_id
                WHERE execution.decision_id = ?
                """,
                (approved["id"],),
            ).fetchone()
            assert atomic_link == (approved["id"], 1, 1, 1, 86000, 1)

        print(
            json.dumps(
                {
                    "status": "passed",
                    "account": "DISPOSABLE TEST ACCOUNT",
                    "starting_cash": 1000,
                    "provider_mode": "controlled-test (mocked)",
                    "approved_decision": approved["id"],
                    "first_apply": first_counts,
                    "repeat_after_fill": counts(database_path),
                    "resulting_cash": after_fill["cash_balance"],
                    "resulting_position": after_fill["shares_held"],
                    "veto_outcome": veto_result["outcome"],
                    "stopped_reply_outcome": stopped_result["outcome"],
                    "atomic_fill_pnl_decision_link": True,
                    "sqlite_integrity": integrity,
                },
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    run()
