"""Deterministic entity linking and relation extraction (gazetteer plus predicate lexicon).

A production GraphRAG pipeline would call an LLM for extraction. The fixture uses a fixed
lexicon, so graph construction is reproducible offline and every edge is traceable to a sentence.
"""

import re
from dataclasses import dataclass

from .dataset import Dataset

# Surface predicate -> edge label. Subject is the nearest entity to the left, object the nearest to the right.
RELATIONS: dict[str, str] = {
    "supplies": "SUPPLIES",
    "acquired": "ACQUIRED",
    "licenses": "LICENSES",
    "is a subsidiary of": "SUBSIDIARY_OF",
    "is led by": "LED_BY",
    "is headquartered in": "HEADQUARTERED_IN",
    "is the chief financial officer of": "CFO_OF",
    "is the chief executive of": "CEO_OF",
    "owns": "OWNS",
}
# Question words that activate a predicate. A question that names a relation walks only those edges,
# which keeps the multi-hop path on-topic. A question with no cue walks every edge.
RELATION_CUES: dict[str, tuple[str, ...]] = {
    "SUPPLIES": ("supplier", "suppliers", "supplies", "supply", "supplied"),
    "ACQUIRED": ("acquired", "acquire", "acquisition", "bought"),
    "LICENSES": ("licenses", "license", "licensed", "licensing"),
    "SUBSIDIARY_OF": ("subsidiary", "parent"),
    "OWNS": ("owns", "owner", "parent"),
    "LED_BY": ("leads", "led", "leader", "leaders", "leadership"),
    "HEADQUARTERED_IN": ("headquarters", "headquartered", "headquarter", "city"),
    "CFO_OF": ("financial", "cfo"),
    "CEO_OF": ("executive", "ceo"),
}
_PREDICATE = re.compile(
    "|".join(
        r"\b" + re.escape(phrase) + r"\b" for phrase in sorted(RELATIONS, key=len, reverse=True)
    ),
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Mention:
    start: int
    end: int
    entity: str


@dataclass(frozen=True)
class Edge:
    subject: str
    predicate: str
    obj: str


class Gazetteer:
    def __init__(self, dataset: Dataset):
        pairs: list[tuple[str, str]] = []
        for entity in dataset.entities:
            for alias in {entity.name, *entity.aliases}:
                pairs.append((alias, entity.name))
        pairs.sort(key=lambda pair: -len(pair[0]))
        self._pattern = re.compile(
            r"(?<![A-Za-z0-9])("
            + "|".join(re.escape(alias) for alias, _ in pairs)
            + r")(?![A-Za-z0-9])",
            re.IGNORECASE,
        )
        self._canonical = {alias.lower(): name for alias, name in pairs}

    def mentions(self, text: str) -> list[Mention]:
        found: list[Mention] = []
        last_end = -1
        for match in self._pattern.finditer(text):
            if match.start() < last_end:
                continue
            found.append(
                Mention(match.start(), match.end(), self._canonical[match.group(1).lower()])
            )
            last_end = match.end()
        return found

    def entities_in(self, text: str) -> set[str]:
        return {mention.entity for mention in self.mentions(text)}

    def residual(self, text: str) -> str:
        """The question with every entity mention blanked out."""
        pieces = []
        cursor = 0
        for mention in self.mentions(text):
            pieces.append(text[cursor : mention.start])
            pieces.append(" ")
            cursor = mention.end
        pieces.append(text[cursor:])
        return "".join(pieces)


def active_predicates(question: str) -> set[str]:
    """Predicates whose cue words appear in the question. Empty means no relation is named."""
    words = set(re.findall(r"[a-z]+", question.lower()))
    return {label for label, cues in RELATION_CUES.items() if words & set(cues)}


def extract_edges(sentence: str, gazetteer: Gazetteer) -> list[Edge]:
    mentions = gazetteer.mentions(sentence)
    edges: list[Edge] = []
    for predicate in _PREDICATE.finditer(sentence):
        left = [mention for mention in mentions if mention.end <= predicate.start()]
        right = [mention for mention in mentions if mention.start >= predicate.end()]
        if left and right:
            label = RELATIONS[predicate.group(0).lower()]
            edges.append(Edge(left[-1].entity, label, right[0].entity))
    return edges
