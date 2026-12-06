# Verification

## Current committed-checkout reproduction (2026-12-06)

The [fresh committed clone](../../../quality/clean-checkout-checks/20261206T090117Z-ded252/p15/results.json)
passed **67 backend, 13 frontend and 2 browser tests**, with zero skips, matching
source fingerprints, clean post-run status and removed checkout/owned resources.
The initial attempt failed the fingerprint gate: an ignored native-wheel
`backend/build/lib` cache had been included in the old working-tree fingerprint
but was absent from Git. Only that generated build directory was removed.
Digest rules, tracked source, local `.env` and databases were not changed.
The [cache-free fixture rerun](../../../quality/ci-checks/20261206T085933Z/results.json)
passed all seven gates before the committed-clone retry; its matching release
replaced the cached fingerprint while the other 49 releases remained matching.
The failed attempt remains in the original batch report.
This is not hosted Actions, remote-fetch, cold-cache or live Azure evidence.

## Earlier fixture container release (2026-12-06)

[Source-matched report](../../../quality/ci-checks/p15-browser-release/results.json):
**67 backend / 13 frontend / 2 browser tests passed, zero skipped**.
Compose configuration, runtime/test image builds, readiness, OpenAPI/Swagger,
browser scenarios and cleanup passed. Four fresh screenshots are persisted in
`docs/screenshots/` and linked from the README.

The browser exercises corpus ingestion, three-way comparison, benchmark results
and seven-answer quiz grading. A component regression covers the repaired
Knowledge Base icon mapping. CI exports a learning-lab contributor credential.

Repeat from this project:

```bash
python3 .github/scripts/compose_ci.py --project-id p15 --browser
```

This was an isolated working-tree fixture run, not hosted Actions, a clean-checkout
release, live Azure verification or independent acceptance. Existing databases
were untouched; the temporary stack and volumes were removed.

## Historical native verification

Environment for this run: macOS workspace. Native PostgreSQL 18 with pgvector 0.8.7 on `127.0.0.1:55439`
(test database `p15_test`, dev database `p15`). Python 3.14 virtualenv, Node 26, Vite 7, Vitest 5, Playwright Chromium.

**Docker Compose was not run.** `docker info` failed (exit 1) in this session, and the Docker engine was not restarted.
`compose.yaml` was written but not validated by `docker compose config`, and no image was built.

## Commands and results

| Check | Command | Result |
|---|---|---|
| Backend unit and API tests | `TEST_DATABASE_URL=... pytest -q` in `backend/` | 67 passed (db-marked tests run against the native cluster) |
| Backend tests without a database | `pytest -q` with no `TEST_DATABASE_URL` | 44 passed, 23 db-marked tests skipped |
| Backend lint | `ruff check app tests` | passed (E501 ignored: long SQL and docstrings) |
| Frontend types | `tsc --noEmit` | passed |
| Frontend unit tests | `vitest run` from a colon-free mirror of `frontend/` | 12 passed, 3 files |
| Frontend build | `npm run build` | passed |
| End-to-end and screenshots | `node node_modules/@playwright/test/cli.js test` (against `vite preview` on 5215 and the API on 8215) | 2 passed, 4 screenshots |
| OpenAPI export | `GET /openapi.json` saved to `api/openapi.json` | 14 operations, all with summaries and tags |

The workspace path contains a colon, which breaks Vitest's jsdom suites. Vitest therefore ran from a copy of
`frontend/` under a colon-free path. `tsc`, `vite build` and Playwright ran in the original path.

## Acceptance criteria (PRD section 12)

| Criterion | Evidence |
|---|---|
| Setup and execution from a clean checkout with documented commands | Native run verified (API, corpus load, benchmark, UI). Compose path written, **not run** (Docker unresponsive). |
| API contracts and configuration are versioned | `/api/v1` routes; dataset `benchmark-v1` with sha256 (`test_benchmark_v1_loads_with_stable_hash`); `api/openapi.json` exported; `test_openapi_documents_every_operation_with_summaries` |
| At least 10 positive, negative and boundary cases | Positive: `test_compare_returns_all_three_strategies_with_metrics`, `test_extractive_answer_cites_the_sentence_it_used`, `test_ingest_is_idempotent_and_reports_unchanged`. Negative: `test_every_protected_route_requires_a_key`, `test_body_tenant_must_match_the_credential`, `test_reader_can_read_but_not_ingest_or_compare`, `test_unknown_question_id_is_a_not_found`, `test_compare_request_needs_exactly_one_question_source`, `test_fault_injection_is_refused_outside_the_fixture_provider`. Boundary: `test_deadline_bounds_are_enforced`, `test_budget_trimming_keeps_rank_order_and_flags_trimmed`, `test_oversized_and_unknown_fields_are_rejected_without_echoing_values` |
| Authorization and tenant isolation tests pass | `test_run_is_readable_by_its_tenant_and_hidden_from_others`, `test_other_tenant_sees_no_corpus_and_cannot_compare`, `test_ingest_then_reads_are_scoped_to_the_tenant`, `test_session_reports_the_credential_identity` |
| Timeout, retry and unknown-outcome behaviour demonstrated | `test_slow_generation_times_out_at_the_deadline`, `test_transient_once_completes_with_two_attempts`, `test_transient_always_exhausts_retries_and_fails_with_code`, `test_retries_are_bounded_and_then_raise`, `test_invalid_output_is_not_retried`, `test_lost_acknowledgement_is_reconciled_by_replaying_the_key` |
| Traces and operational metrics are queryable | `test_traces_metrics_and_run_listing_are_queryable` (trace id, stage timings, `/metrics`, run listing) |
| README covers architecture, run, test, security, troubleshooting | `README.md`, `docs/architecture.md`, ADRs 0001 and 0002 |
| Known limitations and deferred controls documented | `README.md` section "Limitations and deferred controls" |

Adversarial checks: `test_injected_instruction_never_reaches_any_answer` (q03, q11),
`test_free_text_question_with_injection_text_is_treated_as_data`, `test_sql_like_input_is_bound_as_a_parameter_not_executed`,
`test_code_explained_allowlist_blocks_other_files` (path traversal and unlisted files), and
`test_quarantined_sentence_is_never_indexed` via `test_fixture_corpus_ingests_real_chunks_without_injection`.

## Fixture benchmark run (not a model evaluation)

`eval/benchmark-fixture-run.json` holds one run of `POST /api/v1/benchmarks` with 13 questions, 3 repeats, and the fixture model,
on local PostgreSQL. Summary from that file:

| Strategy | Answer correctness | Citation precision | Citation recall | Abstention accuracy | Latency p50 / p95 | Mean tokens |
|---|---|---|---|---|---|---|
| vector | 46% | 65% | 64% | 77% | 1.0 / 1.8 ms | 189 |
| graph | 77% | 71% | 72% | 77% | 2.4 / 3.5 ms | 134 |
| hybrid | 69% | 63% | 72% | 77% | 3.3 / 4.6 ms | 195 |

How to read this:
- **Timing** is local wall-clock time in the API process with local PostgreSQL. It says nothing about Azure latency.
- **Accuracy** comes from a deterministic extractive model. It measures how the retrieval and extraction harness behaves,
  not how GPT-class models perform.
- **Circularity:** the benchmark dataset, the gazetteer and the relation lexicon were written together, and the relation-cue rule
  was added after the first run showed the unweighted two-hop walk missing a bridging fact. The graph result therefore
  reflects this lab's design choices. It is not evidence that graph retrieval beats vector retrieval in general.
- No Azure call was made. No claim about live model quality is made.

## Not verified
- Docker Compose: no `docker compose config`, no `docker compose up --build -d`, no `/health/ready` through nginx.
- Azure OpenAI: chat and embedding adapters were not called. Managed identity and the Bicep template were not compiled or deployed.
- Azure cost: the USD prices in configuration are illustrative and are not the Azure price list.
- Load test: concurrency and throughput under a declared workload were not measured.
- Azure Container Apps, PostgreSQL Flexible Server and Azure OpenAI deployment.
