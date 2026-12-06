# P15 | GraphRAG Comparison Lab

Run the whole system with Docker Compose:

```sh
cd p15-graphrag-comparison-lab
cp .env.example .env          # then set P15_API_KEY, P15_READER_KEY and POSTGRES_PASSWORD (openssl rand -hex 32)
docker compose up --build -d
curl -s http://127.0.0.1:8215/health/ready
open http://127.0.0.1:5215    # paste P15_API_KEY on the connect screen
```

> The original build ran natively while Docker was unavailable. Current fixture Compose/browser
> evidence is recorded in [verification](docs/verification.md).
> The same system was verified natively (API, PostgreSQL with pgvector, UI, tests). See `docs/verification.md`.

Then, in the UI: **Load benchmark corpus**, pick a question, **Run comparison**. The three strategies run side by side,
and each shows its retrieval path, citations, correctness, latency and token cost.

## Screenshots

| Compare lab | Benchmark report |
|---|---|
| ![Compare lab: three strategies side by side](docs/screenshots/compare-lab.png) | ![Benchmark report table](docs/screenshots/benchmark-report.png) |

| Knowledge base: About | Check My Understanding |
|---|---|
| ![About this Project](docs/screenshots/knowledge-about.png) | ![Check My Understanding](docs/screenshots/check-my-understanding.png) |

Screenshots are from the native run (`docs/verification.md`), taken with Playwright.

## What it does

The same question goes through three retrievers over one fixed, fictional corpus (12 documents, 13 questions):

| Strategy | How it finds evidence |
|---|---|
| Vector RAG | Embeds the question and takes the nearest chunks from pgvector |
| Graph RAG | Links entities in the question, walks up to two hops of extracted relations, and cites the chunks that asserted them |
| Hybrid RAG | Fuses the two rankings with reciprocal rank fusion (k=60) |

Each run returns, per strategy: the answer, citations, the retrieval path, latency, token estimate, illustrative cost,
and metrics against gold evidence (answer correctness, citation precision, citation recall). The benchmark runs every
question repeatedly and reports p50, p95 and p99 latency.

Default model: a deterministic extractive fixture, offline and free. Azure OpenAI chat and embedding adapters exist behind
`MODEL_PROVIDER=azure`, but they were **not called** in this workspace.

## Architecture

See `docs/architecture.md`. In short: FastAPI API, PostgreSQL 16 with pgvector, a React UI served by nginx, and one module
per strategy (`backend/app/strategies/`) and per metric (`backend/app/metrics/`). Decisions are in `docs/ADR/`.

## API

- Swagger UI: `http://127.0.0.1:8215/docs`; raw spec: `/openapi.json`; exported copy: `api/openapi.json`.
- Every protected route takes `X-API-Key`. Roles: `reader` (read), `contributor` (write and run).
- Main routes: `POST /api/v1/corpus/ingest`, `POST /api/v1/compare` (optional `Idempotency-Key`),
  `GET /api/v1/runs/{id}`, `POST /api/v1/benchmarks`, `GET /api/v1/dataset`, `GET /metrics`.

Example:

```sh
curl -s -X POST http://127.0.0.1:8215/api/v1/compare \
  -H "X-API-Key: $P15_API_KEY" -H "Content-Type: application/json" -H "Idempotency-Key: demo-q05" \
  -d '{"tenant_id":"learning-lab","caller_id":"local-engineer","purpose":"Compare q05","question_id":"q05"}'
```

## Run locally without Docker

Requires PostgreSQL 16 or 18 with the `vector` extension, Python 3.11+, Node 22+.

```sh
# Backend
cd backend && python3 -m venv .venv && .venv/bin/pip install -e ".[test]"
export DATABASE_URL=postgresql+asyncpg://USER@127.0.0.1:5432/p15
export AUTH_KEYS='{"<32+ char key>":{"tenant_id":"learning-lab","caller_id":"local-engineer","role":"contributor"}}'
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8215

# Frontend (proxies /api to P15_API_TARGET, default http://127.0.0.1:8215)
cd ../frontend && npm ci && npm run dev     # UI on http://127.0.0.1:5215
```

## Tests

```sh
# Backend: db-marked tests need a database whose name starts with p15_test
cd backend && TEST_DATABASE_URL=postgresql+asyncpg://USER@127.0.0.1:5432/p15_test .venv/bin/pytest -q
# Frontend
cd frontend && node node_modules/typescript/bin/tsc --noEmit && node node_modules/vitest/vitest.mjs run
# End-to-end and screenshots (needs the API and the UI running, and P15_API_KEY in the environment)
cd frontend && node node_modules/@playwright/test/cli.js test
```

Compose variant: `docker compose --profile test run --rm tests` and `docker compose --profile test run --rm ui-tests`.

Verified counts: see `docs/verification.md`.

## Security and privacy

- Tenant and role come from the API key. A body that names a different tenant or caller is refused (403).
- Model output and retrieved text are untrusted. Citations are kept only when they match a chunk the model was given.
  Instruction-like sentences are quarantined at ingestion, and an adversarial test checks that no answer repeats one.
- Code Explained serves only an allowlist of modules, so configuration and secrets are never exposed.
- Fault injection (`fault` in the compare body) works only with the fixture model.
- Secrets live in `.env`, which is git-ignored. Only `.env.example` is committed. The local `.env` in this workspace is
  not committed.
- Logs name a rejection code and request id, never the request body.
- Threat model covers spoofing, tampering, repudiation, disclosure, denial of service and elevation of privilege at this slice.
  Residual risks are listed below.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `CORPUS_NOT_INGESTED` (409) | Run **Load benchmark corpus** or `POST /api/v1/corpus/ingest` for the tenant first. |
| `AUTHENTICATION_REQUIRED` (401) | The key is missing or differs from `AUTH_KEYS`. Check `.env` and restart the API. |
| `ROLE_REQUIRED` (403) | A reader key was used for a write. Use the contributor key. |
| `IDEMPOTENCY_CONFLICT` (409) | The key was reused with a different body. Use a new key or repeat the original body. |
| `FAULT_INJECTION_DISABLED` (422) | `fault` is only accepted when `MODEL_PROVIDER=fixture`. |
| 202 with `unknown_outcome` | The run may be stored. Replay the same request and key; the response is then `completed` with `replayed: true`. |
| `DATABASE_UNAVAILABLE` (503) | PostgreSQL is not reachable. In Compose, check `docker compose ps db`. |
| Vitest fails with jsdom errors in a path that contains `:` | Run Vitest from a copy under a colon-free path. |
| Playwright cannot connect | Start the UI on 5215 and the API on 8215, and export `P15_API_KEY`. |

## Limitations and deferred controls

- **Fixture results are not model evaluations.** The corpus, the gazetteer and the relation lexicon were written together.
  The graph result reflects this lab's design, not GraphRAG in general. See `docs/verification.md`.
- The graph is built from a fixed lexicon. Facts without a lexicon predicate are not extracted. An LLM extractor is deferred.
- Vector search uses HNSW with a tenant filter in SQL. With a small corpus this is exact enough, but at scale a filtered
  HNSW search can return fewer than k rows, and recall must be measured.
- Clearance and classification levels (as in P11) are not implemented. Access is by role and tenant only.
- No reranking, no streaming, no cancellation endpoint. Cancellation is the per-strategy deadline.
- Runs are synchronous. There is no job queue.
- Token counts in fixture mode are approximations (1.3 tokens per word). Cost prices are illustrative.
- Azure OpenAI, managed identity and the Bicep template are not verified live. `deploy/azure/` is a template only.
- Single replica. No load test was run.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
This project also runs Playwright scenarios; install frontend dependencies and Chromium before running locally.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p15 --browser
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
