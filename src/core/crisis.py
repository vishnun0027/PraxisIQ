"""Fixed crisis replies and a phrase check that works without the LLM.

The texts are deliberately not generated. Numbers checked 2026-12-06:
Tele MANAS (Ministry of Health, 24x7) and 112 (Ministry of Home Affairs).
"""

import re

CRISIS_MESSAGE = (
    "I'm really sorry you're going through this. You don't have to face it alone, "
    "and you deserve support from a real person right now.\n\n"
    "📞 Tele MANAS (India, free, 24x7): 14416 or 1-800-891-4416\n"
    "🚨 In immediate danger: call 112 or go to the nearest hospital emergency department\n"
    "🌍 Outside India: https://findahelpline.com\n\n"
    "If you can, reach out to someone you trust and ask them to stay with you. "
    "If there is anything nearby you might use to hurt yourself, please move away from it.\n\n"
    "I'm an automated journal, not a crisis service, and nobody is monitoring this chat."
)

SUPPORT_NOTE = (
    "If you're struggling or thinking about hurting yourself, please call Tele MANAS on "
    "14416 (India, free, 24x7), or 112 in an emergency. Outside India: https://findahelpline.com"
)

# Errs towards showing help: "I'm not suicidal" also matches, which is acceptable.
# Indirect wording and other languages are left to the LLM check.
_CRISIS_PHRASES = re.compile(
    r"\bsuicid(?:e|al)\b"
    r"|\bkill(?:ing)? myself\b"
    r"|\b(?:end|ending|take|taking) my (?:own )?life\b"
    r"|\bend(?:ing)? it all\b"
    r"|\b(?:want|wanna|wish|ready|going) (?:to )?die\b"
    r"|\bwish i (?:was|were) dead\b"
    r"|\bbetter off (?:dead|without me)\b"
    r"|\b(?:don't|dont|do not) (?:want to|wanna) (?:live|be alive|exist|wake up)\b"
    r"|\bself[- ]?harm(?:ing|ed)?\b"
    r"|\b(?:hurt|hurting|harm|harming|cutting) myself\b",
    re.IGNORECASE,
)


def mentions_crisis(text: str) -> bool:
    """True if the text contains explicit suicide or self-harm wording."""
    normalized = " ".join(text.replace("’", "'").split())
    return _CRISIS_PHRASES.search(normalized) is not None
