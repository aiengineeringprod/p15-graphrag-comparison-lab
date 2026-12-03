"""API contract, auth and tenant-isolation tests against a real PostgreSQL test database."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.helpers import CONTRIBUTOR_KEY, OTHER_TENANT_KEY, READER_KEY, make_settings

pytestmark = pytest.mark.db


@pytest.fixture
def client(clean_database):
    with TestClient(create_app(settings=make_settings(clean_database))) as test_client:
        yield test_client


def headers(key: str, **extra: str) -> dict[str, str]:
    return {"X-API-Key": key, **extra}


BODY = {"tenant_id": "tenant-a", "caller_id": "alice", "purpose": "API contract test"}


def test_health_and_readiness_report_pgvector(client):
    assert client.get("/health/live").json()["status"] == "alive"
    assert client.get("/health/ready").json()["status"] == "ready"


def test_every_protected_route_requires_a_key(client):
    assert client.get("/api/v1/dataset").status_code == 401
    assert client.post("/api/v1/compare", json={}).status_code == 401
    error = client.get("/api/v1/dataset").json()["error"]
    assert error["code"] == "AUTHENTICATION_REQUIRED"


def test_session_reports_the_credential_identity(client):
    body = client.get("/api/v1/session", headers=headers(READER_KEY)).json()
    assert body == {"tenant_id": "tenant-a", "caller_id": "rita", "role": "reader"}


def test_reader_can_read_but_not_ingest_or_compare(client):
    assert client.get("/api/v1/dataset", headers=headers(READER_KEY)).status_code == 200
    reader_body = {**BODY, "caller_id": "rita"}
    refused = client.post("/api/v1/corpus/ingest", headers=headers(READER_KEY), json=reader_body)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "ROLE_REQUIRED"
    assert (
        client.post(
            "/api/v1/compare",
            headers=headers(READER_KEY),
            json={**reader_body, "question_id": "q01"},
        ).json()["error"]["code"]
        == "ROLE_REQUIRED"
    )


def test_body_tenant_must_match_the_credential(client):
    response = client.post("/api/v1/corpus/ingest", headers=headers(OTHER_TENANT_KEY), json=BODY)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "IDENTITY_MISMATCH"


def test_ingest_is_idempotent_and_reports_unchanged(client):
    first = client.post("/api/v1/corpus/ingest", headers=headers(CONTRIBUTOR_KEY), json=BODY)
    assert first.status_code == 200 and first.json()["outcome"] == "created"
    assert first.json()["documents"] == 12 and first.json()["quarantined_sentences"] == 1
    second = client.post("/api/v1/corpus/ingest", headers=headers(CONTRIBUTOR_KEY), json=BODY)
    assert second.json()["outcome"] == "unchanged"


def test_compare_returns_all_three_strategies_with_metrics(client):
    client.post("/api/v1/corpus/ingest", headers=headers(CONTRIBUTOR_KEY), json=BODY)
    payload = {**BODY, "question_id": "q05"}
    response = client.post(
        "/api/v1/compare",
        headers=headers(CONTRIBUTOR_KEY, **{"Idempotency-Key": "api-q05"}),
        json=payload,
    )
    assert response.status_code == 200
    body = response.json()
    assert [item["strategy"] for item in body["results"]] == ["vector", "graph", "hybrid"]
    graph = next(item for item in body["results"] if item["strategy"] == "graph")
    assert graph["metrics"]["hops"] == 2 and graph["metrics"]["total_tokens"] > 0
    assert body["fixture_model"] == "fixture-extractive-1"


def test_run_is_readable_by_its_tenant_and_hidden_from_others(client):
    client.post("/api/v1/corpus/ingest", headers=headers(CONTRIBUTOR_KEY), json=BODY)
    created = client.post(
        "/api/v1/compare", headers=headers(CONTRIBUTOR_KEY), json={**BODY, "question_id": "q01"}
    ).json()
    run_id = created["run_id"]
    assert client.get(f"/api/v1/runs/{run_id}", headers=headers(READER_KEY)).status_code == 200
    other = client.get(f"/api/v1/runs/{run_id}", headers=headers(OTHER_TENANT_KEY))
    assert other.status_code == 404 and other.json()["error"]["code"] == "RUN_NOT_FOUND"
    assert client.get("/api/v1/runs/not-a-uuid", headers=headers(READER_KEY)).status_code == 404


def test_other_tenant_sees_no_corpus_and_cannot_compare(client):
    client.post("/api/v1/corpus/ingest", headers=headers(CONTRIBUTOR_KEY), json=BODY)
    other_body = {
        "tenant_id": "tenant-b",
        "caller_id": "bob",
        "purpose": "Isolation check",
        "question_id": "q01",
    }
    assert client.get("/api/v1/corpus", headers=headers(OTHER_TENANT_KEY)).json()["documents"] == []
    refused = client.post("/api/v1/compare", headers=headers(OTHER_TENANT_KEY), json=other_body)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "CORPUS_NOT_INGESTED"


def test_benchmark_summarises_every_strategy(client):
    client.post("/api/v1/corpus/ingest", headers=headers(CONTRIBUTOR_KEY), json=BODY)
    report = client.post(
        "/api/v1/benchmarks", headers=headers(CONTRIBUTOR_KEY), json={**BODY, "repeats": 1}
    ).json()
    assert report["questions"] == 13 and report["timing_basis"].startswith("Local wall-clock")
    assert {item["strategy"] for item in report["summaries"]} == {"vector", "graph", "hybrid"}
    for item in report["summaries"]:
        assert item["samples"] == 13 and 0 <= item["answer_correctness"] <= 1
        assert item["latency_p50_ms"] <= item["latency_p95_ms"] <= item["latency_p99_ms"]
    fetched = client.get(f"/api/v1/benchmarks/{report['run_id']}", headers=headers(READER_KEY))
    assert fetched.status_code == 200 and fetched.json()["run_id"] == report["run_id"]


def test_code_explained_allowlist_blocks_other_files(client):
    assert client.get("/api/v1/code/compare", headers=headers(READER_KEY)).status_code == 200
    for module in ("../config", "config", "main.py", "..%2Fconfig"):
        response = client.get(f"/api/v1/code/{module}", headers=headers(READER_KEY))
        assert response.status_code == 404, module


def test_openapi_documents_every_operation_with_summaries(client):
    spec = client.get("/openapi.json").json()
    operations = [op for methods in spec["paths"].values() for op in methods.values()]
    assert len(operations) >= 13
    assert all(op.get("summary") and op.get("tags") for op in operations)
    assert "/api/v1/compare" in spec["paths"] and client.get("/docs").status_code == 200


def test_traces_metrics_and_run_listing_are_queryable(client):
    client.post("/api/v1/corpus/ingest", headers=headers(CONTRIBUTOR_KEY), json=BODY)
    run = client.post(
        "/api/v1/compare", headers=headers(CONTRIBUTOR_KEY), json={**BODY, "question_id": "q12"}
    ).json()
    assert run["trace_id"] and [stage["name"] for stage in run["stages"]] == [
        "retrieve_and_generate",
        "persist",
    ]
    assert all(item["latency_ms"] >= 0 for item in run["results"])
    metrics = client.get("/metrics").text
    assert "p15_compare_runs_total" in metrics and "p15_strategy_seconds_bucket" in metrics
    listed = client.get("/api/v1/runs", headers=headers(READER_KEY)).json()
    assert any(item["run_id"] == run["run_id"] for item in listed)
