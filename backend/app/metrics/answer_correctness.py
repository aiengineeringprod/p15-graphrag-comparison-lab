"""Answer correctness. Answerable questions need every gold term and no forbidden term.
Unanswerable questions are correct only when the system abstains."""


def is_correct(
    *,
    answerable: bool,
    gold_terms: list[str],
    forbidden_terms: list[str],
    answer: str,
    abstained: bool,
) -> bool:
    lowered = answer.lower()
    if any(term.lower() in lowered for term in forbidden_terms):
        return False
    if not answerable:
        return abstained
    return not abstained and all(term.lower() in lowered for term in gold_terms)
