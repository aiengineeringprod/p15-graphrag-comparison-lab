"""Persistence for compare runs (idempotent by key) and benchmark summaries. Every read is tenant-scoped."""

import json
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


class RunStore:
    def __init__(self, engine: AsyncEngine):
        self._engine = engine

    async def find_compare(self, tenant_id: str, idempotency_key: str) -> dict | None:
        async with self._engine.connect() as connection:
            result = await connection.execute(
                text("""SELECT run_id, request_hash, result FROM compare_runs
                        WHERE tenant_id = :tenant AND idempotency_key = :key"""),
                {"tenant": tenant_id, "key": idempotency_key},
            )
            row = result.first()
            return (
                None
                if row is None
                else {
                    "run_id": str(row.run_id),
                    "request_hash": row.request_hash,
                    "result": row.result,
                }
            )

    async def save_compare(
        self,
        *,
        run_id: str,
        tenant_id: str,
        caller_id: str,
        idempotency_key: str,
        request_hash: str,
        question: str,
        status: str,
        result: dict,
        trace_id: str,
    ) -> bool:
        """Insert once. Returns False when a concurrent writer already owns the key."""
        async with self._engine.begin() as connection:
            inserted = await connection.execute(
                text("""INSERT INTO compare_runs (run_id, tenant_id, caller_id, idempotency_key, request_hash,
                            question, status, result, trace_id)
                        VALUES (:run_id, :tenant, :caller, :key, :hash, :question, :status,
                            CAST(:result AS jsonb), :trace)
                        ON CONFLICT (tenant_id, idempotency_key) DO NOTHING
                        RETURNING run_id"""),
                {
                    "run_id": uuid.UUID(run_id),
                    "tenant": tenant_id,
                    "caller": caller_id,
                    "key": idempotency_key,
                    "hash": request_hash,
                    "question": question,
                    "status": status,
                    "result": json.dumps(result),
                    "trace": trace_id,
                },
            )
            return inserted.first() is not None

    async def list_compare(self, tenant_id: str, limit: int = 50) -> list[dict]:
        async with self._engine.connect() as connection:
            result = await connection.execute(
                text("""SELECT run_id, status, question, idempotency_key, created_at FROM compare_runs
                        WHERE tenant_id = :tenant ORDER BY created_at DESC LIMIT :limit"""),
                {"tenant": tenant_id, "limit": limit},
            )
            return [
                {
                    "run_id": str(row.run_id),
                    "status": row.status,
                    "question": row.question,
                    "idempotency_key": row.idempotency_key,
                    "created_at": row.created_at.isoformat(),
                }
                for row in result
            ]

    async def get_compare(self, tenant_id: str, run_id: str) -> dict | None:
        try:
            parsed = uuid.UUID(run_id)
        except ValueError:
            return None
        async with self._engine.connect() as connection:
            result = await connection.execute(
                text("SELECT result FROM compare_runs WHERE tenant_id = :tenant AND run_id = :run"),
                {"tenant": tenant_id, "run": parsed},
            )
            row = result.first()
            return None if row is None else row.result

    async def save_benchmark(
        self,
        *,
        run_id: str,
        tenant_id: str,
        caller_id: str,
        dataset_version: str,
        repeats: int,
        summary: dict,
        trace_id: str,
    ) -> None:
        async with self._engine.begin() as connection:
            await connection.execute(
                text("""INSERT INTO benchmark_runs (run_id, tenant_id, caller_id, status, dataset_version,
                            repeats, summary, trace_id)
                        VALUES (:run_id, :tenant, :caller, 'completed', :version, :repeats,
                            CAST(:summary AS jsonb), :trace)"""),
                {
                    "run_id": uuid.UUID(run_id),
                    "tenant": tenant_id,
                    "caller": caller_id,
                    "version": dataset_version,
                    "repeats": repeats,
                    "summary": json.dumps(summary),
                    "trace": trace_id,
                },
            )

    async def get_benchmark(self, tenant_id: str, run_id: str) -> dict | None:
        try:
            parsed = uuid.UUID(run_id)
        except ValueError:
            return None
        async with self._engine.connect() as connection:
            result = await connection.execute(
                text(
                    "SELECT summary FROM benchmark_runs WHERE tenant_id = :tenant AND run_id = :run"
                ),
                {"tenant": tenant_id, "run": parsed},
            )
            row = result.first()
            return None if row is None else row.summary
