"""Verify typed chat grounding, failures, and query-only paper state."""

import hashlib
import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from chat_assistant import (
    ChatProviderError,
    ChatProviderTimeout,
    ControlledChatProvider,
    OpenAIChatProvider,
    answer_chat_question,
)
from decision_api import ControlledDecisionProvider, create_snapshot, request_decision
from market_db import ObservationRecorder
from paper_trading import (
    execute_paper_action,
    get_paper_account_read_only,
    initialize_paper_account,
    process_market_observation,
)


UTC = timezone.utc


def utc_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CapturingProvider(ControlledChatProvider):
    def __init__(self):
        super().__init__()
        self.context = None
        self.question = None
        self.history = None

    def answer(self, *, question, history, context):
        self.context = context
        self.question = question
        self.history = history
        return super().answer(question=question, history=history, context=context)


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def read(self):
        return json.dumps(
            {
                "id": "resp_chat_verification",
                "model": "gpt-6.1-terra",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "Grounded read-only provider answer.",
                            }
                        ],
                    }
                ],
            }
        ).encode("utf-8")


def record(
    recorder: ObservationRecorder,
    *,
    timestamp: str,
    price: float,
    volume: int,
) -> int:
    return recorder.record(
        {
            "id": "AAPL",
            "time": timestamp,
            "price": price,
            "day_volume": volume,
            "test_data_label": "READ-ONLY CHAT VERIFICATION",
        },
        backend_receipt_time=timestamp,
        source_time_utc=timestamp,
        source_time_unit="ISO-8601 UTC timestamp",
        is_test_data=True,
    ).observation_id


def seed(database: Path) -> str:
    initialize_paper_account(database, starting_cash="1000.00")
    start = datetime(2026, 11, 9, 14, 30, tzinfo=UTC)
    prices = [100, 101, 103, 99, 105, 110, 108, 112]
    ids = []
    with ObservationRecorder(database) as recorder:
        for index, price in enumerate(prices):
            ids.append(
                record(
                    recorder,
                    timestamp=utc_text(start + timedelta(minutes=index)),
                    price=price,
                    volume=1_000 + index * 10,
                )
            )
    process_market_observation(database, observation_id=ids[0])
    execute_paper_action(
        database,
        request_id="chat-buy",
        action="buy",
        symbol="AAPL",
        quantity=1,
    )
    process_market_observation(database, observation_id=ids[1])
    execute_paper_action(
        database,
        request_id="chat-sell",
        action="sell",
        symbol="AAPL",
        quantity=1,
    )
    process_market_observation(database, observation_id=ids[2])
    snapshot = create_snapshot(
        database,
        symbol="AAPL",
        timeframe="1m",
        decision_time="2026-11-09T14:38:00Z",
        short_window=2,
        long_window=3,
        order_size=1,
    )
    assert snapshot["eligibility"]["status"] == "eligible"
    decision = request_decision(
        database,
        snapshot_id=snapshot["id"],
        provider=ControlledDecisionProvider("buy"),
    )
    return decision["id"]


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="assignment4-chat-") as temporary:
        database = Path(temporary) / "chat.db"
        decision_id = seed(database)
        account_before = get_paper_account_read_only(database, symbol="AAPL")
        digest_before = digest(database)
        provider = CapturingProvider()
        response = answer_chat_question(
            database,
            question="Summarize the account and SMA signal.",
            history=[{"role": "user", "text": "Use only saved workstation facts."}],
            symbol="AAPL",
            timeframe="1m",
            short_window=2,
            long_window=3,
            market_mode="recorded-test",
            decision_id=decision_id,
            provider=provider,
            as_of=datetime(2026, 11, 9, 14, 38, tzinfo=UTC),
        )
        assert response["read_only"] is True
        assert response["provider_mode"] == "controlled-test"
        assert response["grounding"]["source"] == "Recorded test input"
        assert response["grounding"]["selected_decision_id"] == decision_id
        assert response["grounding"]["simulated_account"]["order_count"] == 2
        assert response["grounding"]["simulated_account"]["fill_count"] == 2
        assert "$1,002.00 cash" in response["answer"]
        assert "2 fills" in response["answer"]
        assert "$2.00 realized P&L" in response["answer"]
        assert "no order was created" in response["answer"]
        assert provider.context["selected_decision"]["decision_id"] == decision_id
        assert provider.context["market"]["latest_completed_candle"]["complete"] is True
        assert provider.context["market"]["latest_forming_candle"] is None
        assert provider.context["market"]["indicators"]["latest_completed"]["short"] is not None
        assert provider.history == [
            {"role": "user", "text": "Use only saved workstation facts."}
        ]

        provider_request = {}

        def fake_open(request, *, timeout):
            provider_request["url"] = request.full_url
            provider_request["authorization"] = request.get_header("Authorization")
            provider_request["timeout"] = timeout
            provider_request["body"] = json.loads(request.data.decode("utf-8"))
            return FakeResponse()

        openai_response = answer_chat_question(
            database,
            question="What is the current simulated account?",
            history=[],
            symbol="AAPL",
            timeframe="1m",
            short_window=2,
            long_window=3,
            market_mode="recorded-test",
            decision_id=decision_id,
            provider=OpenAIChatProvider(
                api_key="verification-key",
                model="gpt-6.1-terra",
                timeout_seconds=4,
                opener=fake_open,
            ),
            as_of=datetime(2026, 11, 9, 14, 38, tzinfo=UTC),
        )
        assert openai_response["answer"] == "Grounded read-only provider answer."
        assert openai_response["provider_request_id"] == "resp_chat_verification"
        assert provider_request["url"].endswith("/v1/responses")
        assert provider_request["authorization"] == "Bearer verification-key"
        assert provider_request["timeout"] == 4
        assert provider_request["body"]["store"] is False
        assert provider_request["body"]["input"][-1] == {
            "role": "user",
            "content": "What is the current simulated account?",
        }
        assert "verification-key" not in json.dumps(provider_request["body"])
        assert "You cannot place, modify, or cancel" in provider_request["body"]["instructions"]

        account_after = get_paper_account_read_only(database, symbol="AAPL")
        assert account_after == account_before
        assert digest(database) == digest_before

        try:
            answer_chat_question(
                database,
                question="Will this time out?",
                history=[],
                symbol="AAPL",
                timeframe="1m",
                short_window=2,
                long_window=3,
                market_mode="recorded-test",
                provider=ControlledChatProvider("timeout"),
                as_of=datetime(2026, 11, 9, 14, 38, tzinfo=UTC),
            )
        except ChatProviderTimeout as error:
            assert "timeout" in str(error).lower()
        else:
            raise AssertionError("controlled timeout should be visible")

        try:
            answer_chat_question(
                database,
                question="Will this be malformed?",
                history=[],
                symbol="AAPL",
                timeframe="1m",
                short_window=2,
                long_window=3,
                market_mode="recorded-test",
                provider=ControlledChatProvider("malformed"),
                as_of=datetime(2026, 11, 9, 14, 38, tzinfo=UTC),
            )
        except ChatProviderError as error:
            assert "usable text" in str(error)
        else:
            raise AssertionError("controlled malformed output should be visible")

        try:
            answer_chat_question(
                database,
                question=" ",
                history=[],
                symbol="AAPL",
                timeframe="1m",
                short_window=2,
                long_window=3,
                market_mode="recorded-test",
                provider=provider,
            )
        except ValueError as error:
            assert "Enter a question" in str(error)
        else:
            raise AssertionError("blank questions should be rejected")

        print(
            json.dumps(
                {
                    "event": "chat_assistant_verification_passed",
                    "source": response["grounding"]["source"],
                    "orders": response["grounding"]["simulated_account"]["order_count"],
                    "fills": response["grounding"]["simulated_account"]["fill_count"],
                    "database_unchanged": True,
                    "responses_boundary_checked": True,
                    "failures_checked": ["timeout", "malformed", "blank question"],
                },
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    run()
