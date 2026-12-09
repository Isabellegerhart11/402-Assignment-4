"""Read-only decision summaries and GPT-Live WebRTC session exchange."""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


OPENAI_LIVE_SESSIONS_URL = "https://api.openai.com/v1/live/sessions"
DEFAULT_LIVE_MODEL = "gpt-live-1.1"
MAX_SDP_BYTES = 64 * 1024


class VoiceConfigurationError(RuntimeError):
    """The backend is missing required GPT-Live configuration."""


class VoiceDecisionNotFound(ValueError):
    """The requested saved decision does not exist."""


class VoiceProviderError(RuntimeError):
    """OpenAI rejected or could not complete the GPT-Live exchange."""


def _safe_http_error_detail(error: urllib.error.HTTPError) -> str | None:
    """Return a bounded provider message without exposing an SDP or credential."""
    try:
        raw = error.read(8 * 1024)
        payload = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    provider_error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(provider_error, dict):
        return None
    message = provider_error.get("message")
    if not isinstance(message, str):
        return None
    normalized = " ".join(message.split())
    if not normalized or any(
        marker in normalized.lower()
        for marker in ("v=0", "candidate:", "authorization:", "bearer ")
    ):
        return None
    return normalized[:300]


def _read_only_connection(database_path: str | Path) -> sqlite3.Connection:
    path = Path(database_path).expanduser().resolve()
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _optional_json(value: Any) -> dict[str, Any] | None:
    if value in (None, ""):
        return None
    parsed = json.loads(str(value))
    return parsed if isinstance(parsed, dict) else None


def get_voice_decision_summary(
    database_path: str | Path,
    decision_id: str,
) -> dict[str, Any]:
    """Return one immutable, read-only record suitable for a voice session."""
    normalized_id = str(decision_id or "").strip()
    if not normalized_id:
        raise VoiceDecisionNotFound("A saved decision ID is required.")
    with _read_only_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT
                decisions.id AS decision_id,
                decisions.snapshot_id,
                decisions.provider,
                decisions.model,
                decisions.provider_mode,
                decisions.proposal,
                decisions.confidence,
                decisions.validation_status,
                decisions.status_detail,
                decisions.created_at AS decision_created_at,
                snapshots.snapshot_json,
                chart.visual_crossover,
                chart.crossover_validation,
                chart.evidence_status,
                chart.automation_eligible,
                review.analyst_output_json,
                review.reviewer_verdict,
                review.reviewer_status,
                review.reviewer_detail,
                review.account_check_json,
                review.strategy_check_json,
                review.final_eligible,
                review.final_status,
                review.final_detail,
                execution.id AS execution_id,
                execution.outcome AS execution_outcome,
                execution.reason AS execution_reason,
                execution.requested_action,
                execution.order_id,
                execution.fill_id,
                execution.pnl_history_id,
                execution.cash_after_cents,
                execution.position_after_quantity,
                orders.status AS order_status,
                orders.side AS order_side,
                orders.quantity AS order_quantity,
                orders.rejection_reason,
                fills.price AS fill_price,
                fills.execution_time AS fill_time,
                pnl.cumulative_realized_cents,
                pnl.unrealized_pnl_cents,
                pnl.total_pnl_cents
            FROM model_decisions AS decisions
            LEFT JOIN decision_snapshots AS snapshots
                ON snapshots.id = decisions.snapshot_id
            LEFT JOIN decision_chart_analyses AS chart
                ON chart.decision_id = decisions.id
            LEFT JOIN decision_reviews AS review
                ON review.decision_id = decisions.id
            LEFT JOIN paper_automation_executions AS execution
                ON execution.decision_id = decisions.id
            LEFT JOIN paper_orders AS orders ON orders.id = execution.order_id
            LEFT JOIN paper_fills AS fills ON fills.id = execution.fill_id
            LEFT JOIN paper_pnl_history AS pnl ON pnl.id = execution.pnl_history_id
            WHERE decisions.id = ?
            """,
            (normalized_id,),
        ).fetchone()
    if row is None:
        raise VoiceDecisionNotFound("The selected saved decision was not found.")

    snapshot = _optional_json(row["snapshot_json"]) or {}
    market = snapshot.get("market_data") or {}
    candle = market.get("candle") or {}
    indicators = snapshot.get("indicators") or {}
    account = snapshot.get("paper_account") or {}
    analyst = _optional_json(row["analyst_output_json"]) or {}
    account_check = _optional_json(row["account_check_json"])
    strategy_check = _optional_json(row["strategy_check_json"])

    execution_recorded = row["execution_id"] is not None
    if execution_recorded:
        paper_outcome = {
            "recorded": True,
            "execution_id": int(row["execution_id"]),
            "outcome": row["execution_outcome"],
            "reason": row["execution_reason"],
            "requested_action": row["requested_action"],
            "order": (
                {
                    "id": int(row["order_id"]),
                    "status": row["order_status"],
                    "side": row["order_side"],
                    "quantity": row["order_quantity"],
                    "rejection_reason": row["rejection_reason"],
                }
                if row["order_id"] is not None
                else None
            ),
            "fill": (
                {
                    "id": int(row["fill_id"]),
                    "price": float(row["fill_price"]),
                    "time": row["fill_time"],
                }
                if row["fill_id"] is not None
                else None
            ),
            "resulting_account": {
                "cash_balance": (
                    int(row["cash_after_cents"]) / 100
                    if row["cash_after_cents"] is not None
                    else None
                ),
                "position_quantity": row["position_after_quantity"],
            },
            "profit_and_loss": (
                {
                    "realized": int(row["cumulative_realized_cents"]) / 100,
                    "unrealized": int(row["unrealized_pnl_cents"]) / 100,
                    "total": int(row["total_pnl_cents"]) / 100,
                }
                if row["pnl_history_id"] is not None
                else None
            ),
        }
    else:
        paper_outcome = {
            "recorded": False,
            "outcome": "analysis_only",
            "reason": (
                "No paper execution is linked to this decision. Creating or asking "
                "about a decision alone does not place a simulated order."
            ),
            "resulting_account": None,
        }

    return {
        "decision_id": row["decision_id"],
        "snapshot_id": row["snapshot_id"],
        "symbol": snapshot.get("symbol"),
        "timeframe": snapshot.get("timeframe"),
        "completed_candle": {
            "timestamp": candle.get("timestamp"),
            "close": candle.get("close"),
            "market_data_label": market.get("label"),
        },
        "signal": {
            "short_sma": indicators.get("short_sma"),
            "long_sma": indicators.get("long_sma"),
            "python_crossover": indicators.get("crossover"),
            "visual_crossover": row["visual_crossover"],
            "crossover_validation": row["crossover_validation"],
            "evidence_status": row["evidence_status"],
        },
        "agents": {
            "analyst_proposal": analyst.get("action") or row["proposal"],
            "analyst_confidence": analyst.get("confidence") or row["confidence"],
            "reviewer_verdict": row["reviewer_verdict"],
            "reviewer_status": row["reviewer_status"],
            "reviewer_detail": row["reviewer_detail"],
            "account_check": account_check,
            "strategy_check": strategy_check,
            "python_final_status": row["final_status"] or row["validation_status"],
            "python_final_detail": row["final_detail"] or row["status_detail"],
            "eligible": bool(row["final_eligible"]),
        },
        "snapshot_account": {
            "cash_balance": account.get("cash_balance"),
            "position_quantity": account.get("position_quantity"),
            "configured_order_size": account.get("order_size"),
        },
        "paper_outcome": paper_outcome,
        "provider_record": {
            "provider": row["provider"],
            "model": row["model"],
            "mode": row["provider_mode"],
            "created_at": row["decision_created_at"],
        },
        "read_only": True,
    }


def _voice_instructions(summary: dict[str, Any]) -> str:
    record = json.dumps(summary, sort_keys=True, separators=(",", ":"))
    return (
        "You are a concise voice guide for one saved simulated paper-trading decision. "
        "Use only the selected read-only record below. Explain the analyst proposal, "
        "reviewer verdict, Python checks, and recorded paper outcome accurately. Continue "
        "follow-up questions in this same session. Never place, recommend, or imply a real "
        "trade, and never claim a simulated fill unless paper_outcome records one. If a "
        "question asks for facts or evidence not present in the record, clearly say which "
        "evidence is missing instead of guessing. Keep spoken answers brief and name the "
        "symbol when helpful. Selected read-only record: "
        + record
    )


class OpenAILiveProvider:
    provider_name = "OpenAI GPT-Live"
    mode = "live"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
    ):
        self.api_key = os.environ.get("OPENAI_API_KEY", "") if api_key is None else api_key
        self.model = model or os.environ.get("OPENAI_LIVE_MODEL", DEFAULT_LIVE_MODEL)
        self.timeout_seconds = float(
            timeout_seconds
            if timeout_seconds is not None
            else os.environ.get("OPENAI_LIVE_TIMEOUT_SECONDS", "30")
        )

    @property
    def configured(self) -> bool:
        return bool(self.api_key.strip())

    def create(self, *, sdp: str, instructions: str) -> dict[str, Any]:
        if not self.configured:
            raise VoiceConfigurationError(
                "OPENAI_API_KEY is missing from the backend environment."
            )
        body = {
            "session": {
                "model": self.model,
                "instructions": instructions,
            },
            "transport": {"type": "webrtc", "sdp": sdp},
        }
        request = urllib.request.Request(
            OPENAI_LIVE_SESSIONS_URL,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = _safe_http_error_detail(error)
            raise VoiceProviderError(
                f"OpenAI GPT-Live returned HTTP {error.code}"
                + (f": {detail}" if detail else ".")
            ) from error
        except (TimeoutError, socket.timeout) as error:
            raise VoiceProviderError("OpenAI GPT-Live session creation timed out.") from error
        except urllib.error.URLError as error:
            if isinstance(error.reason, (TimeoutError, socket.timeout)):
                raise VoiceProviderError(
                    "OpenAI GPT-Live session creation timed out."
                ) from error
            raise VoiceProviderError("OpenAI GPT-Live could not be reached.") from error
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise VoiceProviderError("OpenAI GPT-Live returned malformed JSON.") from error
        if not isinstance(payload, dict):
            raise VoiceProviderError("OpenAI GPT-Live returned malformed JSON.")
        session = payload.get("session")
        transport = payload.get("transport")
        if (
            not isinstance(session, dict)
            or not isinstance(session.get("id"), str)
            or not isinstance(transport, dict)
            or transport.get("type") != "webrtc"
            or not isinstance(transport.get("sdp"), str)
            or not transport["sdp"].strip()
        ):
            raise VoiceProviderError("OpenAI GPT-Live response is missing the SDP answer.")
        return payload


def voice_configuration(provider: OpenAILiveProvider | None = None) -> dict[str, Any]:
    selected = provider or OpenAILiveProvider()
    return {
        "configured": selected.configured,
        "provider": selected.provider_name,
        "model": selected.model,
        "mode": selected.mode,
    }


def create_live_voice_session(
    database_path: str | Path,
    *,
    decision_id: str,
    sdp: str,
    provider: OpenAILiveProvider | None = None,
) -> dict[str, Any]:
    browser_sdp = str(sdp or "")
    if not browser_sdp.strip() or not browser_sdp.startswith("v=0"):
        raise ValueError("A valid browser SDP offer is required.")
    if len(browser_sdp.encode("utf-8")) > MAX_SDP_BYTES:
        raise ValueError("The browser SDP offer is too large.")
    summary = get_voice_decision_summary(database_path, decision_id)
    selected = provider or OpenAILiveProvider()
    result = selected.create(sdp=browser_sdp, instructions=_voice_instructions(summary))
    return {
        **result,
        "selected_decision_id": summary["decision_id"],
        "provider": {
            "name": selected.provider_name,
            "model": selected.model,
            "mode": selected.mode,
        },
    }
