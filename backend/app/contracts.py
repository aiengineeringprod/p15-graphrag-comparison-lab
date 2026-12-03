"""Versioned request and response contracts. Unknown fields are rejected."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

TENANT_PATTERN = r"^[a-z0-9][a-z0-9-]{2,62}$"
CALLER_PATTERN = r"^[A-Za-z0-9_.@-]{1,128}$"
STRATEGIES = ("vector", "graph", "hybrid")
Strategy = Literal["vector", "graph", "hybrid"]
Role = Literal["reader", "contributor"]
WRITE_ROLES = ("contributor",)
# Fault injection is a replay tool for the fixture model only. Azure rejects it.
Fault = Literal["none", "slow_generation", "transient_once", "transient_always", "persist_unknown"]
RunStatus = Literal["completed", "timed_out", "failed", "unknown_outcome"]


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody
    request_id: str


class Principal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tenant_id: str = Field(pattern=TENANT_PATTERN)
    caller_id: str = Field(pattern=CALLER_PATTERN)
    role: Role


class Identified(BaseModel):
    """Tenant and caller in the body must echo the credential. They never select the tenant."""

    model_config = ConfigDict(extra="forbid")
    tenant_id: str = Field(pattern=TENANT_PATTERN, examples=["learning-lab"])
    caller_id: str = Field(pattern=CALLER_PATTERN, examples=["local-engineer"])
    purpose: str = Field(min_length=3, max_length=200, examples=["Compare retrieval strategies"])


class IngestRequest(Identified):
    dataset_version: str = Field(default="benchmark-v1", examples=["benchmark-v1"])


class IngestResponse(BaseModel):
    outcome: Literal["created", "updated", "unchanged"]
    dataset_version: str
    documents: int
    chunks: int
    edges: int
    quarantined_sentences: int
    content_hash: str


class CompareRequest(Identified):
    question_id: str | None = Field(default=None, max_length=32, examples=["q05"])
    question: str | None = Field(
        default=None,
        min_length=3,
        max_length=500,
        examples=["Which company acquired the supplier of Veldt Robotics?"],
    )
    strategies: list[Strategy] = Field(
        default_factory=lambda: list(STRATEGIES), min_length=1, max_length=3
    )
    top_k: int = Field(default=4, ge=1, le=8)
    deadline_ms: int = Field(default=2000, ge=100, le=10000)
    token_budget: int = Field(default=2000, ge=200, le=8000)
    fault: Fault = "none"

    @model_validator(mode="after")
    def one_question_source(self) -> "CompareRequest":
        if (self.question_id is None) == (self.question is None):
            raise ValueError("Provide exactly one of question_id or question")
        if len(set(self.strategies)) != len(self.strategies):
            raise ValueError("strategies must be unique")
        return self


class Citation(BaseModel):
    chunk_id: str
    doc_id: str
    score: float


class PathStep(BaseModel):
    step: str
    detail: str


class StrategyMetrics(BaseModel):
    # Gold-based fields are None for free-text questions, which have no gold answer.
    answer_correct: bool | None
    citation_precision: float | None = Field(default=None, ge=0, le=1)
    citation_recall: float | None = Field(default=None, ge=0, le=1)
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    retrieval_calls: int
    hops: int
    attempts: int
    budget_trimmed: bool


class StrategyResult(BaseModel):
    strategy: Strategy
    status: RunStatus
    error_code: str | None = None
    answer: str
    abstained: bool
    citations: list[Citation]
    retrieval_path: list[PathStep]
    latency_ms: float
    metrics: StrategyMetrics | None = None


class StageTiming(BaseModel):
    name: str
    duration_ms: float


class CompareResult(BaseModel):
    run_id: str
    status: Literal["completed", "timed_out", "failed", "unknown_outcome", "mixed"]
    replayed: bool
    idempotency_key: str
    tenant_id: str
    question_id: str | None
    question: str
    answerable: bool | None
    dataset_version: str
    fixture_model: str
    stages: list[StageTiming]
    results: list[StrategyResult]
    trace_id: str
    created_at: str


class RunSummary(BaseModel):
    run_id: str
    status: str
    question: str
    created_at: str
    idempotency_key: str


class BenchmarkRequest(Identified):
    repeats: int = Field(default=3, ge=1, le=5)
    strategies: list[Strategy] = Field(
        default_factory=lambda: list(STRATEGIES), min_length=1, max_length=3
    )
    top_k: int = Field(default=4, ge=1, le=8)
    token_budget: int = Field(default=2000, ge=200, le=8000)


class StrategySummary(BaseModel):
    strategy: Strategy
    samples: int
    answer_correctness: float
    citation_precision: float
    citation_recall: float
    abstention_accuracy: float
    latency_p50_ms: float
    latency_p95_ms: float
    latency_p99_ms: float
    mean_total_tokens: float
    total_cost_usd: float


class BenchmarkReport(BaseModel):
    run_id: str
    status: Literal["completed"]
    dataset_version: str
    dataset_sha256: str
    questions: int
    repeats: int
    fixture_model: str
    timing_basis: str
    summaries: list[StrategySummary]
    created_at: str


class DatasetQuestion(BaseModel):
    question_id: str
    text: str
    category: str
    answerable: bool
    gold_docs: list[str]


class DatasetView(BaseModel):
    version: str
    sha256: str
    documents: int
    entities: int
    questions: list[DatasetQuestion]


class StrategyInfo(BaseModel):
    name: Strategy
    summary: str
    uses_embeddings: bool
    uses_graph: bool
