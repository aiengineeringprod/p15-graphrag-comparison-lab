"""Citation precision: the share of cited documents that are gold evidence.
With no citations, precision is 1.0 only when the question had no gold evidence."""


def score(cited_docs: set[str], gold_docs: set[str]) -> float:
    if not cited_docs:
        return 1.0 if not gold_docs else 0.0
    return len(cited_docs & gold_docs) / len(cited_docs)
