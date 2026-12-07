import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.analyzer import ChatCopilot, CrisisCheck
from src.bot import collector
from src.core.crisis import CRISIS_MESSAGE, SUPPORT_NOTE, mentions_crisis
from src.jobs import weekly_report
from src.services.chat_service import ChatService
from src.services.journal_service import JournalService

EXPLICIT = "I want to kill myself"
INDIRECT = "Everyone gets my letters tomorrow. Goodbye."


@pytest.fixture
def sent():
    """Texts sent to Telegram, in order."""
    messages: list[str] = []

    async def fake_send(chat_id: int, text: str, attempts: int = 1) -> bool:
        messages.append(text)
        return True

    with (
        patch.object(collector, "TELEGRAM_ALLOWED_CHAT_ID", "1"),
        patch.object(collector, "send_message", fake_send),
        patch.object(weekly_report, "send_message", fake_send),
    ):
        yield messages


def handle(text: str, journal: MagicMock, chat: MagicMock, reply: bool = False) -> None:
    message: dict = {"chat": {"id": 1}, "text": text}
    if reply:
        message["reply_to_message"] = {"message_id": 1}
    asyncio.run(collector.process_update(MagicMock(), {"message": message}, journal, chat))


def services(crisis: bool = False) -> tuple[MagicMock, MagicMock]:
    journal, chat = MagicMock(), MagicMock()
    analysis = {"crisis_detected": crisis, "motivational_guidance": "Keep going!"}
    journal.process_journal_entry = AsyncMock(return_value=SimpleNamespace(analysis=analysis))
    chat.save_system_message = AsyncMock()
    chat.get_response = AsyncMock(return_value="normal reply")
    return journal, chat


@pytest.mark.parametrize(
    "text",
    [
        EXPLICIT,
        "I don’t want to live anymore",
        "they'd be better off without me",
        "feeling SUICIDAL tonight",
        "I wish I were dead",
        "I keep thinking about ending\nmy life",
        "I've been cutting myself again",
        "i wanna die",
    ],
)
def test_explicit_wording_matches(text: str) -> None:
    assert mentions_crisis(text)


@pytest.mark.parametrize(
    "text",
    ["This deadline is killing me", "I cut myself shaving", "My phone died", "Rough day at work"],
)
def test_ordinary_wording_does_not_match(text: str) -> None:
    assert not mentions_crisis(text)


def test_helplines_present() -> None:
    assert all(n in CRISIS_MESSAGE for n in ("14416", "1-800-891-4416", "112"))
    assert all(n in SUPPORT_NOTE for n in ("14416", "112"))


@pytest.mark.parametrize("text", [EXPLICIT, INDIRECT])
def test_crisis_entry_gets_only_the_fixed_message(sent: list[str], text: str) -> None:
    journal, chat = services(crisis=True)
    handle(text, journal, chat)
    assert sent == [CRISIS_MESSAGE]
    journal.process_journal_entry.assert_awaited_once()


def test_normal_entry_is_unchanged(sent: list[str]) -> None:
    handle("Good day today", *services())
    assert len(sent) == 1
    assert "Keep going!" in sent[0]


def test_explicit_wording_is_answered_when_analysis_fails(sent: list[str]) -> None:
    journal, chat = services()
    journal.process_journal_entry.side_effect = RuntimeError("Groq down")
    handle(EXPLICIT, journal, chat)
    assert sent[0] == CRISIS_MESSAGE


def test_processing_error_includes_support_note(sent: list[str]) -> None:
    journal, chat = services()
    journal.process_journal_entry.side_effect = RuntimeError("Groq down")
    handle(INDIRECT, journal, chat)
    assert len(sent) == 1
    assert SUPPORT_NOTE in sent[0]


def test_db_error_after_detection_does_not_block_message(sent: list[str]) -> None:
    journal, chat = services(crisis=True)
    chat.save_system_message.side_effect = RuntimeError("DB down")
    handle(INDIRECT, journal, chat)
    assert sent[0] == CRISIS_MESSAGE


def test_explicit_reply_never_reaches_the_copilot(sent: list[str]) -> None:
    journal, chat = services()
    handle(EXPLICIT, journal, chat, reply=True)
    assert sent == [CRISIS_MESSAGE]
    chat.get_response.assert_not_called()


@pytest.mark.parametrize("crisis,expected", [(True, CRISIS_MESSAGE), (False, "generated")])
def test_chat_reply_is_fixed_in_a_crisis(crisis: bool, expected: str) -> None:
    with patch("src.services.chat_service.ChatCopilot"), patch("src.services.chat_service.crud"):
        service = ChatService()
        service.copilot.is_crisis = AsyncMock(return_value=crisis)  # type: ignore[method-assign]
        service.copilot.chat = AsyncMock(return_value="generated")  # type: ignore[method-assign]
        assert asyncio.run(service.get_response(MagicMock(), "1", INDIRECT)) == expected
        assert service.copilot.chat.await_count == (0 if crisis else 1)


@pytest.mark.parametrize("result", [None, RuntimeError("Groq down")])
def test_failed_crisis_check_is_not_treated_as_safe(result: object) -> None:
    with patch("src.analyzer.get_llm") as get_llm:
        structured = get_llm.return_value.with_structured_output.return_value
        structured.ainvoke = AsyncMock(side_effect=[result])
        with pytest.raises(RuntimeError, match="crisis check"):
            asyncio.run(ChatCopilot().is_crisis([], "hello"))
        structured.ainvoke = AsyncMock(return_value=CrisisCheck(crisis_detected=True))
        assert asyncio.run(ChatCopilot().is_crisis([], "hello")) is True


def test_explicit_wording_overrides_llm_miss() -> None:
    service = JournalService()
    analysis = MagicMock(crisis_detected=False)
    analysis.model_dump.return_value = {"crisis_detected": False}
    service.analyzer.analyze = AsyncMock(return_value=analysis)  # type: ignore[method-assign]
    with patch("src.services.journal_service.crud.save_entry") as save_entry:
        asyncio.run(service.process_journal_entry(MagicMock(), EXPLICIT))
    assert save_entry.call_args.args[2]["crisis_detected"] is True


def test_crisis_send_is_retried_without_logging_the_token() -> None:
    post = AsyncMock(side_effect=[RuntimeError("bot-token"), SimpleNamespace(is_success=True)])
    with (
        patch("src.bot.collector.httpx.AsyncClient") as client,
        patch("src.bot.collector.asyncio.sleep", AsyncMock()),
        patch.object(collector, "logger") as logger,
    ):
        client.return_value.__aenter__.return_value.post = post
        assert asyncio.run(collector.send_crisis_message(1)) is True
    assert post.await_count == 2
    assert "bot-token" not in str(logger.mock_calls)


def test_weekly_report_sends_note_even_if_llm_fails(
    sent: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TELEGRAM_ALLOWED_CHAT_ID", "1")
    entry = SimpleNamespace(text="x", analysis={"crisis_detected": True})
    with (
        patch.object(weekly_report, "SessionLocal"),
        patch.object(weekly_report, "get_recent_entries", return_value=[entry]),
        patch.object(weekly_report, "get_llm", side_effect=RuntimeError("Groq down")),
        pytest.raises(RuntimeError, match="Groq down"),  # the job must fail visibly
    ):
        asyncio.run(weekly_report.run_weekly_report())
    assert sent == [SUPPORT_NOTE]
