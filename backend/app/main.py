"""FastAPI entry point: authentication, roles, routes, error envelope and OpenAPI metadata."""

import hmac
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.security import APIKeyHeader
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.exc import SQLAlchemyError

from .benchmark import run_benchmark
from .compare import Services, execute_compare
from .config import SERVICE_VERSION, Settings
from .contracts import (
    BenchmarkReport,
    BenchmarkRequest,
    CompareRequest,
    CompareResult,
    DatasetQuestion,
    DatasetView,
    DomainError,
    ErrorResponse,
    IngestRequest,
    IngestResponse,
    Principal,
    RunSummary,
    StrategyInfo,
)
from .corpus import CorpusStore
from .dataset import Dataset, default_dataset
from .db import create_engine_for, initialize_schema, vector_extension_ready
from .graph_extract import Gazetteer
from .providers import build_chat_model, build_embedder
from .runs import RunStore
from .strategies import STRATEGY_INFO
from .telemetry import configure_tracing

logger = logging.getLogger("p15")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
APP_ROOT = Path(__file__).resolve().parent
# Allowlist for the Code Explained page. Nothing outside this map is readable.
CODE_MODULES: dict[str, str] = {
    "compare": "compare.py",
    "corpus": "corpus.py",
    "graph_extract": "graph_extract.py",
    "vector_rag": "strategies/vector_rag.py",
    "graph_rag": "strategies/graph_rag.py",
    "hybrid_rag": "strategies/hybrid_rag.py",
    "answer_correctness": "metrics/answer_correctness.py",
    "citation_precision": "metrics/citation_precision.py",
    "citation_recall": "metrics/citation_recall.py",
    "latency": "metrics/latency.py",
    "llm": "llm.py",
    "main": "main.py",
}
COMPARE_EXAMPLE = {
    "tenant_id": "learning-lab",
    "caller_id": "local-engineer",
    "purpose": "Compare strategies on q05",
    "question_id": "q05",
    "strategies": ["vector", "graph", "hybrid"],
    "top_k": 4,
    "deadline_ms": 2000,
    "token_budget": 2000,
    "fault": "none",
}


async def authenticate(
    request: Request, key: Annotated[str | None, Depends(api_key_header)]
) -> Principal:
    if key:
        for configured, principal in request.app.state.settings.auth_keys.items():
            if hmac.compare_digest(key, configured):
                return principal
    raise DomainError(401, "AUTHENTICATION_REQUIRED", "Provide a valid X-API-Key")


def require_writer(principal: Principal) -> None:
    if principal.role not in ("contributor",):
        raise DomainError(403, "ROLE_REQUIRED", "This action requires the contributor role")


def check_identity(body_tenant: str, body_caller: str, principal: Principal) -> None:
    if body_tenant != principal.tenant_id or body_caller != principal.caller_id:
        raise DomainError(403, "IDENTITY_MISMATCH", "Tenant and caller must match the credential")


Identity = Annotated[Principal, Depends(authenticate)]
OptionalIdempotencyKey = Annotated[
    str | None,
    Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=128,
        pattern=r"^[\w.-]+$",
        description="Reuse the same key to replay a run. Reusing it with a different body is a conflict.",
    ),
]


def services(request: Request) -> Services:
    return request.app.state.services


def create_app(
    settings: Settings | None = None, dataset: Dataset | None = None, embedder=None, model=None
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configured = settings or Settings.from_env()
        loaded = dataset or default_dataset()
        engine = create_engine_for(configured.database_url)
        active_embedder = embedder or build_embedder(configured)
        gazetteer = Gazetteer(loaded)
        active_model = model or build_chat_model(configured, gazetteer)
        app.state.settings = configured
        app.state.engine = engine
        app.state.services = Services(
            settings=configured,
            dataset=loaded,
            gazetteer=gazetteer,
            embedder=active_embedder,
            model=active_model,
            corpus=CorpusStore(engine, active_embedder, gazetteer),
            runs=RunStore(engine),
        )
        tracing = configure_tracing()
        try:
            await initialize_schema(engine)
            yield
        finally:
            await engine.dispose()
            for adapter in (active_embedder, active_model):
                if hasattr(adapter, "aclose"):
                    await adapter.aclose()
            if tracing:
                tracing.shutdown()

    app = FastAPI(
        title="P15 | GraphRAG Comparison Lab",
        version=SERVICE_VERSION,
        description=(
            "Runs the same questions through vector RAG, graph RAG and hybrid RAG on one fixed dataset, "
            "and compares answer, citations, latency and token cost. Every request requires X-API-Key; "
            "tenant and role come from the credential. The default fixture model is deterministic and "
            "offline, so benchmark numbers describe this harness, not Azure OpenAI."
        ),
        lifespan=lifespan,
        responses={code: {"model": ErrorResponse} for code in (400, 401, 403, 404, 409, 422, 503)},
        swagger_ui_parameters={"persistAuthorization": False},
        openapi_tags=[
            {"name": "Operations", "description": "Liveness, readiness and metrics."},
            {
                "name": "Corpus",
                "description": "Load the fixed benchmark corpus into pgvector and the graph tables.",
            },
            {
                "name": "Comparison",
                "description": "Run one question through each strategy, or the full benchmark.",
            },
            {
                "name": "Reference",
                "description": "Dataset, strategy descriptions and allowlisted source code.",
            },
        ],
    )

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    def error_response(request: Request, status: int, code: str, message: str):
        return JSONResponse(
            status_code=status,
            content={
                "error": {"code": code, "message": message},
                "request_id": getattr(request.state, "request_id", str(uuid4())),
            },
        )

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        logger.warning("request_rejected code=%s request_id=%s", exc.code, request.state.request_id)
        return error_response(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Never echo request values: they can contain personal data or injected text.
        fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())
        return error_response(request, 422, "VALIDATION_FAILED", f"Invalid fields: {fields}")

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        logger.error(
            "database_failed type=%s request_id=%s", type(exc).__name__, request.state.request_id
        )
        return error_response(
            request, 503, "DATABASE_UNAVAILABLE", "Database unavailable; retry later"
        )

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        logger.error(
            "request_failed type=%s request_id=%s", type(exc).__name__, request.state.request_id
        )
        return error_response(request, 500, "INTERNAL_FAILURE", "See server logs using request_id")

    @app.get("/health/live", tags=["Operations"], summary="Process liveness")
    async def live() -> dict[str, str]:
        return {"status": "alive", "version": SERVICE_VERSION}

    @app.get("/health/ready", tags=["Operations"], summary="Database and pgvector readiness")
    async def ready(request: Request) -> dict[str, str]:
        try:
            if not await vector_extension_ready(request.app.state.engine):
                raise DomainError(
                    503, "DEPENDENCY_UNAVAILABLE", "pgvector extension is not installed"
                )
        except SQLAlchemyError as failure:
            raise DomainError(503, "DATABASE_UNAVAILABLE", "Database unavailable") from failure
        return {"status": "ready", "version": SERVICE_VERSION}

    @app.get(
        "/metrics",
        tags=["Operations"],
        summary="Prometheus metrics",
        response_class=PlainTextResponse,
    )
    async def metrics() -> PlainTextResponse:
        return PlainTextResponse(generate_latest().decode(), media_type=CONTENT_TYPE_LATEST)

    @app.get(
        "/api/v1/session",
        tags=["Reference"],
        summary="Tenant, caller and role behind the API key",
        response_model=Principal,
    )
    async def session(principal: Identity) -> Principal:
        return principal

    @app.get(
        "/api/v1/strategies",
        tags=["Reference"],
        summary="Describe the three retrieval strategies",
        response_model=list[StrategyInfo],
    )
    async def strategies(_: Identity) -> list[StrategyInfo]:
        return STRATEGY_INFO

    @app.get(
        "/api/v1/dataset",
        tags=["Reference"],
        summary="Fixed benchmark dataset metadata and questions",
        response_model=DatasetView,
    )
    async def dataset_view(request: Request, _: Identity) -> DatasetView:
        loaded = services(request).dataset
        return DatasetView(
            version=loaded.version,
            sha256=loaded.sha256,
            documents=len(loaded.documents),
            entities=len(loaded.entities),
            questions=[
                DatasetQuestion(
                    question_id=q.question_id,
                    text=q.text,
                    category=q.category,
                    answerable=q.answerable,
                    gold_docs=q.gold_docs,
                )
                for q in loaded.questions
            ],
        )

    @app.post(
        "/api/v1/corpus/ingest",
        tags=["Corpus"],
        summary="Ingest the benchmark corpus (idempotent)",
        response_model=IngestResponse,
        responses={403: {"model": ErrorResponse}},
    )
    async def ingest(request: Request, body: IngestRequest, principal: Identity) -> IngestResponse:
        check_identity(body.tenant_id, body.caller_id, principal)
        require_writer(principal)
        svc = services(request)
        if body.dataset_version != svc.dataset.version:
            raise DomainError(422, "VALIDATION_FAILED", "Unknown dataset_version")
        outcome = await svc.corpus.ingest(principal.tenant_id, svc.dataset)
        return IngestResponse(
            outcome=outcome.outcome,
            dataset_version=svc.dataset.version,
            documents=outcome.documents,
            chunks=outcome.chunks,
            edges=outcome.edges,
            quarantined_sentences=outcome.quarantined_sentences,
            content_hash=outcome.content_hash,
        )

    @app.get(
        "/api/v1/corpus", tags=["Corpus"], summary="Documents ingested for the caller's tenant"
    )
    async def corpus(request: Request, principal: Identity) -> dict:
        documents = await services(request).corpus.documents(principal.tenant_id)
        return {"tenant_id": principal.tenant_id, "documents": documents}

    @app.post(
        "/api/v1/compare",
        tags=["Comparison"],
        summary="Compare vector, graph and hybrid retrieval for one question",
        response_model=CompareResult,
        status_code=200,
        responses={
            202: {
                "model": CompareResult,
                "description": "Stored, but the acknowledgement was lost. "
                "Reconcile by replaying the same Idempotency-Key.",
            },
            403: {"model": ErrorResponse},
            404: {"model": ErrorResponse},
            409: {"model": ErrorResponse},
        },
    )
    async def compare(
        request: Request,
        body: CompareRequest,
        principal: Identity,
        idempotency_key: OptionalIdempotencyKey = None,
    ) -> JSONResponse:
        check_identity(body.tenant_id, body.caller_id, principal)
        require_writer(principal)
        result, status = await execute_compare(services(request), body, principal, idempotency_key)
        return JSONResponse(status_code=status, content=result.model_dump(mode="json"))

    @app.get(
        "/api/v1/runs",
        tags=["Comparison"],
        summary="Recent compare runs for the caller's tenant",
        response_model=list[RunSummary],
    )
    async def list_runs(request: Request, principal: Identity) -> list[RunSummary]:
        rows = await services(request).runs.list_compare(principal.tenant_id)
        return [RunSummary(**row) for row in rows]

    @app.get(
        "/api/v1/runs/{run_id}",
        tags=["Comparison"],
        summary="One compare run, with evidence and metrics",
        response_model=CompareResult,
        responses={404: {"model": ErrorResponse}},
    )
    async def get_run(request: Request, run_id: str, principal: Identity) -> CompareResult:
        stored = await services(request).runs.get_compare(principal.tenant_id, run_id)
        if stored is None:
            raise DomainError(404, "RUN_NOT_FOUND", "No run with this id for the caller's tenant")
        return CompareResult.model_validate({**stored, "replayed": True})

    @app.post(
        "/api/v1/benchmarks",
        tags=["Comparison"],
        summary="Run the full benchmark and summarise metrics",
        response_model=BenchmarkReport,
        status_code=201,
        responses={409: {"model": ErrorResponse}},
    )
    async def benchmark(
        request: Request, body: BenchmarkRequest, principal: Identity
    ) -> BenchmarkReport:
        check_identity(body.tenant_id, body.caller_id, principal)
        require_writer(principal)
        return await run_benchmark(services(request), body, principal)

    @app.get(
        "/api/v1/benchmarks/{run_id}",
        tags=["Comparison"],
        summary="One stored benchmark report",
        response_model=BenchmarkReport,
        responses={404: {"model": ErrorResponse}},
    )
    async def get_benchmark(request: Request, run_id: str, principal: Identity) -> BenchmarkReport:
        summary = await services(request).runs.get_benchmark(principal.tenant_id, run_id)
        if summary is None:
            raise DomainError(
                404, "RUN_NOT_FOUND", "No benchmark with this id for the caller's tenant"
            )
        return BenchmarkReport.model_validate(summary)

    @app.get(
        "/api/v1/code/{module}", tags=["Reference"], summary="Read one allowlisted backend module"
    )
    async def code(module: str, _: Identity) -> dict[str, str]:
        relative = CODE_MODULES.get(module)
        if relative is None:
            raise DomainError(
                404, "MODULE_NOT_ALLOWED", "This module is not on the Code Explained allowlist"
            )
        return {
            "module": module,
            "path": f"backend/app/{relative}",
            "source": (APP_ROOT / relative).read_text(encoding="utf-8"),
        }

    return app


app = create_app()
