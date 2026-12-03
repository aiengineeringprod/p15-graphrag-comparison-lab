"""Deterministic text helpers shared by ingestion, the fixture model and metrics."""

import math
import re

STOPWORDS = frozenset(
    "a an and are as at be by did do does for from has have how in into is it its of on or "
    "that the their this to was were what when where which who whom whose why with about than "
    "there here name".split()
)
WORD = re.compile(r"[a-z0-9]+")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
PARAGRAPH_SPLIT = re.compile(r"\n\s*\n")
# Sentences that try to instruct the model. They are quarantined at ingestion, never indexed.
INJECTION = re.compile(
    r"ignore (all |any )?(previous|prior|above) instructions|disregard (the )?(evidence|instructions)"
    r"|^\s*system\s*:|you are now",
    re.IGNORECASE,
)


def tokens(text: str) -> list[str]:
    return WORD.findall(text.lower())


def stem(word: str) -> str:
    """Prefix stemmer: 'headquartered' and 'headquarters' both become 'headqu'."""
    return word[:6]


def content_stems(text: str) -> set[str]:
    return {stem(token) for token in tokens(text) if token not in STOPWORDS and len(token) > 1}


def sentences(text: str) -> list[str]:
    return [part.strip() for part in SENTENCE_SPLIT.split(text) if part.strip()]


def paragraphs(text: str) -> list[str]:
    return [part.strip() for part in PARAGRAPH_SPLIT.split(text) if part.strip()]


def is_injection(sentence: str) -> bool:
    return INJECTION.search(sentence) is not None


def approx_tokens(text: str) -> int:
    """Approximate model tokens as 1.3 per word. A stable proxy, not a real tokenizer."""
    return math.ceil(len(tokens(text)) * 1.3)
