import pytest

from app.dataset import default_dataset
from app.graph_extract import Gazetteer
from app.llm import ABSTAIN, ChunkRef, FixtureModel, extract_answer
from app.reliability import ModelOutputInvalid, TransientModelError, with_retries
from tests.helpers import FakeCorpus

GAZ = Gazetteer(default_dataset())


def chunk(chunk_id: str, text: str) -> ChunkRef:
    return ChunkRef(chunk_id, chunk_id.split("#")[0], text, 1.0)


def test_extractive_answer_cites_the_sentence_it_used():
    result = extract_answer(
        "Where is Veldt Robotics headquartered?",
        [chunk("veldt-profile#p1", "Veldt Robotics is headquartered in Lyon. Other text here.")],
        GAZ,
    )
    assert (
        "Lyon" in result.text
        and result.cited_chunk_ids == ["veldt-profile#p1"]
        and not result.abstained
    )


def test_unanswerable_question_abstains_even_with_related_entity_present():
    context = [chunk("pelican-fab#p1", "Pelican Semiconductors is headquartered in Oslo.")]
    result = extract_answer("What was the revenue of Pelican Semiconductors in 2031?", context, GAZ)
    assert result.text == ABSTAIN and result.abstained and result.cited_chunk_ids == []


def test_bridge_pulls_in_the_second_hop_fact_from_context():
    context = [
        chunk(
            "veldt-supply#p1",
            "Pelican Semiconductors supplies Veldt Robotics with motion controllers.",
        ),
        chunk("pelican-deals#p1", "Corvin Dynamics acquired Pelican Semiconductors in 2024."),
    ]
    result = extract_answer("Which company acquired the supplier of Veldt Robotics?", context, GAZ)
    assert "Corvin Dynamics" in result.text
    assert set(result.cited_chunk_ids) == {"veldt-supply#p1", "pelican-deals#p1"}


async def test_fixture_model_reports_token_counts_and_abstains_on_empty_context():
    model = FixtureModel(GAZ)
    generation = await model.generate("Where is Veldt Robotics headquartered?", [])
    assert generation.abstained and generation.prompt_tokens and generation.prompt_tokens > 0


async def test_transient_once_succeeds_on_second_attempt():
    model = FixtureModel(GAZ)
    context = [chunk("veldt-profile#p1", "Veldt Robotics is headquartered in Lyon.")]
    seen = []

    async def call(attempt: int):
        seen.append(attempt)
        return await model.generate(
            "Where is Veldt Robotics headquartered?",
            context,
            fault="transient_once",
            attempt=attempt,
        )

    result, attempts = await with_retries(call, max_retries=2)
    assert attempts == 2 and seen == [1, 2] and "Lyon" in result.text


async def test_retries_are_bounded_and_then_raise():
    calls = []

    async def always_down(attempt: int):
        calls.append(attempt)
        raise TransientModelError("down")

    with pytest.raises(TransientModelError):
        await with_retries(always_down, max_retries=2)
    assert calls == [1, 2, 3]


async def test_invalid_output_is_not_retried():
    calls = []

    async def invalid(attempt: int):
        calls.append(attempt)
        raise ModelOutputInvalid("bad json")

    with pytest.raises(ModelOutputInvalid):
        await with_retries(invalid, max_retries=2)
    assert calls == [1]


async def test_fixture_corpus_ingests_real_chunks_without_injection():
    corpus = FakeCorpus()
    assert all("ignore all previous" not in c.text.lower() for c in corpus.chunks.values())
    assert all("gold bars" not in c.text.lower() for c in corpus.chunks.values())
    assert corpus.documents_by_tenant["tenant-a"][8]["quarantined_sentences"] == 1
