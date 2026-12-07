import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from src.jobs import ai_check


@pytest.mark.parametrize(
    "journal,chat,expected",
    [
        ([True], [True], 0),
        ([RuntimeError("model retired")] * 2, [], 1),
        ([True, True], [False, False], 1),
        ([RuntimeError("blip"), True], [True], 0),
    ],
)
def test_ai_check(journal: list, chat: list, expected: int) -> None:
    results = [
        r if isinstance(r, Exception) else SimpleNamespace(crisis_detected=r) for r in journal
    ]
    with (
        patch.object(ai_check, "JournalAnalyzer") as analyzer,
        patch.object(ai_check, "ChatCopilot") as copilot,
        patch.object(ai_check, "get_embedding", return_value=[0.1] * 384),
    ):
        analyzer.return_value.analyze = AsyncMock(side_effect=results)
        copilot.return_value.is_crisis = AsyncMock(side_effect=chat)
        assert asyncio.run(ai_check.main(wait=0)) == expected
