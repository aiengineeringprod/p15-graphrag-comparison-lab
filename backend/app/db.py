"""Engine creation and idempotent schema setup. Schema lives in code so the app is self-initialising."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

SCHEMA_STATEMENTS = [
    "CREATE EXTENSION IF NOT EXISTS vector",
    """CREATE TABLE IF NOT EXISTS corpus_documents (
        tenant_id text NOT NULL,
        doc_id text NOT NULL,
        title text NOT NULL,
        content_hash text NOT NULL,
        chunk_count integer NOT NULL,
        quarantined_sentences integer NOT NULL DEFAULT 0,
        dataset_version text NOT NULL,
        updated_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (tenant_id, doc_id))""",
    """CREATE TABLE IF NOT EXISTS corpus_chunks (
        tenant_id text NOT NULL,
        chunk_id text NOT NULL,
        doc_id text NOT NULL,
        chunk_index integer NOT NULL,
        body text NOT NULL,
        embedding vector(384) NOT NULL,
        PRIMARY KEY (tenant_id, chunk_id))""",
    "CREATE INDEX IF NOT EXISTS corpus_chunks_embedding_hnsw ON corpus_chunks USING hnsw (embedding vector_cosine_ops)",
    """CREATE TABLE IF NOT EXISTS graph_edges (
        id bigserial PRIMARY KEY,
        tenant_id text NOT NULL,
        subject text NOT NULL,
        predicate text NOT NULL,
        object text NOT NULL,
        chunk_id text NOT NULL,
        doc_id text NOT NULL,
        UNIQUE (tenant_id, subject, predicate, object, chunk_id))""",
    "CREATE INDEX IF NOT EXISTS graph_edges_subject ON graph_edges (tenant_id, subject)",
    "CREATE INDEX IF NOT EXISTS graph_edges_object ON graph_edges (tenant_id, object)",
    """CREATE TABLE IF NOT EXISTS compare_runs (
        run_id uuid PRIMARY KEY,
        tenant_id text NOT NULL,
        caller_id text NOT NULL,
        idempotency_key text NOT NULL,
        request_hash text NOT NULL,
        question text NOT NULL,
        status text NOT NULL,
        result jsonb NOT NULL,
        trace_id text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (tenant_id, idempotency_key))""",
    """CREATE TABLE IF NOT EXISTS benchmark_runs (
        run_id uuid PRIMARY KEY,
        tenant_id text NOT NULL,
        caller_id text NOT NULL,
        status text NOT NULL,
        dataset_version text NOT NULL,
        repeats integer NOT NULL,
        summary jsonb NOT NULL,
        trace_id text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now())""",
]


def create_engine_for(url: str) -> AsyncEngine:
    return create_async_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)


async def initialize_schema(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        for statement in SCHEMA_STATEMENTS:
            await connection.execute(text(statement))


async def vector_extension_ready(engine: AsyncEngine) -> bool:
    async with engine.connect() as connection:
        result = await connection.execute(
            text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        )
        return result.scalar() is not None
