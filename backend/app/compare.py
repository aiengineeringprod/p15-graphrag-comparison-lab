"""Runs one question through each strategy under a deadline, with bounded retries, then persists the run.

Idempotency: the Idempotency-Key (or a key derived from the request body) is unique per tenant.
A replay returns the stored result. A key reused with a different body is a conflict.
"""

import asyncio
import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from .config import Settings
from .contracts import (
    Citation,
    CompareRequest,
    CompareResult,
    DomainError,
    PathStep,
    Principal,
    StageTiming,
    StrategyMetrics,
    StrategyResult,
)
from .corpus import CorpusStore
from .dataset import Dataset, Question
from .embeddings import Embedder
from .graph_extract import Gazetteer
from .llm import ChunkRef, prompt_text
from .metrics import answer_correctness, citation_precision, citation_recall, token_cost
from .reliability import ModelOutputInvalid, TransientModelError, with_retries
from .runs import RunStore
from .strategies import RETRIEVERS, RetrievalContext
from .telemetry import compare_runs, strategy_outcomes, strategy_seconds, tracer
from .text import approx_tokens


@dataclass(frozen=True)
class Services:
    settings: Settings
    dataset: Dataset
    gazetteer: Gazetteer
    embedder: Embedder
    model: Any
    corpus: CorpusStore
    runs: RunStore


def trim_to_budget(
    question: str, chunks: list[ChunkRef], budget: int
) -> tuple[list[ChunkRef], bool]:
    """Keep chunks in rank order while the estimated prompt stays within the token budget."""
    kept: list[ChunkRef] = []
    for chunk in chunks:
        candidate = [*kept, chunk]
        if approx_tokens(prompt_text(question, candidate)) > budget:
            break
        kept = candidate
    return kept, len(kept) < len(chunks)


def request_fingerprint(body: CompareRequest) -> str:
    return hashlib.sha256(
        json.dumps(body.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()


async def run_strategy(
    svc: Services,
    strategy: str,
    *,
    tenant_id: str,
    question: str,
    row: Question | None,
    top_k: int,
    deadline_ms: int,
    token_budget: int,
    fault: str,
) -> StrategyResult:
    started = perf_counter()
    state = {"attempts": 0}
    retrieval = None
    status = "completed"
    error_code: str | None = None
    result: StrategyResult | None = None

    async def pipeline():
        nonlocal retrieval
        ctx = RetrievalContext(
            tenant_id=tenant_id,
            store=svc.corpus,
            embedder=svc.embedder,
            gazetteer=svc.gazetteer,
            top_k=top_k,
        )
        with tracer.start_as_current_span(f"retrieve.{strategy}"):
            found = await RETRIEVERS[strategy](ctx, question)
        retrieval = found
        kept, trimmed = trim_to_budget(question, found.chunks, token_budget)

        async def call(attempt: int):
            state["attempts"] += 1
            return await svc.model.generate(question, kept, fault=fault, attempt=attempt)

        with tracer.start_as_current_span(f"generate.{strategy}"):
            generation, _ = await with_retries(call, svc.settings.model_max_retries)
        return found, kept, trimmed, generation

    try:
        found, kept, trimmed, generation = await asyncio.wait_for(
            pipeline(), timeout=deadline_ms / 1000
        )
        by_id = {chunk.chunk_id: chunk for chunk in kept}
        citations = [
            Citation(chunk_id=cid, doc_id=by_id[cid].doc_id, score=by_id[cid].score)
            for cid in generation.cited_chunk_ids
            if cid in by_id
        ]
        cited_docs = {citation.doc_id for citation in citations}
        prompt_tokens = (
            generation.prompt_tokens
            if generation.prompt_tokens is not None
            else approx_tokens(prompt_text(question, kept))
        )
        completion_tokens = (
            generation.completion_tokens
            if generation.completion_tokens is not None
            else approx_tokens(generation.text)
        )
        metrics = StrategyMetrics(
            answer_correct=None,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=token_cost.total_tokens(prompt_tokens, completion_tokens),
            cost_usd=token_cost.cost_usd(
                prompt_tokens,
                completion_tokens,
                svc.settings.price_prompt_per_1k,
                svc.settings.price_completion_per_1k,
            ),
            retrieval_calls=found.retrieval_calls,
            hops=found.hops,
            attempts=state["attempts"],
            budget_trimmed=trimmed,
        )
        if row is not None:
            gold_docs = set(row.gold_docs)
            metrics = metrics.model_copy(
                update={
                    "answer_correct": answer_correctness.is_correct(
                        answerable=row.answerable,
                        gold_terms=row.gold_terms,
                        forbidden_terms=row.forbidden_terms,
                        answer=generation.text,
                        abstained=generation.abstained,
                    ),
                    "citation_precision": citation_precision.score(cited_docs, gold_docs),
                    "citation_recall": citation_recall.score(cited_docs, gold_docs),
                }
            )
        result = StrategyResult(
            strategy=strategy,
            status="completed",
            answer=generation.text,
            abstained=generation.abstained,
            citations=citations,
            retrieval_path=[
                *found.path,
                PathStep(
                    step="generate",
                    detail=(
                        f"{svc.model.name}, {len(kept)} chunks in prompt, attempts={state['attempts']}"
                    ),
                ),
            ],
            latency_ms=0.0,
            metrics=metrics,
        )
    except TimeoutError:
        status, error_code = "timed_out", "DEPENDENCY_TIMEOUT"
    except TransientModelError:
        status, error_code = "failed", "MODEL_UNAVAILABLE"
    except ModelOutputInvalid:
        status, error_code = "failed", "MODEL_OUTPUT_INVALID"

    latency_ms = round((perf_counter() - started) * 1000, 3)
    strategy_seconds.labels(strategy).observe(latency_ms / 1000)
    strategy_outcomes.labels(strategy, status).inc()
    if result is None:
        path = list(retrieval.path) if retrieval else []
        path.append(
            PathStep(
                step="stopped",
                detail=f"{error_code}: deadline {deadline_ms} ms, attempts={state['attempts']}",
            )
        )
        return StrategyResult(
            strategy=strategy,
            status=status,
            error_code=error_code,
            answer="",
            abstained=True,
            citations=[],
            retrieval_path=path,
            latency_ms=latency_ms,
        )
    return result.model_copy(update={"latency_ms": latency_ms})


def overall_status(results: list[StrategyResult]) -> str:
    statuses = {item.status for item in results}
    return statuses.pop() if len(statuses) == 1 else "mixed"


async def execute_compare(
    svc: Services, body: CompareRequest, principal: Principal, idempotency_key: str | None
) -> tuple[CompareResult, int]:
    """Returns (result, http_status). 202 means the run was stored but the acknowledgement was lost."""
    row: Question | None = None
    if body.question_id is not None:
        row = svc.dataset.question(body.question_id)
        if row is None:
            raise DomainError(
                404, "QUESTION_NOT_FOUND", "Unknown question_id for this benchmark version"
            )
        question_text = row.text
    else:
        question_text = body.question or ""
    if body.fault != "none" and svc.settings.provider != "fixture":
        raise DomainError(
            422,
            "FAULT_INJECTION_DISABLED",
            "Fault injection is available only with the fixture model",
        )
    if not await svc.corpus.has_corpus(principal.tenant_id):
        raise DomainError(
            409, "CORPUS_NOT_INGESTED", "Ingest the benchmark corpus for this tenant first"
        )

    fingerprint = request_fingerprint(body)
    key = idempotency_key or f"auto-{fingerprint[:40]}"
    cached = await svc.runs.find_compare(principal.tenant_id, key)
    if cached is not None:
        return replay(cached, key, fingerprint), 200

    trace_id = uuid.uuid4().hex
    stages: list[StageTiming] = []
    with tracer.start_as_current_span("compare.run") as span:
        span.set_attribute("p15.tenant", principal.tenant_id)
        span.set_attribute("p15.strategies", ",".join(body.strategies))
        started = perf_counter()
        results = []
        for strategy in body.strategies:
            results.append(
                await run_strategy(
                    svc,
                    strategy,
                    tenant_id=principal.tenant_id,
                    question=question_text,
                    row=row,
                    top_k=body.top_k,
                    deadline_ms=body.deadline_ms,
                    token_budget=body.token_budget,
                    fault=body.fault,
                )
            )
        stages.append(
            StageTiming(
                name="retrieve_and_generate",
                duration_ms=round((perf_counter() - started) * 1000, 3),
            )
        )

        run_id = str(uuid.uuid4())
        created_at = datetime.now(UTC).isoformat()
        status = overall_status(results)
        stored = CompareResult(
            run_id=run_id,
            status=status,
            replayed=False,
            idempotency_key=key,
            tenant_id=principal.tenant_id,
            question_id=body.question_id,
            question=question_text,
            answerable=row.answerable if row else None,
            dataset_version=svc.dataset.version,
            fixture_model=svc.model.name,
            stages=stages,
            results=results,
            trace_id=trace_id,
            created_at=created_at,
        )
        persist_started = perf_counter()
        saved = await svc.runs.save_compare(
            run_id=run_id,
            tenant_id=principal.tenant_id,
            caller_id=principal.caller_id,
            idempotency_key=key,
            request_hash=fingerprint,
            question=question_text,
            status=status,
            result=stored.model_dump(mode="json"),
            trace_id=trace_id,
        )
        stages.append(
            StageTiming(
                name="persist", duration_ms=round((perf_counter() - persist_started) * 1000, 3)
            )
        )
        if not saved:
            cached = await svc.runs.find_compare(principal.tenant_id, key)
            if cached is None:
                raise DomainError(
                    409, "CONFLICT", "Concurrent write for this idempotency key; retry"
                )
            return replay(cached, key, fingerprint), 200
        compare_runs.labels(status).inc()
        span.set_attribute("p15.status", status)

    response = stored.model_copy(update={"stages": stages})
    if body.fault == "persist_unknown":
        # The row is committed, but the acknowledgement is treated as lost. The caller must reconcile by key.
        return response.model_copy(update={"status": "unknown_outcome"}), 202
    return response, 200


def replay(cached: dict, key: str, fingerprint: str) -> CompareResult:
    if cached["request_hash"] != fingerprint:
        raise DomainError(
            409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key was already used with a different request"
        )
    return CompareResult.model_validate(
        {**cached["result"], "replayed": True, "idempotency_key": key}
    )
