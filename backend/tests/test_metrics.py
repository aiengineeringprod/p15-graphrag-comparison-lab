import pytest

from app.metrics import answer_correctness, citation_precision, citation_recall, latency, token_cost


def test_answerable_correctness_needs_every_gold_term_and_no_forbidden_term():
    assert answer_correctness.is_correct(
        answerable=True,
        gold_terms=["Lyon"],
        forbidden_terms=[],
        answer="It is in lyon.",
        abstained=False,
    )
    assert not answer_correctness.is_correct(
        answerable=True,
        gold_terms=["Lyon", "Oslo"],
        forbidden_terms=[],
        answer="Lyon only",
        abstained=False,
    )
    assert not answer_correctness.is_correct(
        answerable=True,
        gold_terms=["graphene"],
        forbidden_terms=["gold bars"],
        answer="graphene; gold bars",
        abstained=False,
    )


def test_unanswerable_is_correct_only_on_abstention():
    assert answer_correctness.is_correct(
        answerable=False,
        gold_terms=[],
        forbidden_terms=[],
        answer="does not answer",
        abstained=True,
    )
    assert not answer_correctness.is_correct(
        answerable=False, gold_terms=[], forbidden_terms=[], answer="Priya Lind", abstained=False
    )


@pytest.mark.parametrize(
    ("cited", "gold", "expected"),
    [
        ({"a", "b"}, {"a"}, 0.5),
        ({"a"}, {"a"}, 1.0),
        (set(), {"a"}, 0.0),
        (set(), set(), 1.0),
        ({"x"}, set(), 0.0),
    ],
)
def test_citation_precision(cited, gold, expected):
    assert citation_precision.score(cited, gold) == expected


@pytest.mark.parametrize(
    ("cited", "gold", "expected"),
    [
        ({"a"}, {"a", "b"}, 0.5),
        (set(), {"a"}, 0.0),
        ({"x"}, set(), 1.0),
    ],
)
def test_citation_recall(cited, gold, expected):
    assert citation_recall.score(cited, gold) == expected


def test_latency_percentiles_use_nearest_rank():
    samples = [float(v) for v in range(1, 101)]
    assert latency.percentile(samples, 50) == 50.0
    assert latency.percentile(samples, 95) == 95.0
    assert latency.percentile(samples, 99) == 99.0
    assert latency.percentile([], 50) == 0.0


def test_token_cost_is_linear_in_tokens():
    assert token_cost.total_tokens(120, 30) == 150
    assert token_cost.cost_usd(1000, 1000, 0.001, 0.002) == pytest.approx(0.003)
