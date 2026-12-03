# Architecture

## Request path

```text
Browser (UI :5215)  ->  nginx (in Compose)  ->  FastAPI (API :8215 published, :8000 inside)
                                                   |- auth: X-API-Key -> tenant, caller, role
                                                   |- validate: Pydantic contracts, strict fields
                                                   |- compare: deadline per strategy, bounded retries
                                                   |     |- retrieve: vector | graph | hybrid
                                                   |     |- generate: fixture (extractive) | Azure chat
                                                   |     |- validate citations against the given chunks
                                                   |     '- metrics: correctness, citations, latency, tokens
                                                   '- persist: compare_runs (idempotent by key)
PostgreSQL 16 + pgvector: corpus_documents, corpus_chunks (vector(384), HNSW), graph_edges,
                          compare_runs, benchmark_runs
```

## Ingestion (idempotent, one transaction per tenant)
1. Load the versioned benchmark dataset (`backend/app/fixtures/benchmark_v1.json`, sha256 reported).
2. Split each document into paragraphs (chunks) and quarantine instruction-like sentences.
3. Extract edges with the gazetteer and predicate lexicon (`graph_extract.py`).
4. Embed chunks (fixture feature hash, or Azure embeddings at 384 dimensions).
5. Replace each changed document's chunks and edges. Unchanged documents are skipped.

## Strategies (one module each)
| Module | Retrieval | Notes |
|---|---|---|
| `strategies/vector_rag.py` | cosine top-k in pgvector | tenant filter in SQL |
| `strategies/graph_rag.py` | entity linking, then up to 2 hops | walks only predicates the question names; scores 1/hop |
| `strategies/hybrid_rag.py` | vector and graph, fused by RRF (k=60) | reports both paths |

## Metrics (one module each)
`metrics/answer_correctness.py`, `citation_precision.py`, `citation_recall.py`, `latency.py`
(p50, p95, p99 by nearest rank) and `token_cost.py` (token totals and illustrative cost).

## Failure handling
| Condition | Behaviour |
|---|---|
| Strategy exceeds `deadline_ms` | cancelled; result `timed_out` with `DEPENDENCY_TIMEOUT` |
| Transient model error | retried up to 2 times; then `failed` with `MODEL_UNAVAILABLE` |
| Invalid model output | not retried; `failed` with `MODEL_OUTPUT_INVALID` |
| Acknowledgement lost after commit | 202 `unknown_outcome`; replay the key to reconcile |
| Same key, different body | 409 `IDEMPOTENCY_CONFLICT` |
| Body tenant or caller differs from credential | 403 `IDENTITY_MISMATCH` |

## Observability
- `/metrics` (Prometheus): `p15_compare_runs_total{status}`, `p15_strategy_outcomes_total{strategy,status}`,
  `p15_strategy_seconds` histogram.
- OpenTelemetry spans: `compare.run`, `retrieve.<strategy>`, `generate.<strategy>`, `benchmark.run`.
  Spans are exported only when `OTEL_EXPORTER_OTLP_ENDPOINT` is set. The Compose file does not start a collector.
- Each run stores its `trace_id`, stage timings, and per-strategy retrieval path. `GET /api/v1/runs/{id}` returns them.

## Trust boundaries
- Tenant and role come from the credential. Model output never selects a tenant.
- Retrieved text and dataset text are data. Citations from a model are kept only when they match a chunk that was given to it.
- Code Explained reads an allowlist of modules only.
