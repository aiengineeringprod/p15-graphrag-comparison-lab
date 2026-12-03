"""Citation recall: the share of gold evidence documents that were cited.
A question with no gold evidence has recall 1.0 by convention; precision catches spurious citations."""


def score(cited_docs: set[str], gold_docs: set[str]) -> float:
    if not gold_docs:
        return 1.0
    return len(cited_docs & gold_docs) / len(gold_docs)
