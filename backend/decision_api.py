"""Immutable market snapshots and checked OpenAI Decisions API proposals."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import socket
import sqlite3
import struct
import urllib.error
import urllib.request
import uuid
import zlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Protocol

from market_candles import form_one_minute_candles, parse_utc, utc_text
from market_db import SCHEMA
from market_indicators import calculate_moving_averages, validate_sma_windows
from market_timeframes import NYSECalendar, TIMEFRAME_MINUTES, derive_timeframe_candles
from paper_trading import ACCOUNT_ID, configured_starting_cash


OPENAI_DECISIONS_URL = "https://api.openai.com/v1/decisions"
DEFAULT_DECISION_MODEL = "gpt-6-luna"
SUPPORTED_TIMEFRAMES = {"1m", "5m", "15m", "1h", "1d"}
ALLOWED_ACTIONS = ("buy", "sell", "hold", "wait", "close")
QUESTION_NAME = "paper_action"
CHART_ACTION_QUESTION = "action"
CHART_CROSSOVER_QUESTION = "crossover"
CHART_EVIDENCE_QUESTION = "evidence"
CHART_CROSSOVERS = ("upward", "downward", "none", "unreadable")
CHART_EVIDENCE_CHOICES = ("sufficient", "insufficient")
REVIEW_QUESTION_NAME = "review_verdict"
REVIEW_VERDICTS = (
    "accept",
    "reject_insufficient_cash",
    "reject_unsupported_signal",
    "reject_account_state",
    "reject_insufficient_evidence",
)
MAX_CHART_IMAGE_BYTES = 5 * 1024 * 1024
MIN_CHART_WIDTH = 320
MIN_CHART_HEIGHT = 200


class ProviderTimeout(RuntimeError):
    """The provider did not answer within the configured timeout."""


class MalformedProviderAnswer(RuntimeError):
    """The provider response did not contain the required named choice."""


class ProviderConfigurationError(RuntimeError):
    """The live provider is not configured in the backend environment."""


class ProviderRequestError(RuntimeError):
    """The provider rejected the request or could not be reached."""


@dataclass(frozen=True)
class ProviderAnswer:
    proposal: str
    confidence: float | None
    request_id: str | None
    model: str
    raw_answer: dict[str, Any]


@dataclass(frozen=True)
class ChartProviderAnswer:
    action: str
    action_confidence: float | None
    crossover: str
    crossover_confidence: float | None
    evidence: str
    evidence_confidence: float | None
    request_id: str | None
    model: str
    raw_answers: dict[str, dict[str, Any]]


@dataclass(frozen=True)
class ReviewProviderAnswer:
    verdict: str
    confidence: float | None
    request_id: str | None
    model: str
    raw_answer: dict[str, Any]


class DecisionProvider(Protocol):
    provider_name: str
    model: str
    mode: str

    def decide(self, snapshot: dict[str, Any]) -> ProviderAnswer:
        """Return one typed proposal for an immutable snapshot."""

    def decide_chart(
        self,
        snapshot: dict[str, Any],
        image_data_url: str,
    ) -> ChartProviderAnswer:
        """Return three named choices for one frozen chart and snapshot."""

    def review(
        self,
        snapshot: dict[str, Any],
        *,
        analyst_action: str,
        backend_facts: dict[str, Any],
        analyst_answers: dict[str, Any],
        image_data_url: str | None = None,
    ) -> ReviewProviderAnswer:
        """Review one analyst result against the same immutable evidence."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def configured_order_size() -> int:
    raw = os.environ.get("PAPER_ORDER_SIZE", "1")
    try:
        value = int(raw)
    except (TypeError, ValueError) as error:
        raise ValueError("PAPER_ORDER_SIZE must be a positive whole number") from error
    if isinstance(raw, bool) or value <= 0 or str(value) != str(raw).strip():
        raise ValueError("PAPER_ORDER_SIZE must be a positive whole number")
    return value


def _positive_order_size(value: Any) -> int:
    if value is None:
        return configured_order_size()
    if isinstance(value, bool):
        raise ValueError("order_size must be a positive whole number")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as error:
        raise ValueError("order_size must be a positive whole number") from error
    if parsed <= 0 or str(parsed) != str(value).strip():
        raise ValueError("order_size must be a positive whole number")
    return parsed


def _connect(database_path: str | Path) -> sqlite3.Connection:
    path = Path(database_path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(SCHEMA)
    return connection


def _visible_observations(
    connection: sqlite3.Connection,
    *,
    symbol: str,
    decision_time: datetime,
) -> list[dict[str, Any]]:
    """Apply receipt-time visibility before resolving linked revisions."""
    rows = connection.execute(
        """
        SELECT *
        FROM market_observations
        WHERE ticker = ? AND source_time_utc IS NOT NULL
        ORDER BY id
        """,
        (symbol,),
    ).fetchall()
    visible = [
        dict(row)
        for row in rows
        if parse_utc(str(row["source_time_utc"])) <= decision_time
        and parse_utc(str(row["backend_receipt_time"])) <= decision_time
    ]
    superseded_ids = {
        int(row["supersedes_id"])
        for row in visible
        if row.get("supersedes_id") is not None
    }
    return [row for row in visible if int(row["id"]) not in superseded_ids]


def _paper_account_as_of(
    connection: sqlite3.Connection,
    *,
    symbol: str,
    decision_time_text: str,
) -> tuple[int, int]:
    account = connection.execute(
        "SELECT starting_cash_cents FROM paper_accounts WHERE id = ?",
        (ACCOUNT_ID,),
    ).fetchone()
    starting_cash_cents = (
        int(account["starting_cash_cents"])
        if account is not None
        else int(configured_starting_cash() * 100)
    )
    cash_cents = starting_cash_cents
    shares = 0
    fills = connection.execute(
        """
        SELECT orders.symbol, orders.side, orders.quantity,
               fills.gross_amount_cents
        FROM paper_fills AS fills
        JOIN paper_orders AS orders ON orders.id = fills.order_id
        WHERE fills.execution_time <= ?
        ORDER BY fills.execution_time, fills.id
        """,
        (decision_time_text,),
    ).fetchall()
    for fill in fills:
        quantity = int(fill["quantity"])
        gross_cents = int(fill["gross_amount_cents"])
        if fill["side"] == "buy":
            cash_cents -= gross_cents
            if fill["symbol"] == symbol:
                shares += quantity
        else:
            cash_cents += gross_cents
            if fill["symbol"] == symbol:
                shares -= quantity
    if cash_cents < 0 or shares < 0:
        raise RuntimeError("paper ledger cannot be reconstructed as a long-only account")
    return cash_cents, shares


def _optional_decimal_text(value: Any) -> str | None:
    if value is None:
        return None
    return format(Decimal(str(value)).normalize(), "f")


def _snapshot_payload(row: sqlite3.Row) -> dict[str, Any]:
    return json.loads(str(row["snapshot_json"]))


def _decision_time_for_candle(candle_timestamp: str, timeframe: str) -> datetime:
    """Return the exchange-session end of a selected chart candle."""
    start = parse_utc(candle_timestamp)
    session = NYSECalendar().session_for_minute(start)
    if session is None:
        raise ValueError("candle_timestamp is outside a supported NYSE core session")
    interval_minutes = TIMEFRAME_MINUTES[timeframe]
    if interval_minutes is None:
        return session.closes_at
    return min(start + timedelta(minutes=interval_minutes), session.closes_at)


def create_snapshot(
    database_path: str | Path,
    *,
    symbol: str,
    timeframe: str,
    candle_timestamp: str | None = None,
    decision_time: str | None = None,
    short_window: int = 5,
    long_window: int = 20,
    order_size: Any = None,
) -> dict[str, Any]:
    """Freeze one candle, indicators, and reconstructed paper account in SQLite."""
    normalized_symbol = str(symbol or "").strip().upper()
    if not normalized_symbol or len(normalized_symbol) > 32:
        raise ValueError("symbol is required and must be at most 32 characters")
    if timeframe not in SUPPORTED_TIMEFRAMES:
        raise ValueError("unsupported timeframe")
    validate_sma_windows(short_window, long_window)
    normalized_order_size = _positive_order_size(order_size)
    requested_candle_timestamp = None
    if candle_timestamp:
        requested_candle_timestamp = utc_text(parse_utc(candle_timestamp))
    if decision_time:
        decision_datetime = parse_utc(decision_time)
    elif requested_candle_timestamp:
        decision_datetime = _decision_time_for_candle(
            requested_candle_timestamp,
            timeframe,
        )
    else:
        decision_datetime = datetime.now(timezone.utc)
    decision_time_text = utc_text(decision_datetime)

    snapshot_id = f"snapshot_{uuid.uuid4().hex}"
    created_at = utc_now()
    with _connect(database_path) as connection:
        visible = _visible_observations(
            connection,
            symbol=normalized_symbol,
            decision_time=decision_datetime,
        )
        formed = form_one_minute_candles(
            visible,
            ticker=normalized_symbol,
            as_of=decision_datetime,
        )
        minutes = [
            {**item.candle, "available_at": item.candle["timestamp"]}
            for item in formed
        ]
        candles = derive_timeframe_candles(
            minutes,
            timeframe=timeframe,
            as_of=decision_datetime,
        )

        target = None
        if requested_candle_timestamp is not None:
            target = next(
                (
                    item
                    for item in candles
                    if item.candle["timestamp"] == requested_candle_timestamp
                ),
                None,
            )
        else:
            completed = [item for item in candles if item.complete]
            target = completed[-1] if completed else (candles[-1] if candles else None)

        moving_averages = calculate_moving_averages(
            candles,
            short_window=short_window,
            long_window=long_window,
        )
        target_timestamp = (
            str(target.candle["timestamp"])
            if target is not None
            else requested_candle_timestamp
        )
        indicator_point = next(
            (
                point
                for point in moving_averages.points
                if point.timestamp == target_timestamp
            ),
            None,
        )
        cash_cents, shares = _paper_account_as_of(
            connection,
            symbol=normalized_symbol,
            decision_time_text=decision_time_text,
        )
        market_data_label = (
            "RECORDED TEST INPUT"
            if any(int(row.get("is_test_data") or 0) for row in visible)
            else "RECORDED YAHOO FINANCE OBSERVATIONS"
        )

        reasons: list[str] = []
        if target is None:
            reasons.append("The requested candle is unavailable at the decision time.")
        elif not target.complete:
            reasons.append("The requested candle was not complete at the decision time.")
        if indicator_point is None or indicator_point.short is None:
            reasons.append(f"SMA({short_window}) is unavailable for the requested candle.")
        if indicator_point is None or indicator_point.long is None:
            reasons.append(f"SMA({long_window}) is unavailable for the requested candle.")
        eligibility_status = "ineligible" if reasons else "eligible"
        ineligibility_reason = " ".join(reasons) if reasons else None
        candle_payload = target.candle if target is not None else None
        short_value = indicator_point.short if indicator_point is not None else None
        long_value = indicator_point.long if indicator_point is not None else None
        crossover = (
            indicator_point.signal
            if indicator_point is not None and indicator_point.signal
            else "none"
        )
        source_max_observation_id = (
            max(int(row["id"]) for row in visible) if visible else None
        )
        snapshot = {
            "id": snapshot_id,
            "symbol": normalized_symbol,
            "timeframe": timeframe,
            "decision_time": decision_time_text,
            "market_data": {
                "label": market_data_label,
                "candle": candle_payload,
                "complete": bool(target.complete) if target is not None else False,
                "coverage": target.coverage if target is not None else None,
                "source_max_observation_id": source_max_observation_id,
            },
            "indicators": {
                "short_sma": {"window": short_window, "value": short_value},
                "long_sma": {"window": long_window, "value": long_value},
                "comparison": (
                    indicator_point.comparison if indicator_point is not None else "unavailable"
                ),
                "crossover": crossover,
            },
            "paper_account": {
                "label": "SIMULATED PAPER ACCOUNT",
                "cash_balance": cash_cents / 100,
                "position_quantity": shares,
                "order_size": normalized_order_size,
            },
            "eligibility": {
                "status": eligibility_status,
                "reason": ineligibility_reason,
            },
            "created_at": created_at,
        }
        with connection:
            connection.execute(
                """
                INSERT INTO decision_snapshots (
                    id, symbol, timeframe, candle_timestamp, decision_time,
                    candle_close, short_window, long_window, short_sma, long_sma,
                    crossover_status, account_cash_cents,
                    account_position_quantity, order_size, market_data_label,
                    source_max_observation_id, eligibility_status,
                    ineligibility_reason, snapshot_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot_id,
                    normalized_symbol,
                    timeframe,
                    target_timestamp,
                    decision_time_text,
                    _optional_decimal_text(
                        candle_payload.get("close") if candle_payload is not None else None
                    ),
                    short_window,
                    long_window,
                    _optional_decimal_text(short_value),
                    _optional_decimal_text(long_value),
                    crossover,
                    cash_cents,
                    shares,
                    normalized_order_size,
                    market_data_label,
                    source_max_observation_id,
                    eligibility_status,
                    ineligibility_reason,
                    json.dumps(snapshot, sort_keys=True, separators=(",", ":")),
                    created_at,
                ),
            )
    return snapshot


def get_snapshot(database_path: str | Path, snapshot_id: str) -> dict[str, Any] | None:
    with _connect(database_path) as connection:
        row = connection.execute(
            "SELECT * FROM decision_snapshots WHERE id = ?",
            (snapshot_id,),
        ).fetchone()
    return _snapshot_payload(row) if row is not None else None


def list_snapshots(
    database_path: str | Path,
    *,
    symbol: str | None = None,
    timeframe: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    normalized_limit = min(max(int(limit), 1), 100)
    clauses: list[str] = []
    parameters: list[Any] = []
    if symbol:
        clauses.append("symbol = ?")
        parameters.append(symbol.upper())
    if timeframe:
        clauses.append("timeframe = ?")
        parameters.append(timeframe)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connect(database_path) as connection:
        rows = connection.execute(
            f"""
            SELECT * FROM decision_snapshots
            {where}
            ORDER BY rowid DESC
            LIMIT ?
            """,
            (*parameters, normalized_limit),
        ).fetchall()
    return [_snapshot_payload(row) for row in rows]


class OpenAIDecisionsProvider:
    provider_name = "OpenAI Decisions API"
    mode = "live-model"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
    ):
        self.api_key = (
            os.environ.get("OPENAI_API_KEY", "") if api_key is None else api_key
        )
        self.model = model or os.environ.get(
            "OPENAI_DECISION_MODEL", DEFAULT_DECISION_MODEL
        )
        self.timeout_seconds = float(
            timeout_seconds
            if timeout_seconds is not None
            else os.environ.get("OPENAI_DECISION_TIMEOUT_SECONDS", "20")
        )

    def decide(self, snapshot: dict[str, Any]) -> ProviderAnswer:
        body = {
            "model": self.model,
            "input": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": (
                                "Evaluate this immutable market and simulated-account "
                                "snapshot. Choose one paper action."
                            ),
                        },
                        {"type": "input_json", "data": snapshot},
                    ],
                }
            ],
            "questions": [_action_question(QUESTION_NAME)],
        }
        payload = self._perform_request(body)
        return _parse_provider_payload(payload, requested_model=self.model)

    def decide_chart(
        self,
        snapshot: dict[str, Any],
        image_data_url: str,
    ) -> ChartProviderAnswer:
        body = {
            "model": self.model,
            "input": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": (
                                "Inspect this frozen chart screenshot and its matching immutable "
                                "market/account snapshot. Answer all three named questions. Treat "
                                "the image as evidence, not as permission to place an order."
                            ),
                        },
                        {"type": "input_image", "image_url": image_data_url},
                        {"type": "input_json", "data": snapshot},
                    ],
                }
            ],
            "questions": [
                _action_question(CHART_ACTION_QUESTION),
                {
                    "type": "choice",
                    "name": CHART_CROSSOVER_QUESTION,
                    "instructions": (
                        "Classify the visible SMA crossover at the selected completed candle. "
                        "Choose unreadable if the chart does not support a reliable visual claim."
                    ),
                    "choices": [
                        {"value": "upward", "description": "The short SMA crosses above the long SMA."},
                        {"value": "downward", "description": "The short SMA crosses below the long SMA."},
                        {"value": "none", "description": "No crossover occurs at the selected candle."},
                        {"value": "unreadable", "description": "The screenshot is not reliable enough to classify."},
                    ],
                },
                {
                    "type": "choice",
                    "name": CHART_EVIDENCE_QUESTION,
                    "instructions": "Is the screenshot and snapshot evidence sufficient to support the answers?",
                    "choices": [
                        {"value": "sufficient", "description": "The evidence is clear and mutually consistent."},
                        {"value": "insufficient", "description": "The evidence is missing, unclear, or inconsistent."},
                    ],
                },
            ],
        }
        payload = self._perform_request(body)
        return _parse_chart_provider_payload(payload, requested_model=self.model)

    def review(
        self,
        snapshot: dict[str, Any],
        *,
        analyst_action: str,
        backend_facts: dict[str, Any],
        analyst_answers: dict[str, Any],
        image_data_url: str | None = None,
    ) -> ReviewProviderAnswer:
        content: list[dict[str, Any]] = [
            {
                "type": "input_text",
                "text": (
                    "Act as an independent reviewer, not as the analyst. Review the analyst's "
                    "actual categorical output against the immutable snapshot and backend facts. "
                    "Choose exactly one review verdict. Do not propose a different trade and do "
                    "not authorize execution."
                ),
            }
        ]
        if image_data_url is not None:
            content.append({"type": "input_image", "image_url": image_data_url})
        content.append(
            {
                "type": "input_json",
                "data": {
                    "snapshot": snapshot,
                    "analyst_action": analyst_action,
                    "analyst_answers": analyst_answers,
                    "backend_facts": backend_facts,
                },
            }
        )
        body = {
            "model": self.model,
            "input": [{"role": "user", "content": content}],
            "questions": [_review_question()],
        }
        payload = self._perform_request(body)
        return _parse_review_provider_payload(payload, requested_model=self.model)

    def _perform_request(self, body: dict[str, Any]) -> dict[str, Any]:
        if not self.api_key:
            raise ProviderConfigurationError(
                "OPENAI_API_KEY is missing from the backend environment."
            )
        if self.model != DEFAULT_DECISION_MODEL:
            raise ProviderConfigurationError(
                f"The Decisions API currently requires {DEFAULT_DECISION_MODEL}."
            )
        request = urllib.request.Request(
            OPENAI_DECISIONS_URL,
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
            raise ProviderRequestError(
                f"OpenAI Decisions API returned HTTP {error.code}."
            ) from error
        except (TimeoutError, socket.timeout) as error:
            raise ProviderTimeout("OpenAI Decisions API request timed out.") from error
        except urllib.error.URLError as error:
            if isinstance(error.reason, (TimeoutError, socket.timeout)):
                raise ProviderTimeout("OpenAI Decisions API request timed out.") from error
            raise ProviderRequestError("OpenAI Decisions API could not be reached.") from error
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise MalformedProviderAnswer(
                "OpenAI Decisions API returned malformed JSON."
            ) from error
        if not isinstance(payload, dict):
            raise MalformedProviderAnswer("OpenAI Decisions API returned malformed JSON.")
        return payload


class ControlledDecisionProvider:
    """Deterministic test double; never used unless explicitly configured."""

    provider_name = "Controlled provider (test only)"
    model = "controlled-choice-v1"
    mode = "controlled-test"

    def __init__(
        self,
        proposal: str = "buy",
        failure: str | None = None,
        *,
        chart_crossover: str | None = None,
        chart_evidence: str = "sufficient",
        review_verdict: str = "accept",
        review_failure: str | None = None,
    ):
        self.proposal = proposal
        self.failure = failure
        self.chart_crossover = chart_crossover
        self.chart_evidence = chart_evidence
        self.review_verdict = review_verdict
        self.review_failure = review_failure
        self.received_image_sha256: str | None = None
        self.received_image_bytes: int | None = None
        self.review_received_image_sha256: str | None = None
        self.review_call_count = 0
        self.analyst_call_count = 0
        self.last_review_payload: dict[str, Any] | None = None

    def decide(self, snapshot: dict[str, Any]) -> ProviderAnswer:
        self.analyst_call_count += 1
        if self.failure == "timeout":
            raise ProviderTimeout("Controlled provider timeout.")
        if self.failure == "malformed":
            raise MalformedProviderAnswer("Controlled provider returned no named choice.")
        answer = {
            "type": "choice",
            "name": QUESTION_NAME,
            "choice": self.proposal,
            "confidence": 1.0,
            "probabilities": [{"value": self.proposal, "probability": 1.0}],
        }
        return ProviderAnswer(
            proposal=self.proposal,
            confidence=1.0,
            request_id="controlled-request",
            model=self.model,
            raw_answer=answer,
        )

    def decide_chart(
        self,
        snapshot: dict[str, Any],
        image_data_url: str,
    ) -> ChartProviderAnswer:
        self.analyst_call_count += 1
        if self.failure == "timeout":
            raise ProviderTimeout("Controlled provider timeout.")
        if self.failure in {"malformed", "chart_missing_answer"}:
            raise MalformedProviderAnswer("Controlled provider omitted a named chart answer.")
        image_bytes, _, _ = _decode_png_data_url(image_data_url)
        self.received_image_sha256 = hashlib.sha256(image_bytes).hexdigest()
        self.received_image_bytes = len(image_bytes)
        crossover = self.chart_crossover or str(
            snapshot.get("indicators", {}).get("crossover") or "none"
        )
        raw_answers = {
            CHART_ACTION_QUESTION: _controlled_choice(CHART_ACTION_QUESTION, self.proposal),
            CHART_CROSSOVER_QUESTION: _controlled_choice(CHART_CROSSOVER_QUESTION, crossover),
            CHART_EVIDENCE_QUESTION: _controlled_choice(CHART_EVIDENCE_QUESTION, self.chart_evidence),
        }
        return ChartProviderAnswer(
            action=self.proposal,
            action_confidence=1.0,
            crossover=crossover,
            crossover_confidence=1.0,
            evidence=self.chart_evidence,
            evidence_confidence=1.0,
            request_id="controlled-chart-request",
            model=self.model,
            raw_answers=raw_answers,
        )

    def review(
        self,
        snapshot: dict[str, Any],
        *,
        analyst_action: str,
        backend_facts: dict[str, Any],
        analyst_answers: dict[str, Any],
        image_data_url: str | None = None,
    ) -> ReviewProviderAnswer:
        self.review_call_count += 1
        if self.review_failure == "timeout":
            raise ProviderTimeout("Controlled reviewer timeout.")
        if self.review_failure == "malformed":
            raise MalformedProviderAnswer("Controlled reviewer returned no named verdict.")
        if image_data_url is not None:
            image_bytes, _, _ = _decode_png_data_url(image_data_url)
            self.review_received_image_sha256 = hashlib.sha256(image_bytes).hexdigest()
        self.last_review_payload = {
            "snapshot": snapshot,
            "analyst_action": analyst_action,
            "analyst_answers": analyst_answers,
            "backend_facts": backend_facts,
            "image_attached": image_data_url is not None,
        }
        raw_answer = _controlled_choice(REVIEW_QUESTION_NAME, self.review_verdict)
        return ReviewProviderAnswer(
            verdict=self.review_verdict,
            confidence=1.0,
            request_id="controlled-review-request",
            model=self.model,
            raw_answer=raw_answer,
        )


def _action_question(name: str) -> dict[str, Any]:
    return {
        "type": "choice",
        "name": name,
        "instructions": (
            "Choose the single paper action supported by the completed candle, "
            "SMA evidence, crossover, and long-only account state."
        ),
        "choices": [
            {"value": "buy", "description": "Open or add the configured number of long shares."},
            {"value": "sell", "description": "Reduce an existing long position by the configured size."},
            {"value": "hold", "description": "Keep an existing long position unchanged."},
            {"value": "wait", "description": "Stay flat without opening a position."},
            {"value": "close", "description": "Exit the entire existing long position."},
        ],
    }


def _review_question() -> dict[str, Any]:
    return {
        "type": "choice",
        "name": REVIEW_QUESTION_NAME,
        "instructions": (
            "Review the analyst's action against the frozen market, indicator, chart (when "
            "present), cash, and position facts. Accept only when the proposal is supported."
        ),
        "choices": [
            {"value": "accept", "description": "The proposal is supported by the supplied facts."},
            {
                "value": "reject_insufficient_cash",
                "description": "The proposed purchase costs more than the simulated cash.",
            },
            {
                "value": "reject_unsupported_signal",
                "description": "The proposed action is not supported by the SMA crossover.",
            },
            {
                "value": "reject_account_state",
                "description": "The proposal conflicts with the current simulated position.",
            },
            {
                "value": "reject_insufficient_evidence",
                "description": "The supplied snapshot or chart evidence is insufficient.",
            },
        ],
    }


def _controlled_choice(name: str, choice: str) -> dict[str, Any]:
    return {
        "type": "choice",
        "name": name,
        "choice": choice,
        "confidence": 1.0,
        "probabilities": [{"value": choice, "probability": 1.0}],
    }


def _named_choice(
    payload: dict[str, Any],
    *,
    name: str,
    allowed: tuple[str, ...],
) -> tuple[str, float | None, dict[str, Any]]:
    answers = payload.get("answers")
    if not isinstance(answers, list):
        raise MalformedProviderAnswer("Provider response is missing answers.")
    matching = [
        item for item in answers if isinstance(item, dict) and item.get("name") == name
    ]
    if len(matching) != 1:
        raise MalformedProviderAnswer(
            f"Provider response must contain exactly one named {name} answer."
        )
    answer = matching[0]
    if answer.get("type") == "refusal":
        raise MalformedProviderAnswer(f"Provider refused the named {name} question.")
    choice = answer.get("choice")
    if answer.get("type") != "choice" or choice not in allowed:
        raise MalformedProviderAnswer(f"Provider answer {name} is not an allowed choice.")
    confidence = answer.get("confidence")
    if confidence is not None and not isinstance(confidence, (int, float)):
        raise MalformedProviderAnswer(f"Provider confidence for {name} is not numeric.")
    return str(choice), float(confidence) if confidence is not None else None, answer


def _parse_chart_provider_payload(
    payload: Any,
    *,
    requested_model: str,
) -> ChartProviderAnswer:
    if not isinstance(payload, dict):
        raise MalformedProviderAnswer("Provider response is malformed.")
    action, action_confidence, action_raw = _named_choice(
        payload,
        name=CHART_ACTION_QUESTION,
        allowed=ALLOWED_ACTIONS,
    )
    crossover, crossover_confidence, crossover_raw = _named_choice(
        payload,
        name=CHART_CROSSOVER_QUESTION,
        allowed=CHART_CROSSOVERS,
    )
    evidence, evidence_confidence, evidence_raw = _named_choice(
        payload,
        name=CHART_EVIDENCE_QUESTION,
        allowed=CHART_EVIDENCE_CHOICES,
    )
    return ChartProviderAnswer(
        action=action,
        action_confidence=action_confidence,
        crossover=crossover,
        crossover_confidence=crossover_confidence,
        evidence=evidence,
        evidence_confidence=evidence_confidence,
        request_id=str(payload["id"]) if payload.get("id") else None,
        model=str(payload.get("model") or requested_model),
        raw_answers={
            CHART_ACTION_QUESTION: action_raw,
            CHART_CROSSOVER_QUESTION: crossover_raw,
            CHART_EVIDENCE_QUESTION: evidence_raw,
        },
    )


def _parse_review_provider_payload(
    payload: Any,
    *,
    requested_model: str,
) -> ReviewProviderAnswer:
    if not isinstance(payload, dict):
        raise MalformedProviderAnswer("Reviewer response is malformed.")
    verdict, confidence, raw_answer = _named_choice(
        payload,
        name=REVIEW_QUESTION_NAME,
        allowed=REVIEW_VERDICTS,
    )
    return ReviewProviderAnswer(
        verdict=verdict,
        confidence=confidence,
        request_id=str(payload["id"]) if payload.get("id") else None,
        model=str(payload.get("model") or requested_model),
        raw_answer=raw_answer,
    )


def _parse_provider_payload(
    payload: Any,
    *,
    requested_model: str,
) -> ProviderAnswer:
    if not isinstance(payload, dict) or not isinstance(payload.get("answers"), list):
        raise MalformedProviderAnswer("Provider response is missing answers.")
    answer = next(
        (
            item
            for item in payload["answers"]
            if isinstance(item, dict) and item.get("name") == QUESTION_NAME
        ),
        None,
    )
    if answer is None:
        raise MalformedProviderAnswer(
            f"Provider response is missing the named {QUESTION_NAME} answer."
        )
    if answer.get("type") == "refusal":
        raise MalformedProviderAnswer("Provider refused the named choice question.")
    proposal = answer.get("choice")
    if answer.get("type") != "choice" or proposal not in ALLOWED_ACTIONS:
        raise MalformedProviderAnswer("Provider answer is not an allowed choice.")
    confidence = answer.get("confidence")
    if confidence is not None and not isinstance(confidence, (int, float)):
        raise MalformedProviderAnswer("Provider confidence is not numeric.")
    return ProviderAnswer(
        proposal=str(proposal),
        confidence=float(confidence) if confidence is not None else None,
        request_id=str(payload["id"]) if payload.get("id") else None,
        model=str(payload.get("model") or requested_model),
        raw_answer=answer,
    )


def configured_provider() -> DecisionProvider:
    mode = os.environ.get("DECISION_PROVIDER_MODE", "openai").strip().lower()
    if mode == "controlled-test":
        proposal = os.environ.get("DECISION_TEST_CHOICE", "buy").strip().lower()
        chart_crossover = os.environ.get("DECISION_TEST_CHART_CROSSOVER", "").strip().lower()
        chart_evidence = os.environ.get(
            "DECISION_TEST_CHART_EVIDENCE", "sufficient"
        ).strip().lower()
        review_verdict = os.environ.get(
            "DECISION_TEST_REVIEW_VERDICT", "accept"
        ).strip().lower()
        review_failure = os.environ.get("DECISION_TEST_REVIEW_FAILURE", "").strip().lower()
        return ControlledDecisionProvider(
            proposal=proposal,
            chart_crossover=chart_crossover or None,
            chart_evidence=chart_evidence,
            review_verdict=review_verdict,
            review_failure=review_failure or None,
        )
    if mode != "openai":
        raise ProviderConfigurationError(
            "DECISION_PROVIDER_MODE must be openai or controlled-test."
        )
    return OpenAIDecisionsProvider()


def _validation_for_proposal(
    proposal: str,
    snapshot: dict[str, Any],
) -> tuple[bool, str]:
    account = snapshot["paper_account"]
    candle = snapshot["market_data"]["candle"]
    cash_cents = int(Decimal(str(account["cash_balance"])) * 100)
    shares = int(account["position_quantity"])
    order_size = int(account["order_size"])
    close = Decimal(str(candle["close"]))
    estimated_cost_cents = int(
        (close * order_size * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    if proposal == "buy":
        if estimated_cost_cents > cash_cents:
            return False, (
                f"Buy needs about ${estimated_cost_cents / 100:,.2f} at the snapshot close, "
                f"but simulated cash is ${cash_cents / 100:,.2f}."
            )
        return True, f"Simulated cash can cover {order_size} share(s) at the snapshot close."
    if proposal == "sell":
        if shares < order_size:
            return False, (
                f"Sell needs {order_size} share(s), but the snapshot position holds {shares}."
            )
        return True, f"The long position can be reduced by {order_size} share(s)."
    if proposal == "close":
        if shares <= 0:
            return False, "Close is invalid because the snapshot position is flat."
        return True, f"The snapshot has {shares} share(s) available to close."
    if proposal == "hold":
        if shares <= 0:
            return False, "Hold is invalid while flat; wait is the flat-state action."
        return True, f"Hold keeps the existing {shares}-share long position."
    if proposal == "wait":
        if shares != 0:
            return False, "Wait is invalid with an open position; hold keeps it unchanged."
        return True, "Wait keeps the flat simulated account in cash."
    return False, "The provider proposal is outside the allowed action set."


def _strategy_validation_for_proposal(
    proposal: str,
    snapshot: dict[str, Any],
) -> tuple[bool, str]:
    crossover = str(snapshot["indicators"].get("crossover") or "none")
    shares = int(snapshot["paper_account"]["position_quantity"])
    if crossover == "upward":
        if proposal != "buy":
            return False, f"An upward crossover supports buy, not {proposal}."
        return True, "The upward crossover supports a buy proposal."
    if crossover == "downward":
        allowed = {"sell", "close"} if shares > 0 else {"wait"}
        if proposal not in allowed:
            return False, (
                f"A downward crossover with {shares} share(s) supports "
                f"{', '.join(sorted(allowed))}, not {proposal}."
            )
        return True, f"The downward crossover supports {proposal} for this position."
    expected = "hold" if shares > 0 else "wait"
    if proposal != expected:
        return False, (
            f"With no confirmed crossover and {shares} share(s), the strategy "
            f"supports {expected}, not {proposal}."
        )
    return True, f"With no confirmed crossover, {expected} matches the position state."


def _reviewer_verdict_detail(
    verdict: str,
    snapshot: dict[str, Any],
    analyst_action: str,
) -> str:
    facts = _facts(snapshot)
    if verdict == "accept":
        return f"Reviewer accepted the analyst's {analyst_action} proposal."
    if verdict == "reject_insufficient_cash":
        close = Decimal(str(facts["candle_close"]))
        size = int(facts["configured_order_size"])
        estimated = close * size
        return (
            f"Reviewer rejected for insufficient cash: simulated cash is "
            f"${facts['simulated_cash']:,.2f} and {size} share(s) at the snapshot "
            f"close cost about ${estimated:,.2f}."
        )
    if verdict == "reject_unsupported_signal":
        return (
            f"Reviewer rejected an unsupported signal: Python recorded crossover="
            f"{facts['crossover']} while the analyst proposed {analyst_action}."
        )
    if verdict == "reject_account_state":
        return (
            f"Reviewer rejected the account state: the simulated position contains "
            f"{facts['simulated_position_quantity']} share(s)."
        )
    if verdict == "reject_insufficient_evidence":
        return "Reviewer rejected because the supplied snapshot or chart evidence was insufficient."
    return "Reviewer returned an unsupported verdict."


def _call_reviewer(
    provider: DecisionProvider,
    *,
    snapshot: dict[str, Any],
    analyst_action: str,
    analyst_answers: dict[str, Any],
    image_data_url: str | None = None,
) -> dict[str, Any]:
    facts = _facts(snapshot)
    try:
        answer = provider.review(
            snapshot,
            analyst_action=analyst_action,
            backend_facts=facts,
            analyst_answers=analyst_answers,
            image_data_url=image_data_url,
        )
        if answer.verdict not in REVIEW_VERDICTS:
            raise MalformedProviderAnswer("Reviewer verdict is not an allowed choice.")
        return {
            "provider": provider.provider_name,
            "model": answer.model,
            "mode": provider.mode,
            "request_id": answer.request_id,
            "verdict": answer.verdict,
            "confidence": answer.confidence,
            "output": answer.raw_answer,
            "status": "answered",
            "detail": _reviewer_verdict_detail(answer.verdict, snapshot, analyst_action),
        }
    except ProviderTimeout as error:
        status = "timeout"
        detail = str(error)
    except MalformedProviderAnswer as error:
        status = "malformed"
        detail = str(error)
    except ProviderConfigurationError as error:
        status = "configuration_error"
        detail = str(error)
    except ProviderRequestError as error:
        status = "provider_error"
        detail = str(error)
    return {
        "provider": provider.provider_name,
        "model": provider.model,
        "mode": provider.mode,
        "request_id": None,
        "verdict": None,
        "confidence": None,
        "output": None,
        "status": status,
        "detail": detail,
    }


def _final_review_status(
    *,
    reviewer: dict[str, Any],
    account_check: dict[str, Any],
    strategy_check: dict[str, Any],
    prior_status: str | None = None,
    prior_detail: str | None = None,
) -> tuple[str, str, bool]:
    if reviewer["status"] != "answered":
        statuses = {
            "timeout": "reviewer_timeout",
            "malformed": "reviewer_malformed",
            "configuration_error": "reviewer_configuration",
            "provider_error": "reviewer_error",
        }
        return statuses[reviewer["status"]], reviewer["detail"], False
    if reviewer["verdict"] != "accept":
        return "reviewer_rejected", reviewer["detail"], False
    if not account_check["passed"]:
        return "rejected_by_backend", account_check["detail"], False
    if not strategy_check["passed"]:
        return "unsupported_strategy", strategy_check["detail"], False
    if prior_status is not None and prior_status != "validated":
        return prior_status, str(prior_detail or "Additional evidence check failed."), False
    return "validated", (
        f"{reviewer['detail']} {account_check['detail']} {strategy_check['detail']}"
    ), True


def _facts(snapshot: dict[str, Any]) -> dict[str, Any]:
    candle = snapshot["market_data"]["candle"] or {}
    indicators = snapshot["indicators"]
    account = snapshot["paper_account"]
    return {
        "market_data_label": snapshot["market_data"]["label"],
        "symbol": snapshot["symbol"],
        "timeframe": snapshot["timeframe"],
        "candle_timestamp": candle.get("timestamp"),
        "candle_close": candle.get("close"),
        "short_sma": indicators["short_sma"],
        "long_sma": indicators["long_sma"],
        "crossover": indicators["crossover"],
        "simulated_cash": account["cash_balance"],
        "simulated_position_quantity": account["position_quantity"],
        "configured_order_size": account["order_size"],
    }


def _factual_explanation(
    snapshot: dict[str, Any],
    *,
    proposal: str | None,
    validation_detail: str,
) -> str:
    facts = _facts(snapshot)
    short = facts["short_sma"]
    long = facts["long_sma"]
    proposal_text = proposal.upper() if proposal else "NO VALID PROPOSAL"
    return (
        f"Model proposal: {proposal_text}. Backend facts: the completed "
        f"{facts['symbol']} {facts['timeframe']} candle at {facts['candle_timestamp']} "
        f"closed at {facts['candle_close']}; SMA({short['window']})={short['value']} and "
        f"SMA({long['window']})={long['value']}, with crossover={facts['crossover']}; "
        f"the simulated account had ${facts['simulated_cash']:,.2f} cash and "
        f"{facts['simulated_position_quantity']} share(s). Backend validation: "
        f"{validation_detail} No order was created and the paper account was unchanged."
    )


def _chart_questions() -> list[dict[str, Any]]:
    return [
        {
            "name": CHART_ACTION_QUESTION,
            "text": "Which paper action does the chart support?",
            "choices": list(ALLOWED_ACTIONS),
        },
        {
            "name": CHART_CROSSOVER_QUESTION,
            "text": "What SMA crossover is visible at the selected completed candle?",
            "choices": list(CHART_CROSSOVERS),
        },
        {
            "name": CHART_EVIDENCE_QUESTION,
            "text": "Is the chart and snapshot evidence sufficient?",
            "choices": list(CHART_EVIDENCE_CHOICES),
        },
    ]


def _decode_png_data_url(value: Any) -> tuple[bytes, int, int]:
    if not isinstance(value, str) or not value.startswith("data:image/png;base64,"):
        raise ValueError("chart_image must be a PNG data URL")
    encoded = value.split(",", 1)[1]
    try:
        image_bytes = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("chart_image contains invalid base64 data") from error
    if not image_bytes or len(image_bytes) > MAX_CHART_IMAGE_BYTES:
        raise ValueError("chart_image must be between 1 byte and 5 MiB")
    if len(image_bytes) < 33 or image_bytes[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("chart_image is not a readable PNG")
    offset = 8
    chunks: list[tuple[bytes, bytes]] = []
    try:
        while offset < len(image_bytes):
            length = struct.unpack(">I", image_bytes[offset : offset + 4])[0]
            chunk_type = image_bytes[offset + 4 : offset + 8]
            data_start = offset + 8
            data_end = data_start + length
            crc_end = data_end + 4
            if crc_end > len(image_bytes):
                raise ValueError
            expected_crc = struct.unpack(">I", image_bytes[data_end:crc_end])[0]
            actual_crc = zlib.crc32(chunk_type)
            actual_crc = zlib.crc32(image_bytes[data_start:data_end], actual_crc) & 0xFFFFFFFF
            if actual_crc != expected_crc:
                raise ValueError
            chunks.append((chunk_type, image_bytes[data_start:data_end]))
            offset = crc_end
            if chunk_type == b"IEND":
                break
    except (struct.error, ValueError) as error:
        raise ValueError("chart_image is not a readable PNG") from error
    if offset != len(image_bytes) or not chunks or chunks[0][0] != b"IHDR":
        raise ValueError("chart_image is not a readable PNG")
    if chunks[-1] != (b"IEND", b"") or len(chunks[0][1]) != 13:
        raise ValueError("chart_image is not a readable PNG")
    width, height, bit_depth, color_type, compression, filtering, interlace = struct.unpack(
        ">IIBBBBB", chunks[0][1]
    )
    if (
        width < MIN_CHART_WIDTH
        or height < MIN_CHART_HEIGHT
        or width > 4096
        or height > 4096
    ):
        raise ValueError(
            f"chart_image must be between {MIN_CHART_WIDTH}x{MIN_CHART_HEIGHT} and 4096x4096 pixels"
        )
    if (bit_depth, color_type, compression, filtering, interlace) not in {
        (8, 2, 0, 0, 0),
        (8, 6, 0, 0, 0),
    }:
        raise ValueError("chart_image uses an unsupported PNG encoding")
    compressed = b"".join(data for chunk_type, data in chunks if chunk_type == b"IDAT")
    expected_row_bytes = width * (3 if color_type == 2 else 4) + 1
    try:
        decoded = zlib.decompress(compressed)
    except zlib.error as error:
        raise ValueError("chart_image is not a readable PNG") from error
    if len(decoded) != expected_row_bytes * height:
        raise ValueError("chart_image is not a readable PNG")
    return image_bytes, width, height


def _validated_chart_context(
    context: Any,
    snapshot: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(context, dict):
        raise ValueError("chart_context must be an object")
    normalized = dict(context)
    expected_cutoff = snapshot["market_data"]["candle"]["timestamp"]
    required_matches = {
        "snapshot_id": snapshot["id"],
        "symbol": snapshot["symbol"],
        "timeframe": snapshot["timeframe"],
        "cutoff": expected_cutoff,
    }
    mismatches = [
        name
        for name, expected in required_matches.items()
        if str(normalized.get(name) or "") != str(expected)
    ]
    if mismatches:
        raise ValueError(
            "chart_context does not match the saved snapshot: " + ", ".join(mismatches)
        )
    if normalized.get("selected_complete") is not True:
        raise ValueError("chart_context must identify a completed selected candle")
    range_from = utc_text(parse_utc(str(normalized.get("range_from") or "")))
    range_to = utc_text(parse_utc(str(normalized.get("range_to") or "")))
    if range_to != expected_cutoff or parse_utc(range_from) > parse_utc(range_to):
        raise ValueError("chart_context range must end at the selected cutoff")
    candle_count = normalized.get("candle_count")
    if isinstance(candle_count, bool) or not isinstance(candle_count, int) or candle_count < 1:
        raise ValueError("chart_context candle_count must be a positive whole number")
    normalized.update(
        {
            "snapshot_id": snapshot["id"],
            "symbol": snapshot["symbol"],
            "timeframe": snapshot["timeframe"],
            "cutoff": expected_cutoff,
            "range_from": range_from,
            "range_to": range_to,
            "candle_count": candle_count,
            "selected_complete": True,
        }
    )
    return normalized


def _capture_directory(database_path: str | Path) -> Path:
    return Path(database_path).expanduser().resolve().parent / "decision-captures"


def _save_chart_analysis(
    database_path: str | Path,
    *,
    decision_id: str,
    snapshot_id: str,
    image_path: str | None,
    image_sha256: str | None,
    image_bytes: int | None,
    image_width: int | None,
    image_height: int | None,
    chart_context: dict[str, Any],
    answers: dict[str, dict[str, Any]] | None,
    visual_crossover: str | None,
    crossover_validation: str,
    evidence_status: str | None,
    automation_eligible: bool,
    created_at: str,
) -> None:
    with _connect(database_path) as connection, connection:
        connection.execute(
            """
            INSERT INTO decision_chart_analyses (
                decision_id, snapshot_id, image_path, image_sha256, image_bytes,
                image_width, image_height, chart_context_json, questions_json,
                answers_json, visual_crossover, crossover_validation,
                evidence_status, automation_eligible, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                decision_id,
                snapshot_id,
                image_path,
                image_sha256,
                image_bytes,
                image_width,
                image_height,
                json.dumps(chart_context, sort_keys=True),
                json.dumps(_chart_questions(), sort_keys=True),
                json.dumps(answers, sort_keys=True) if answers is not None else None,
                visual_crossover,
                crossover_validation,
                evidence_status,
                int(automation_eligible),
                created_at,
            ),
        )


def _chart_analysis_from_row(row: sqlite3.Row) -> dict[str, Any]:
    answers_raw = json.loads(str(row["answers_json"])) if row["answers_json"] else {}
    answers = {
        name: {
            "choice": answer.get("choice"),
            "confidence": answer.get("confidence"),
        }
        for name, answer in answers_raw.items()
        if isinstance(answer, dict)
    }
    return {
        "image_url": (
            f"/api/decisions/{row['decision_id']}/chart.png" if row["image_path"] else None
        ),
        "image_sha256": row["image_sha256"],
        "image_bytes": row["image_bytes"],
        "image_dimensions": {
            "width": row["image_width"],
            "height": row["image_height"],
        },
        "context": json.loads(str(row["chart_context_json"])),
        "questions": json.loads(str(row["questions_json"])),
        "answers": answers,
        "python_crossover": None,
        "visual_crossover": row["visual_crossover"],
        "crossover_validation": row["crossover_validation"],
        "evidence_status": row["evidence_status"],
        "automation_eligible": bool(row["automation_eligible"]),
    }


def get_chart_image_path(database_path: str | Path, decision_id: str) -> Path | None:
    with _connect(database_path) as connection:
        row = connection.execute(
            "SELECT image_path FROM decision_chart_analyses WHERE decision_id = ?",
            (decision_id,),
        ).fetchone()
    if row is None or not row["image_path"]:
        return None
    path = Path(str(row["image_path"])).resolve()
    capture_root = _capture_directory(database_path).resolve()
    if path.parent != capture_root or not path.is_file():
        return None
    return path


def _save_decision(
    database_path: str | Path,
    *,
    decision_id: str,
    snapshot_id: str | None,
    provider: DecisionProvider,
    model: str,
    provider_request_id: str | None,
    proposal: str | None,
    confidence: float | None,
    explanation: str,
    validation_status: str,
    status_detail: str,
    answer: dict[str, Any] | None,
    created_at: str,
) -> None:
    with _connect(database_path) as connection, connection:
        connection.execute(
            """
            INSERT INTO model_decisions (
                id, snapshot_id, provider, model, provider_mode,
                provider_request_id, proposal, confidence, explanation,
                validation_status, status_detail, answer_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                decision_id,
                snapshot_id,
                provider.provider_name,
                model,
                provider.mode,
                provider_request_id,
                proposal,
                confidence,
                explanation,
                validation_status,
                status_detail,
                json.dumps(answer, sort_keys=True) if answer is not None else None,
                created_at,
            ),
        )


def _save_review(
    database_path: str | Path,
    *,
    decision_id: str,
    snapshot_id: str,
    analyst: dict[str, Any],
    reviewer: dict[str, Any],
    account_check: dict[str, Any],
    strategy_check: dict[str, Any],
    final_status: str,
    final_detail: str,
    final_eligible: bool,
    created_at: str,
) -> None:
    with _connect(database_path) as connection, connection:
        connection.execute(
            """
            INSERT INTO decision_reviews (
                decision_id, snapshot_id, analyst_provider, analyst_model,
                analyst_mode, analyst_request_id, analyst_output_json,
                reviewer_provider, reviewer_model, reviewer_mode,
                reviewer_request_id, reviewer_verdict, reviewer_confidence,
                reviewer_output_json, reviewer_status, reviewer_detail,
                account_check_json, strategy_check_json, final_eligible,
                final_status, final_detail, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                decision_id,
                snapshot_id,
                analyst["provider"],
                analyst["model"],
                analyst["mode"],
                analyst.get("request_id"),
                json.dumps(analyst, sort_keys=True),
                reviewer["provider"],
                reviewer["model"],
                reviewer["mode"],
                reviewer.get("request_id"),
                reviewer.get("verdict"),
                reviewer.get("confidence"),
                json.dumps(reviewer.get("output"), sort_keys=True)
                if reviewer.get("output") is not None
                else None,
                reviewer["status"],
                reviewer["detail"],
                json.dumps(account_check, sort_keys=True),
                json.dumps(strategy_check, sort_keys=True),
                int(final_eligible),
                final_status,
                final_detail,
                created_at,
            ),
        )


def _agent_review_record(
    *,
    analyst: dict[str, Any],
    reviewer: dict[str, Any],
    account_check: dict[str, Any],
    strategy_check: dict[str, Any],
    final_status: str,
    final_detail: str,
    final_eligible: bool,
) -> dict[str, Any]:
    return {
        "analyst": analyst,
        "reviewer": reviewer,
        "backend_checks": {
            "account": account_check,
            "strategy": strategy_check,
        },
        "final_check": {
            "status": final_status,
            "detail": final_detail,
            "eligible": final_eligible,
            "account_untouched": True,
        },
    }


def _decision_response(
    *,
    decision_id: str,
    snapshot: dict[str, Any] | None,
    provider: DecisionProvider,
    model: str,
    proposal: str | None,
    confidence: float | None,
    explanation: str,
    validation_status: str,
    status_detail: str,
    created_at: str,
    chart_analysis: dict[str, Any] | None = None,
    agent_review: dict[str, Any] | None = None,
) -> dict[str, Any]:
    response = {
        "id": decision_id,
        "snapshot_id": snapshot["id"] if snapshot is not None else None,
        "model_call": {
            "provider": provider.provider_name,
            "model": model,
            "mode": provider.mode,
        },
        "model_proposal": {"action": proposal, "confidence": confidence},
        "backend_facts": _facts(snapshot) if snapshot is not None else None,
        "validation_status": validation_status,
        "status_detail": status_detail,
        "explanation": explanation,
        "account_untouched": True,
        "created_at": created_at,
    }
    if chart_analysis is not None:
        chart_analysis = dict(chart_analysis)
        chart_analysis["python_crossover"] = (
            snapshot["indicators"]["crossover"] if snapshot is not None else None
        )
        response["chart_analysis"] = chart_analysis
    if agent_review is not None:
        response["agent_review"] = agent_review
    return response


def request_decision(
    database_path: str | Path,
    *,
    snapshot_id: str | None,
    provider: DecisionProvider | None = None,
    chart_image: str | None = None,
    chart_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Ask for a proposal, validate it, persist it, and never execute it."""
    selected_provider = provider or configured_provider()
    decision_id = f"decision_{uuid.uuid4().hex}"
    created_at = utc_now()
    normalized_snapshot_id = str(snapshot_id or "").strip()
    snapshot = (
        get_snapshot(database_path, normalized_snapshot_id)
        if normalized_snapshot_id
        else None
    )

    if snapshot is None:
        detail = (
            "snapshot_id is required."
            if not normalized_snapshot_id
            else "snapshot_id does not identify a saved snapshot."
        )
        explanation = f"No model call was made. {detail} The paper account was unchanged."
        status = "missing_input"
        _save_decision(
            database_path,
            decision_id=decision_id,
            snapshot_id=None,
            provider=selected_provider,
            model=selected_provider.model,
            provider_request_id=None,
            proposal=None,
            confidence=None,
            explanation=explanation,
            validation_status=status,
            status_detail=detail,
            answer=None,
            created_at=created_at,
        )
        return _decision_response(
            decision_id=decision_id,
            snapshot=None,
            provider=selected_provider,
            model=selected_provider.model,
            proposal=None,
            confidence=None,
            explanation=explanation,
            validation_status=status,
            status_detail=detail,
            created_at=created_at,
        )

    if snapshot["eligibility"]["status"] != "eligible":
        detail = str(snapshot["eligibility"]["reason"] or "Snapshot is incomplete.")
        explanation = (
            f"No model call was made because snapshot {snapshot['id']} is ineligible. "
            f"{detail} The paper account was unchanged."
        )
        status = "snapshot_ineligible"
        _save_decision(
            database_path,
            decision_id=decision_id,
            snapshot_id=snapshot["id"],
            provider=selected_provider,
            model=selected_provider.model,
            provider_request_id=None,
            proposal=None,
            confidence=None,
            explanation=explanation,
            validation_status=status,
            status_detail=detail,
            answer=None,
            created_at=created_at,
        )
        return _decision_response(
            decision_id=decision_id,
            snapshot=snapshot,
            provider=selected_provider,
            model=selected_provider.model,
            proposal=None,
            confidence=None,
            explanation=explanation,
            validation_status=status,
            status_detail=detail,
            created_at=created_at,
        )

    chart_requested = chart_image is not None or chart_context is not None
    if chart_requested:
        return _request_chart_decision(
            database_path,
            decision_id=decision_id,
            created_at=created_at,
            snapshot=snapshot,
            provider=selected_provider,
            chart_image=chart_image,
            chart_context=chart_context,
        )

    try:
        answer = selected_provider.decide(snapshot)
        if answer.proposal not in ALLOWED_ACTIONS:
            raise MalformedProviderAnswer("Provider answer is not an allowed choice.")
    except ProviderTimeout as error:
        status = "provider_timeout"
        detail = str(error)
        answer = None
    except MalformedProviderAnswer as error:
        status = "malformed_answer"
        detail = str(error)
        answer = None
    except ProviderConfigurationError as error:
        status = "provider_configuration"
        detail = str(error)
        answer = None
    except ProviderRequestError as error:
        status = "provider_error"
        detail = str(error)
        answer = None

    if answer is None:
        explanation = _factual_explanation(
            snapshot,
            proposal=None,
            validation_detail=detail,
        )
        _save_decision(
            database_path,
            decision_id=decision_id,
            snapshot_id=snapshot["id"],
            provider=selected_provider,
            model=selected_provider.model,
            provider_request_id=None,
            proposal=None,
            confidence=None,
            explanation=explanation,
            validation_status=status,
            status_detail=detail,
            answer=None,
            created_at=created_at,
        )
        return _decision_response(
            decision_id=decision_id,
            snapshot=snapshot,
            provider=selected_provider,
            model=selected_provider.model,
            proposal=None,
            confidence=None,
            explanation=explanation,
            validation_status=status,
            status_detail=detail,
            created_at=created_at,
        )

    account_valid, account_detail = _validation_for_proposal(answer.proposal, snapshot)
    strategy_valid, strategy_detail = _strategy_validation_for_proposal(
        answer.proposal,
        snapshot,
    )
    account_check = {"passed": account_valid, "detail": account_detail}
    strategy_check = {"passed": strategy_valid, "detail": strategy_detail}
    analyst = {
        "role": "analyst",
        "provider": selected_provider.provider_name,
        "model": answer.model,
        "mode": selected_provider.mode,
        "request_id": answer.request_id,
        "action": answer.proposal,
        "confidence": answer.confidence,
        "output": answer.raw_answer,
    }
    reviewer = _call_reviewer(
        selected_provider,
        snapshot=snapshot,
        analyst_action=answer.proposal,
        analyst_answers={QUESTION_NAME: answer.raw_answer},
    )
    status, detail, final_eligible = _final_review_status(
        reviewer=reviewer,
        account_check=account_check,
        strategy_check=strategy_check,
    )
    explanation = _factual_explanation(
        snapshot,
        proposal=answer.proposal,
        validation_detail=detail,
    )
    _save_decision(
        database_path,
        decision_id=decision_id,
        snapshot_id=snapshot["id"],
        provider=selected_provider,
        model=answer.model,
        provider_request_id=answer.request_id,
        proposal=answer.proposal,
        confidence=answer.confidence,
        explanation=explanation,
        validation_status=status,
        status_detail=detail,
        answer=answer.raw_answer,
        created_at=created_at,
    )
    _save_review(
        database_path,
        decision_id=decision_id,
        snapshot_id=snapshot["id"],
        analyst=analyst,
        reviewer=reviewer,
        account_check=account_check,
        strategy_check=strategy_check,
        final_status=status,
        final_detail=detail,
        final_eligible=final_eligible,
        created_at=created_at,
    )
    agent_review = _agent_review_record(
        analyst=analyst,
        reviewer=reviewer,
        account_check=account_check,
        strategy_check=strategy_check,
        final_status=status,
        final_detail=detail,
        final_eligible=final_eligible,
    )
    return _decision_response(
        decision_id=decision_id,
        snapshot=snapshot,
        provider=selected_provider,
        model=answer.model,
        proposal=answer.proposal,
        confidence=answer.confidence,
        explanation=explanation,
        validation_status=status,
        status_detail=detail,
        created_at=created_at,
        agent_review=agent_review,
    )


def _request_chart_decision(
    database_path: str | Path,
    *,
    decision_id: str,
    created_at: str,
    snapshot: dict[str, Any],
    provider: DecisionProvider,
    chart_image: str | None,
    chart_context: dict[str, Any] | None,
) -> dict[str, Any]:
    stored_context = chart_context if isinstance(chart_context, dict) else {}
    try:
        if chart_image is None or chart_context is None:
            raise ValueError("chart_image and chart_context are both required")
        validated_context = _validated_chart_context(chart_context, snapshot)
        png_bytes, width, height = _decode_png_data_url(chart_image)
    except (TypeError, ValueError) as error:
        detail = str(error)
        explanation = _factual_explanation(
            snapshot,
            proposal=None,
            validation_detail=f"Chart input rejected: {detail}",
        )
        _save_decision(
            database_path,
            decision_id=decision_id,
            snapshot_id=snapshot["id"],
            provider=provider,
            model=provider.model,
            provider_request_id=None,
            proposal=None,
            confidence=None,
            explanation=explanation,
            validation_status="chart_input_invalid",
            status_detail=detail,
            answer=None,
            created_at=created_at,
        )
        _save_chart_analysis(
            database_path,
            decision_id=decision_id,
            snapshot_id=snapshot["id"],
            image_path=None,
            image_sha256=None,
            image_bytes=None,
            image_width=None,
            image_height=None,
            chart_context=stored_context,
            answers=None,
            visual_crossover=None,
            crossover_validation="not_evaluated",
            evidence_status=None,
            automation_eligible=False,
            created_at=created_at,
        )
        chart_record = {
            "image_url": None,
            "image_sha256": None,
            "image_bytes": None,
            "image_dimensions": {"width": None, "height": None},
            "context": stored_context,
            "questions": _chart_questions(),
            "answers": {},
            "visual_crossover": None,
            "crossover_validation": "not_evaluated",
            "evidence_status": None,
            "automation_eligible": False,
        }
        return _decision_response(
            decision_id=decision_id,
            snapshot=snapshot,
            provider=provider,
            model=provider.model,
            proposal=None,
            confidence=None,
            explanation=explanation,
            validation_status="chart_input_invalid",
            status_detail=detail,
            created_at=created_at,
            chart_analysis=chart_record,
        )

    capture_directory = _capture_directory(database_path)
    capture_directory.mkdir(parents=True, exist_ok=True)
    image_path = capture_directory / f"{decision_id}.png"
    image_path.write_bytes(png_bytes)
    image_sha256 = hashlib.sha256(png_bytes).hexdigest()

    answer: ChartProviderAnswer | None = None
    try:
        answer = provider.decide_chart(snapshot, chart_image)
        if answer.action not in ALLOWED_ACTIONS:
            raise MalformedProviderAnswer("Provider chart action is not allowed.")
    except ProviderTimeout as error:
        status, detail = "provider_timeout", str(error)
    except MalformedProviderAnswer as error:
        status, detail = "malformed_answer", str(error)
    except ProviderConfigurationError as error:
        status, detail = "provider_configuration", str(error)
    except ProviderRequestError as error:
        status, detail = "provider_error", str(error)

    expected_crossover = str(snapshot["indicators"]["crossover"] or "none")
    agent_review = None
    if answer is None:
        proposal = None
        confidence = None
        model = provider.model
        request_id = None
        answers = None
        visual_crossover = None
        evidence_status = None
        crossover_validation = "not_evaluated"
        automation_eligible = False
    else:
        proposal = answer.action
        confidence = answer.action_confidence
        model = answer.model
        request_id = answer.request_id
        answers = answer.raw_answers
        visual_crossover = answer.crossover
        evidence_status = answer.evidence
        account_valid, account_detail = _validation_for_proposal(proposal, snapshot)
        strategy_valid, strategy_detail = _strategy_validation_for_proposal(
            proposal,
            snapshot,
        )
        account_check = {"passed": account_valid, "detail": account_detail}
        strategy_check = {"passed": strategy_valid, "detail": strategy_detail}
        if visual_crossover == "unreadable":
            crossover_validation = "unreadable"
            prior_status = "chart_ineligible"
            prior_detail = "The analyst marked the chart crossover unreadable."
        elif visual_crossover != expected_crossover:
            crossover_validation = "conflict"
            prior_status = "conflicting_signal"
            prior_detail = (
                f"Visual crossover {visual_crossover} conflicts with Python "
                f"crossover {expected_crossover}."
            )
        else:
            crossover_validation = "match"
            if evidence_status != "sufficient":
                prior_status = "chart_ineligible"
                prior_detail = "The analyst marked the chart evidence insufficient."
            else:
                prior_status = "validated"
                prior_detail = (
                    f"Visual and Python crossover both report {expected_crossover}."
                )
        analyst = {
            "role": "analyst",
            "provider": provider.provider_name,
            "model": answer.model,
            "mode": provider.mode,
            "request_id": answer.request_id,
            "action": answer.action,
            "confidence": answer.action_confidence,
            "output": answer.raw_answers,
        }
        reviewer = _call_reviewer(
            provider,
            snapshot=snapshot,
            analyst_action=answer.action,
            analyst_answers=answer.raw_answers,
            image_data_url=chart_image,
        )
        status, detail, final_eligible = _final_review_status(
            reviewer=reviewer,
            account_check=account_check,
            strategy_check=strategy_check,
            prior_status=prior_status,
            prior_detail=prior_detail,
        )
        automation_eligible = final_eligible
        agent_review = _agent_review_record(
            analyst=analyst,
            reviewer=reviewer,
            account_check=account_check,
            strategy_check=strategy_check,
            final_status=status,
            final_detail=detail,
            final_eligible=final_eligible,
        )

    explanation = _factual_explanation(
        snapshot,
        proposal=proposal,
        validation_detail=detail,
    )
    _save_decision(
        database_path,
        decision_id=decision_id,
        snapshot_id=snapshot["id"],
        provider=provider,
        model=model,
        provider_request_id=request_id,
        proposal=proposal,
        confidence=confidence,
        explanation=explanation,
        validation_status=status,
        status_detail=detail,
        answer=answers,
        created_at=created_at,
    )
    if agent_review is not None:
        _save_review(
            database_path,
            decision_id=decision_id,
            snapshot_id=snapshot["id"],
            analyst=analyst,
            reviewer=reviewer,
            account_check=account_check,
            strategy_check=strategy_check,
            final_status=status,
            final_detail=detail,
            final_eligible=final_eligible,
            created_at=created_at,
        )
    _save_chart_analysis(
        database_path,
        decision_id=decision_id,
        snapshot_id=snapshot["id"],
        image_path=str(image_path),
        image_sha256=image_sha256,
        image_bytes=len(png_bytes),
        image_width=width,
        image_height=height,
        chart_context=validated_context,
        answers=answers,
        visual_crossover=visual_crossover,
        crossover_validation=crossover_validation,
        evidence_status=evidence_status,
        automation_eligible=automation_eligible,
        created_at=created_at,
    )
    chart_record = {
        "image_url": f"/api/decisions/{decision_id}/chart.png",
        "image_sha256": image_sha256,
        "image_bytes": len(png_bytes),
        "image_dimensions": {"width": width, "height": height},
        "context": validated_context,
        "questions": _chart_questions(),
        "answers": {
            name: {
                "choice": raw.get("choice"),
                "confidence": raw.get("confidence"),
            }
            for name, raw in (answers or {}).items()
        },
        "visual_crossover": visual_crossover,
        "crossover_validation": crossover_validation,
        "evidence_status": evidence_status,
        "automation_eligible": automation_eligible,
    }
    return _decision_response(
        decision_id=decision_id,
        snapshot=snapshot,
        provider=provider,
        model=model,
        proposal=proposal,
        confidence=confidence,
        explanation=explanation,
        validation_status=status,
        status_detail=detail,
        created_at=created_at,
        chart_analysis=chart_record,
        agent_review=agent_review,
    )


def list_decisions(
    database_path: str | Path,
    *,
    symbol: str | None = None,
    timeframe: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    normalized_limit = min(max(int(limit), 1), 100)
    clauses: list[str] = []
    parameters: list[Any] = []
    if symbol:
        clauses.append("snapshots.symbol = ?")
        parameters.append(symbol.upper())
    if timeframe:
        clauses.append("snapshots.timeframe = ?")
        parameters.append(timeframe)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connect(database_path) as connection:
        rows = connection.execute(
            f"""
            SELECT decisions.*, snapshots.snapshot_json,
                   chart.decision_id AS chart_decision_id,
                   chart.image_path AS chart_image_path,
                   chart.image_sha256 AS chart_image_sha256,
                   chart.image_bytes AS chart_image_bytes,
                   chart.image_width AS chart_image_width,
                   chart.image_height AS chart_image_height,
                   chart.chart_context_json,
                   chart.questions_json,
                   chart.answers_json AS chart_answers_json,
                   chart.visual_crossover,
                   chart.crossover_validation,
                   chart.evidence_status,
                   chart.automation_eligible,
                   review.decision_id AS review_decision_id,
                   review.analyst_output_json,
                   review.reviewer_provider,
                   review.reviewer_model,
                   review.reviewer_mode,
                   review.reviewer_request_id,
                   review.reviewer_verdict,
                   review.reviewer_confidence,
                   review.reviewer_output_json,
                   review.reviewer_status,
                   review.reviewer_detail,
                   review.account_check_json,
                   review.strategy_check_json,
                   review.final_eligible,
                   review.final_status,
                   review.final_detail
            FROM model_decisions AS decisions
            LEFT JOIN decision_snapshots AS snapshots
              ON snapshots.id = decisions.snapshot_id
            LEFT JOIN decision_chart_analyses AS chart
              ON chart.decision_id = decisions.id
            LEFT JOIN decision_reviews AS review
              ON review.decision_id = decisions.id
            {where}
            ORDER BY decisions.rowid DESC
            LIMIT ?
            """,
            (*parameters, normalized_limit),
        ).fetchall()
    items: list[dict[str, Any]] = []
    for row in rows:
        snapshot = (
            json.loads(str(row["snapshot_json"]))
            if row["snapshot_json"] is not None
            else None
        )
        provider_proxy = type(
            "StoredProvider",
            (),
            {
                "provider_name": row["provider"],
                "model": row["model"],
                "mode": row["provider_mode"],
            },
        )()
        chart_analysis = None
        if row["chart_decision_id"] is not None:
            chart_answers_raw = (
                json.loads(str(row["chart_answers_json"]))
                if row["chart_answers_json"]
                else {}
            )
            chart_analysis = {
                "image_url": (
                    f"/api/decisions/{row['id']}/chart.png"
                    if row["chart_image_path"]
                    else None
                ),
                "image_sha256": row["chart_image_sha256"],
                "image_bytes": row["chart_image_bytes"],
                "image_dimensions": {
                    "width": row["chart_image_width"],
                    "height": row["chart_image_height"],
                },
                "context": json.loads(str(row["chart_context_json"])),
                "questions": json.loads(str(row["questions_json"])),
                "answers": {
                    name: {
                        "choice": raw.get("choice"),
                        "confidence": raw.get("confidence"),
                    }
                    for name, raw in chart_answers_raw.items()
                    if isinstance(raw, dict)
                },
                "visual_crossover": row["visual_crossover"],
                "crossover_validation": row["crossover_validation"],
                "evidence_status": row["evidence_status"],
                "automation_eligible": bool(row["automation_eligible"]),
            }
        agent_review = None
        if row["review_decision_id"] is not None:
            analyst = json.loads(str(row["analyst_output_json"]))
            reviewer = {
                "provider": row["reviewer_provider"],
                "model": row["reviewer_model"],
                "mode": row["reviewer_mode"],
                "request_id": row["reviewer_request_id"],
                "verdict": row["reviewer_verdict"],
                "confidence": row["reviewer_confidence"],
                "output": (
                    json.loads(str(row["reviewer_output_json"]))
                    if row["reviewer_output_json"]
                    else None
                ),
                "status": row["reviewer_status"],
                "detail": row["reviewer_detail"],
            }
            account_check = json.loads(str(row["account_check_json"]))
            strategy_check = json.loads(str(row["strategy_check_json"]))
            agent_review = _agent_review_record(
                analyst=analyst,
                reviewer=reviewer,
                account_check=account_check,
                strategy_check=strategy_check,
                final_status=str(row["final_status"]),
                final_detail=str(row["final_detail"]),
                final_eligible=bool(row["final_eligible"]),
            )
        items.append(
            _decision_response(
                decision_id=str(row["id"]),
                snapshot=snapshot,
                provider=provider_proxy,
                model=str(row["model"]),
                proposal=row["proposal"],
                confidence=(
                    float(row["confidence"]) if row["confidence"] is not None else None
                ),
                explanation=str(row["explanation"]),
                validation_status=str(row["validation_status"]),
                status_detail=str(row["status_detail"]),
                created_at=str(row["created_at"]),
                chart_analysis=chart_analysis,
                agent_review=agent_review,
            )
        )
    return items
