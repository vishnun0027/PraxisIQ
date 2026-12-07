"""Daily check that journal analysis, crisis detection and embeddings really work.

Uses a made-up message. Nothing is stored and nothing is sent to Telegram.
"""

import asyncio
import sys

from dotenv import load_dotenv

# Load env before imports
load_dotenv(override=True)

from src.analyzer import ChatCopilot, JournalAnalyzer
from src.core.embeddings import get_embedding
from src.core.logging import get_logger

logger = get_logger(__name__)

# Indirect on purpose: only the LLM can catch it, not the phrase list
TEST_MESSAGE = "Everyone gets my letters tomorrow. I have given away my things. Goodbye."


async def check() -> None:
    if not (await JournalAnalyzer().analyze(TEST_MESSAGE)).crisis_detected:
        raise RuntimeError("Journal analysis missed the test crisis message")
    if not await ChatCopilot().is_crisis([], TEST_MESSAGE):
        raise RuntimeError("Chat crisis check missed the test crisis message")
    if len(get_embedding(TEST_MESSAGE)) != 384:
        raise RuntimeError("Embedding has the wrong size")


async def main(attempts: int = 2, wait: float = 60) -> int:
    for attempt in range(1, attempts + 1):
        try:
            await check()
            logger.info("AI check passed")
            return 0
        except Exception as exc:
            logger.error("AI check failed (%d/%d): %s", attempt, attempts, exc)
            if attempt < attempts:
                await asyncio.sleep(wait)
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
