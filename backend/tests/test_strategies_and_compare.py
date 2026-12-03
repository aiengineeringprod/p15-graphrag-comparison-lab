import pytest

from app.compare import execute_compare, run_strategy, trim_to_budget
from app.contracts import CompareRequest, DomainError
from app.dataset import default_dataset
from app.llm import ChunkRef
from app.strategies import RETRIEVERS
from app.strategies.base import RetrievalContext
from tests.helpers import TENANT_A, FakeCorpus, FakeRuns, fake_services, principal_for


def ctx(corpus, top_k=4):
    from app.embeddings import FixtureEmbedder
    from app.graph_extract import Gazetteer

    dataset = default_dataset()
    return RetrievalContext(
        tenant_id=TENANT_A,
        store=corpus,
        embedder=FixtureEmbedder(384),
        gazetteer=Gazetteer(dataset),
        top_k=top_k,
    )


async def test_graph_retrieval_walks_two_hops_for_the_supplier_acquirer_question():
    corpus = FakeCorpus()
    found = await RETRIEVERS["graph"](
        ctx(corpus), "Which company acquired the supplier of Veldt Robotics?"
    )
    ids = {chunk.chunk_id for chunk in found.chunks}
    assert "pelican-deals#p1" in ids and "veldt-supply#p1" in ids
    assert found.hops == 2 and found.retrieval_calls == 2
    assert [step.step for step in found.path][:2] == ["entity_linking", "hop_1"]


async def test_graph_retrieval_without_known_entity_returns_nothing():
    found = await RETRIEVERS["graph"](ctx(FakeCorpus()), "What is the weather like?")
    assert found.chunks == [] and found.retrieval_calls == 0


async def test_hybrid_fuses_both_rankings_and_records_each_path():
    found = await RETRIEVERS["hybrid"](
        ctx(FakeCorpus()),
        "Who leads the company that licenses a motion planner to Corvin Dynamics?",
    )
    steps = [step.step for step in found.path]
    assert any(step.startswith("vector.") for step in steps) and any(
        step.startswith("graph.") for step in steps
    )
    assert steps[-1] == "fusion"
    assert "veldt-leadership#p1" in {chunk.chunk_id for chunk in found.chunks}


def test_budget_trimming_keeps_rank_order_and_flags_trimmed():
    chunks = [ChunkRef(f"d{i}#p1", f"d{i}", "word " * 200, 1.0) for i in range(5)]
    kept, trimmed = trim_to_budget("Question here", chunks, budget=600)
    assert trimmed and 0 < len(kept) < 5
    assert [chunk.chunk_id for chunk in kept] == [chunk.chunk_id for chunk in chunks[: len(kept)]]


async def test_slow_generation_times_out_at_the_deadline():
    services = fake_services()
    result = await run_strategy(
        services,
        "vector",
        tenant_id=TENANT_A,
        question="Where is Veldt Robotics headquartered?",
        row=None,
        top_k=4,
        deadline_ms=100,
        token_budget=2000,
        fault="slow_generation",
    )
    assert result.status == "timed_out" and result.error_code == "DEPENDENCY_TIMEOUT"
    assert result.metrics is None and result.latency_ms < 5000


async def test_transient_always_exhausts_retries_and_fails_with_code():
    services = fake_services()
    result = await run_strategy(
        services,
        "vector",
        tenant_id=TENANT_A,
        question="Where is Veldt Robotics headquartered?",
        row=None,
        top_k=4,
        deadline_ms=2000,
        token_budget=2000,
        fault="transient_always",
    )
    assert result.status == "failed" and result.error_code == "MODEL_UNAVAILABLE"
    assert "attempts=3" in result.retrieval_path[-1].detail


async def test_transient_once_completes_with_two_attempts():
    services = fake_services()
    question = default_dataset().question("q01")
    result = await run_strategy(
        services,
        "vector",
        tenant_id=TENANT_A,
        question=question.text,
        row=question,
        top_k=4,
        deadline_ms=2000,
        token_budget=2000,
        fault="transient_once",
    )
    assert result.status == "completed" and result.metrics.attempts == 2
    assert result.metrics.answer_correct is True


async def test_compare_is_idempotent_and_detects_key_reuse_with_a_different_body():
    services = fake_services(runs=FakeRuns())
    body = CompareRequest(
        tenant_id=TENANT_A, caller_id="alice", purpose="Unit compare", question_id="q01"
    )
    first, status = await execute_compare(services, body, principal_for(), "key-1")
    assert status == 200 and first.replayed is False and len(first.results) == 3
    replay, _ = await execute_compare(services, body, principal_for(), "key-1")
    assert replay.replayed is True and replay.run_id == first.run_id
    changed = body.model_copy(update={"top_k": 2})
    with pytest.raises(DomainError) as conflict:
        await execute_compare(services, changed, principal_for(), "key-1")
    assert conflict.value.code == "IDEMPOTENCY_CONFLICT"


async def test_lost_acknowledgement_is_reconciled_by_replaying_the_key():
    services = fake_services(runs=FakeRuns())
    body = CompareRequest(
        tenant_id=TENANT_A,
        caller_id="alice",
        purpose="Unit reconcile",
        question_id="q05",
        fault="persist_unknown",
    )
    first, status = await execute_compare(services, body, principal_for(), "key-unknown")
    assert status == 202 and first.status == "unknown_outcome"
    replay, status2 = await execute_compare(services, body, principal_for(), "key-unknown")
    assert status2 == 200 and replay.replayed is True and replay.status == "completed"


async def test_unknown_question_and_missing_corpus_are_rejected():
    services = fake_services(corpus=FakeCorpus(tenant="tenant-z"))
    body = CompareRequest(
        tenant_id=TENANT_A, caller_id="alice", purpose="Unit missing", question_id="q01"
    )
    with pytest.raises(DomainError) as missing:
        await execute_compare(services, body, principal_for(), None)
    assert missing.value.code == "CORPUS_NOT_INGESTED"
    bad = CompareRequest(
        tenant_id=TENANT_A, caller_id="alice", purpose="Unit unknown", question_id="q99"
    )
    with pytest.raises(DomainError) as unknown:
        await execute_compare(fake_services(), bad, principal_for(), None)
    assert unknown.value.code == "QUESTION_NOT_FOUND"


async def test_fault_injection_is_refused_outside_the_fixture_provider():
    services = fake_services(provider="azure")
    body = CompareRequest(
        tenant_id=TENANT_A,
        caller_id="alice",
        purpose="Unit fault",
        question_id="q01",
        fault="transient_once",
    )
    with pytest.raises(DomainError) as refused:
        await execute_compare(services, body, principal_for(), None)
    assert refused.value.code == "FAULT_INJECTION_DISABLED"


def test_compare_request_needs_exactly_one_question_source():
    with pytest.raises(ValueError):
        CompareRequest(
            tenant_id=TENANT_A,
            caller_id="alice",
            purpose="both given",
            question_id="q01",
            question="Where?",
        )
    with pytest.raises(ValueError):
        CompareRequest(tenant_id=TENANT_A, caller_id="alice", purpose="neither given")
    with pytest.raises(ValueError):
        CompareRequest(
            tenant_id=TENANT_A,
            caller_id="alice",
            purpose="dupes",
            question_id="q01",
            strategies=["vector", "vector"],
        )
