"""Typed, read-only workstation questions grounded in current persisted facts."""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from live_market import source_label, test_data_enabled
from market_candles import form_one_minute_candles, parse_utc, utc_text
from market_indicators import calculate_moving_averages, validate_sma_windows
from market_timeframes import derive_timeframe_candles
from paper_trading import get_paper_account_read_only
from voice_session import VoiceDecisionNotFound, get_voice_decision_summary


OPENAI_RESPONSES_URL = "https://api.openai.com/v1/responses"
DEFAULT_CHAT_MODEL = "gpt-6.1-terra"
MAX_QUESTION_CHARACTERS = 1_000
MAX_HISTORY_ITEMS = 8
MAX_HISTORY_CHARACTERS = 2_000
MAX_RECENT_CANDLES = 12
MAX_RECENT_RECORDS = 5


class ChatConfigurationError(RuntimeError):
    """The selected chatbot provider is not safely configured."""


class ChatProviderError(RuntimeError):
    """The chatbot provider failed or returned an unusable response."""


class ChatProviderTimeout(ChatProviderError):
    """The chatbot provider exceeded its configured timeout."""


def _read_only_connection(database_path: str | Path) -> sqlite3.Connection:
    path = Path(database_path).expanduser().resolve()
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _normalized_question(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Question must be text.")
    question = " ".join(value.split())
    if not question:
        raise ValueError("Enter a question for the workstation assistant.")
    if len(question) > MAX_QUESTION_CHARACTERS:
        raise ValueError(
            f"Question must be {MAX_QUESTION_CHARACTERS} characters or fewer."
        )
    return question


def _normalized_history(value: Any) -> list[dict[str, str]]:
    if value in (None, ""):
        return []
    if not isinstance(value, list):
        raise ValueError("Chat history must be a list.")
    if len(value) > MAX_HISTORY_ITEMS:
        raise ValueError(f"Chat history may contain at most {MAX_HISTORY_ITEMS} messages.")
    normalized: list[dict[str, str]] = []
    for entry in value:
        if not isinstance(entry, dict) or entry.get("role") not in {"user", "assistant"}:
            raise ValueError("Each chat-history item needs a user or assistant role.")
        text = entry.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Each chat-history item needs non-empty text.")
        text = " ".join(text.split())
        if len(text) > MAX_HISTORY_CHARACTERS:
            raise ValueError(
                f"Chat-history messages must be {MAX_HISTORY_CHARACTERS} characters or fewer."
            )
        normalized.append({"role": str(entry["role"]), "text": text})
    return normalized


def _current_observations(database_path: str | Path) -> list[dict[str, Any]]:
    with _read_only_connection(database_path) as connection:
        rows = connection.execute(
            "SELECT * FROM current_market_observations ORDER BY id"
        ).fetchall()
    return [dict(row) for row in rows]


def _market_context(
    database_path: str | Path,
    *,
    symbol: str,
    timeframe: str,
    short_window: int,
    long_window: int,
    as_of: datetime,
    market_mode: str,
) -> dict[str, Any]:
    observations = _current_observations(database_path)
    include_test_data = test_data_enabled(market_mode)
    visible = [
        row
        for row in observations
        if str(row.get("ticker", "")).upper() == symbol
        and row.get("source_time_utc")
        and (include_test_data or not row.get("is_test_data"))
        and parse_utc(str(row["source_time_utc"])) <= as_of
        and parse_utc(str(row["backend_receipt_time"])) <= as_of
    ]
    formed = form_one_minute_candles(visible, ticker=symbol, as_of=as_of)
    minutes = [
        {**item.candle, "available_at": item.candle["timestamp"]} for item in formed
    ]
    candles = derive_timeframe_candles(minutes, timeframe=timeframe, as_of=as_of)
    averages = calculate_moving_averages(
        candles,
        short_window=short_window,
        long_window=long_window,
    ).as_dict()
    recent = [item.as_dict() for item in candles[-MAX_RECENT_CANDLES:]]
    completed = [item for item in recent if item.get("complete")]
    completed_points = [point for point in averages["points"] if point["complete"]]
    crossovers = [point for point in completed_points if point.get("signal")]
    forming = next((item for item in reversed(recent) if not item.get("complete")), None)
    return {
        "source": source_label(visible, market_mode),
        "as_of": utc_text(as_of),
        "observation_count": len(visible),
        "recent_candles": recent,
        "latest_completed_candle": completed[-1] if completed else None,
        "latest_forming_candle": forming,
        "indicators": {
            "short_window": short_window,
            "long_window": long_window,
            "latest_completed": completed_points[-1] if completed_points else None,
            "last_confirmed_crossover": crossovers[-1] if crossovers else None,
            "unfinished_candle_policy": (
                "SMA values and crossover signals use completed candles only. "
                "A forming candle is shown separately and cannot confirm a signal."
            ),
        },
    }


def _paper_context(database_path: str | Path, *, symbol: str) -> dict[str, Any]:
    try:
        account = get_paper_account_read_only(database_path, symbol=symbol)
    except RuntimeError:
        return {
            "status": "unavailable",
            "reason": "The simulated paper account has not been initialized.",
        }
    orders = account.get("orders", [])[:MAX_RECENT_RECORDS]
    fills = [order["fill"] for order in orders if order.get("fill")]
    pnl_history = account.get("pnl_history", [])[-MAX_RECENT_RECORDS:]
    return {
        "status": "available",
        "label": "SIMULATED PAPER ACCOUNT",
        "cash_balance": account.get("cash_balance"),
        "shares_held": account.get("shares_held"),
        "positions": account.get("positions", []),
        "order_count": len(account.get("orders", [])),
        "fill_count": sum(1 for order in account.get("orders", []) if order.get("fill")),
        "recent_orders": orders,
        "recent_fills": fills,
        "current_profit_and_loss": account.get("current_pnl"),
        "recent_profit_and_loss": pnl_history,
        "execution_assumptions": account.get("fill_rule"),
        "fees": account.get("fees"),
    }


def build_chat_context(
    database_path: str | Path,
    *,
    symbol: str,
    timeframe: str,
    short_window: int,
    long_window: int,
    market_mode: str,
    decision_id: str | None = None,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    """Assemble bounded market/account facts using query-only SQLite reads."""
    normalized_symbol = str(symbol or "").strip().upper()
    normalized_timeframe = str(timeframe or "").strip()
    if not normalized_symbol:
        raise ValueError("Symbol is required.")
    if normalized_timeframe not in {"1m", "5m", "15m", "1h", "1d"}:
        raise ValueError("Timeframe must be 1m, 5m, 15m, 1h, or 1d.")
    validate_sma_windows(short_window, long_window)
    displayed_at = as_of or datetime.now(timezone.utc)
    selected_decision = None
    normalized_decision_id = str(decision_id or "").strip()
    if normalized_decision_id:
        selected_decision = get_voice_decision_summary(
            database_path, normalized_decision_id
        )
    return {
        "read_only": True,
        "symbol": normalized_symbol,
        "timeframe": normalized_timeframe,
        "market": _market_context(
            database_path,
            symbol=normalized_symbol,
            timeframe=normalized_timeframe,
            short_window=short_window,
            long_window=long_window,
            as_of=displayed_at,
            market_mode=market_mode,
        ),
        "simulated_account": _paper_context(database_path, symbol=normalized_symbol),
        "selected_decision": selected_decision,
    }


def _instructions(context: dict[str, Any]) -> str:
    record = json.dumps(context, sort_keys=True, separators=(",", ":"))
    return (
        "You are the typed, read-only assistant inside a simulated trading workstation. "
        "Answer only from the bounded workstation facts below. Clearly distinguish a "
        "forming candle from completed candles, and never claim an SMA crossover unless "
        "the context records one. Explain simulated account orders, fills, cash, positions, "
        "and P&L accurately. If a fact is missing, say it is unavailable instead of guessing. "
        "You cannot place, modify, or cancel even a simulated order; tell the user that the "
        "chat is read-only if asked to trade. Do not recommend or imply a real trade. Keep "
        "answers concise and name the market-data source when relevant. Workstation facts: "
        + record
    )


def _safe_http_error_detail(error: urllib.error.HTTPError) -> str | None:
    try:
        payload = json.loads(error.read(8 * 1024).decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    provider_error = payload.get("error") if isinstance(payload, dict) else None
    message = provider_error.get("message") if isinstance(provider_error, dict) else None
    if not isinstance(message, str):
        return None
    normalized = " ".join(message.split())
    if not normalized or "bearer " in normalized.lower():
        return None
    return normalized[:300]


def _output_text(payload: dict[str, Any]) -> str:
    direct = payload.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    pieces: list[str] = []
    for output in payload.get("output", []):
        if not isinstance(output, dict):
            continue
        for content in output.get("content", []):
            if (
                isinstance(content, dict)
                and content.get("type") == "output_text"
                and isinstance(content.get("text"), str)
            ):
                pieces.append(content["text"])
    answer = "\n".join(piece.strip() for piece in pieces if piece.strip())
    if not answer:
        raise ChatProviderError("OpenAI returned no usable text answer.")
    return answer


class OpenAIChatProvider:
    provider_name = "OpenAI Responses API"
    mode = "live"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
        opener: Callable[..., Any] | None = None,
    ):
        self.api_key = os.environ.get("OPENAI_API_KEY", "") if api_key is None else api_key
        self.model = model or os.environ.get("OPENAI_CHAT_MODEL", DEFAULT_CHAT_MODEL)
        self.timeout_seconds = float(
            timeout_seconds
            if timeout_seconds is not None
            else os.environ.get("OPENAI_CHAT_TIMEOUT_SECONDS", "30")
        )
        self.opener = opener or urllib.request.urlopen

    @property
    def configured(self) -> bool:
        return bool(self.api_key.strip())

    def answer(
        self,
        *,
        question: str,
        history: list[dict[str, str]],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        if not self.configured:
            raise ChatConfigurationError(
                "OPENAI_API_KEY is missing from the backend environment."
            )
        input_messages = [
            {"role": item["role"], "content": item["text"]} for item in history
        ]
        input_messages.append({"role": "user", "content": question})
        body = {
            "model": self.model,
            "store": False,
            "instructions": _instructions(context),
            "input": input_messages,
            "max_output_tokens": 800,
        }
        request = urllib.request.Request(
            OPENAI_RESPONSES_URL,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with self.opener(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = _safe_http_error_detail(error)
            raise ChatProviderError(
                f"OpenAI Responses returned HTTP {error.code}"
                + (f": {detail}" if detail else ".")
            ) from error
        except (TimeoutError, socket.timeout) as error:
            raise ChatProviderTimeout("OpenAI Responses timed out.") from error
        except urllib.error.URLError as error:
            if isinstance(error.reason, (TimeoutError, socket.timeout)):
                raise ChatProviderTimeout("OpenAI Responses timed out.") from error
            raise ChatProviderError("OpenAI Responses could not be reached.") from error
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ChatProviderError("OpenAI returned malformed JSON.") from error
        if not isinstance(payload, dict):
            raise ChatProviderError("OpenAI returned an invalid response body.")
        return {
            "answer": _output_text(payload),
            "provider_request_id": payload.get("id"),
            "model": str(payload.get("model") or self.model),
        }


class ControlledChatProvider:
    provider_name = "Controlled read-only chat provider"
    mode = "controlled-test"
    model = "controlled-chat-v1"

    def __init__(self, failure: str | None = None):
        self.failure = failure

    def answer(
        self,
        *,
        question: str,
        history: list[dict[str, str]],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        del question, history
        if self.failure == "timeout":
            raise ChatProviderTimeout("Controlled chat timeout.")
        if self.failure == "malformed":
            raise ChatProviderError("Controlled chat returned no usable text answer.")
        market = context["market"]
        indicator = market["indicators"]["latest_completed"] or {}
        latest = market["latest_completed_candle"] or {}
        crossover = market["indicators"]["last_confirmed_crossover"]
        account = context["simulated_account"]
        pnl = account.get("current_profit_and_loss") or {}
        answer = (
            f"{context['symbol']} latest completed close: "
            f"{latest.get('candle', {}).get('close', 'unavailable')} from {market['source']}. "
            f"SMA({market['indicators']['short_window']}): "
            f"{indicator.get('short', 'unavailable')}; "
            f"SMA({market['indicators']['long_window']}): "
            f"{indicator.get('long', 'unavailable')}. "
            f"Last confirmed crossover: "
            f"{crossover.get('signal') if crossover else 'none available'}. "
            f"The simulated account has ${float(account.get('cash_balance', 0)):,.2f} cash, "
            f"{account.get('shares_held', 0)} {context['symbol']} shares, "
            f"{account.get('order_count', 0)} orders, {account.get('fill_count', 0)} fills, "
            f"${float(pnl.get('realized_pnl', 0) or 0):,.2f} realized P&L, and "
            f"${float(pnl.get('unrealized_pnl', 0) or 0):,.2f} unrealized P&L. "
            "This chat is read-only; no order was created."
        )
        return {
            "answer": answer,
            "provider_request_id": "controlled-chat-response",
            "model": self.model,
        }


def selected_chat_provider() -> OpenAIChatProvider | ControlledChatProvider:
    mode = os.environ.get("CHAT_PROVIDER_MODE", "openai").strip().lower()
    if mode == "openai":
        return OpenAIChatProvider()
    if mode == "controlled-test":
        if os.environ.get("SMOKE_TEST_MODE", "").strip() != "1":
            raise ChatConfigurationError(
                "Controlled chat is available only in disposable SmokeTest mode."
            )
        return ControlledChatProvider()
    raise ChatConfigurationError("CHAT_PROVIDER_MODE must be openai or controlled-test.")


def chat_configuration() -> dict[str, Any]:
    try:
        provider = selected_chat_provider()
    except ChatConfigurationError as error:
        return {"configured": False, "detail": str(error), "read_only": True}
    configured = not isinstance(provider, OpenAIChatProvider) or provider.configured
    return {
        "configured": configured,
        "provider": provider.provider_name,
        "model": provider.model,
        "mode": provider.mode,
        "read_only": True,
    }


def answer_chat_question(
    database_path: str | Path,
    *,
    question: Any,
    history: Any,
    symbol: str,
    timeframe: str,
    short_window: int,
    long_window: int,
    market_mode: str,
    decision_id: str | None = None,
    provider: OpenAIChatProvider | ControlledChatProvider | None = None,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    normalized_question = _normalized_question(question)
    normalized_history = _normalized_history(history)
    context = build_chat_context(
        database_path,
        symbol=symbol,
        timeframe=timeframe,
        short_window=short_window,
        long_window=long_window,
        market_mode=market_mode,
        decision_id=decision_id,
        as_of=as_of,
    )
    selected = provider or selected_chat_provider()
    response = selected.answer(
        question=normalized_question,
        history=normalized_history,
        context=context,
    )
    account = context["simulated_account"]
    indicators = context["market"]["indicators"]
    return {
        "answer": response["answer"],
        "provider": selected.provider_name,
        "model": response.get("model") or selected.model,
        "provider_mode": selected.mode,
        "provider_request_id": response.get("provider_request_id"),
        "read_only": True,
        "grounding": {
            "symbol": context["symbol"],
            "timeframe": context["timeframe"],
            "source": context["market"]["source"],
            "latest_completed_candle": context["market"]["latest_completed_candle"],
            "latest_forming_candle": context["market"]["latest_forming_candle"],
            "short_window": indicators["short_window"],
            "long_window": indicators["long_window"],
            "latest_indicators": indicators["latest_completed"],
            "last_confirmed_crossover": indicators["last_confirmed_crossover"],
            "simulated_account": {
                "status": account.get("status"),
                "cash_balance": account.get("cash_balance"),
                "shares_held": account.get("shares_held"),
                "order_count": account.get("order_count"),
                "fill_count": account.get("fill_count"),
                "current_profit_and_loss": account.get("current_profit_and_loss"),
            },
            "selected_decision_id": (
                context["selected_decision"].get("decision_id")
                if context["selected_decision"]
                else None
            ),
        },
    }


__all__ = [
    "ChatConfigurationError",
    "ChatProviderError",
    "ChatProviderTimeout",
    "ControlledChatProvider",
    "OpenAIChatProvider",
    "VoiceDecisionNotFound",
    "answer_chat_question",
    "build_chat_context",
    "chat_configuration",
]
