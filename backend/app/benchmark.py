"""Runs every benchmark question through the chosen strategies, repeatedly, and summarises the metrics."""

import uuid
from datetime import UTC, datetime
from statistics import fmean

from .compare import Services, run_strategy
from .contracts import BenchmarkReport, BenchmarkRequest, DomainError, Principal, StrategySummary
from .metrics import latency
from .telemetry import tracer

TIMING_BASIS = "Local wall-clock time in the API process with local PostgreSQL. Not Azure latency."


async def run_benchmark(
    svc: Services, body: BenchmarkRequest, principal: Principal
) -> BenchmarkReport:
    if not await svc.corpus.has_corpus(principal.tenant_id):
        raise DomainError(
            409, "CORPUS_NOT_INGESTED", "Ingest the benchmark corpus for this tenant first"
        )
    run_id = str(uuid.uuid4())
    trace_id = uuid.uuid4().hex
    samples: dict[str, list[dict]] = {strategy: [] for strategy in body.strategies}
    with tracer.start_as_current_span("benchmark.run") as span:
        span.set_attribute("p15.run_id", run_id)
        for question in svc.dataset.questions:
            for _ in range(body.repeats):
                for strategy in body.strategies:
                    result = await run_strategy(
                        svc,
                        strategy,
                        tenant_id=principal.tenant_id,
                        question=question.text,
                        row=question,
                        top_k=body.top_k,
                        deadline_ms=svc.settings.default_deadline_ms,
                        token_budget=body.token_budget,
                        fault="none",
                    )
                    metrics = result.metrics
                    completed = metrics is not None
                    samples[strategy].append(
                        {
                            "latency_ms": result.latency_ms,
                            "correct": bool(metrics and metrics.answer_correct),
                            "precision": metrics.citation_precision
                            if metrics and metrics.citation_precision is not None
                            else 0.0,
                            "recall": metrics.citation_recall
                            if metrics and metrics.citation_recall is not None
                            else 0.0,
                            "abstain_match": completed
                            and result.abstained == (not question.answerable),
                            "tokens": metrics.total_tokens if metrics else 0,
                            "cost": metrics.cost_usd if metrics else 0.0,
                        }
                    )
    summaries = [summarize(strategy, rows) for strategy, rows in samples.items()]
    created_at = datetime.now(UTC).isoformat()
    report = BenchmarkReport(
        run_id=run_id,
        status="completed",
        dataset_version=svc.dataset.version,
        dataset_sha256=svc.dataset.sha256,
        questions=len(svc.dataset.questions),
        repeats=body.repeats,
        fixture_model=svc.model.name,
        timing_basis=TIMING_BASIS,
        summaries=summaries,
        created_at=created_at,
    )
    await svc.runs.save_benchmark(
        run_id=run_id,
        tenant_id=principal.tenant_id,
        caller_id=principal.caller_id,
        dataset_version=svc.dataset.version,
        repeats=body.repeats,
        summary=report.model_dump(mode="json"),
        trace_id=trace_id,
    )
    return report


def summarize(strategy: str, rows: list[dict]) -> StrategySummary:
    ms = latency.summarize([row["latency_ms"] for row in rows])
    return StrategySummary(
        strategy=strategy,
        samples=len(rows),
        answer_correctness=round(fmean(row["correct"] for row in rows), 4),
        citation_precision=round(fmean(row["precision"] for row in rows), 4),
        citation_recall=round(fmean(row["recall"] for row in rows), 4),
        abstention_accuracy=round(fmean(row["abstain_match"] for row in rows), 4),
        latency_p50_ms=ms["p50_ms"],
        latency_p95_ms=ms["p95_ms"],
        latency_p99_ms=ms["p99_ms"],
        mean_total_tokens=round(fmean(row["tokens"] for row in rows), 2),
        total_cost_usd=round(sum(row["cost"] for row in rows), 8),
    )
