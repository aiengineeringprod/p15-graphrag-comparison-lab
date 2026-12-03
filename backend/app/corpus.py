"""Corpus ingestion (load, chunk, quarantine, embed, extract graph, store) and tenant-scoped reads.

Ingestion is idempotent: each document has a tenant-keyed content hash. Unchanged documents are
skipped, and the whole ingest runs in one transaction serialised per tenant by an advisory lock.
"""

import hashlib
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from .dataset import Dataset
from .embeddings import Embedder
from .graph_extract import Edge, Gazetteer, extract_edges
from .llm import ChunkRef
from .text import is_injection, paragraphs, sentences


@dataclass(frozen=True)
class PreparedDocument:
    doc_id: str
    title: str
    content_hash: str
    chunks: list[tuple[str, int, str]]  # (chunk_id, index, body)
    vectors: list[list[float]]
    edges: list[tuple[Edge, str]]  # (edge, chunk_id)
    quarantined: int


@dataclass(frozen=True)
class IngestOutcome:
    outcome: str
    documents: int
    chunks: int
    edges: int
    quarantined_sentences: int
    content_hash: str


def vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{value:.8f}" for value in vector) + "]"


def document_hash(tenant_id: str, doc_id: str, body: str) -> str:
    return hashlib.sha256(f"{tenant_id}\n{doc_id}\n{body}".encode()).hexdigest()


def prepare_documents(
    tenant_id: str, dataset: Dataset, gazetteer: Gazetteer
) -> list[tuple[str, str, str, list[tuple[str, int, str]], int, list[tuple[Edge, str]]]]:
    prepared = []
    for document in dataset.documents:
        chunks: list[tuple[str, int, str]] = []
        edges: list[tuple[Edge, str]] = []
        quarantined = 0
        for index, paragraph in enumerate(paragraphs(document.text)):
            kept = []
            for sentence in sentences(paragraph):
                if is_injection(sentence):
                    quarantined += 1  # untrusted instruction text: never indexed, never cited
                    continue
                kept.append(sentence)
                edges_here = extract_edges(sentence, gazetteer)
                chunk_id = f"{document.doc_id}#p{index + 1}"
                edges.extend((edge, chunk_id) for edge in edges_here)
            if kept:
                chunk_id = f"{document.doc_id}#p{index + 1}"
                chunks.append((chunk_id, index, " ".join(kept)))
        prepared.append(
            (
                document.doc_id,
                document.title,
                document_hash(tenant_id, document.doc_id, document.text),
                chunks,
                quarantined,
                edges,
            )
        )
    return prepared


class CorpusStore:
    def __init__(self, engine: AsyncEngine, embedder: Embedder, gazetteer: Gazetteer):
        self._engine = engine
        self._embedder = embedder
        self._gazetteer = gazetteer

    async def ingest(self, tenant_id: str, dataset: Dataset) -> IngestOutcome:
        prepared_raw = prepare_documents(tenant_id, dataset, self._gazetteer)
        all_chunks = [chunk for item in prepared_raw for chunk in item[3]]
        vectors = (
            await self._embedder.embed([body for _, _, body in all_chunks]) if all_chunks else []
        )
        vector_by_chunk = {
            chunk[0]: vector for chunk, vector in zip(all_chunks, vectors, strict=True)
        }

        async with self._engine.begin() as connection:
            await connection.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:tenant))"), {"tenant": tenant_id}
            )
            rows = await connection.execute(
                text("SELECT doc_id, content_hash FROM corpus_documents WHERE tenant_id = :tenant"),
                {"tenant": tenant_id},
            )
            stored = {row.doc_id: row.content_hash for row in rows}
            changed = [item for item in prepared_raw if stored.get(item[0]) != item[2]]
            if changed:
                for doc_id, title, content_hash, chunks, quarantined, edges in changed:
                    await self._replace_document(
                        connection,
                        tenant_id,
                        dataset.version,
                        doc_id,
                        title,
                        content_hash,
                        chunks,
                        quarantined,
                        edges,
                        vector_by_chunk,
                    )
        outcome = "unchanged" if not changed else ("created" if not stored else "updated")
        total_chunks = sum(len(item[3]) for item in prepared_raw)
        total_edges = sum(len(item[5]) for item in prepared_raw)
        quarantined_total = sum(item[4] for item in prepared_raw)
        corpus_hash = hashlib.sha256(f"{tenant_id}\n{dataset.sha256}".encode()).hexdigest()
        return IngestOutcome(
            outcome, len(prepared_raw), total_chunks, total_edges, quarantined_total, corpus_hash
        )

    async def _replace_document(
        self,
        connection,
        tenant_id,
        version,
        doc_id,
        title,
        content_hash,
        chunks,
        quarantined,
        edges,
        vector_by_chunk,
    ) -> None:
        params = {"tenant": tenant_id, "doc": doc_id}
        await connection.execute(
            text("DELETE FROM graph_edges WHERE tenant_id = :tenant AND doc_id = :doc"), params
        )
        await connection.execute(
            text("DELETE FROM corpus_chunks WHERE tenant_id = :tenant AND doc_id = :doc"), params
        )
        for chunk_id, index, body in chunks:
            await connection.execute(
                text("""INSERT INTO corpus_chunks (tenant_id, chunk_id, doc_id, chunk_index, body, embedding)
                        VALUES (:tenant, :chunk, :doc, :index, :body, CAST(:embedding AS vector))"""),
                {
                    "tenant": tenant_id,
                    "chunk": chunk_id,
                    "doc": doc_id,
                    "index": index,
                    "body": body,
                    "embedding": vector_literal(vector_by_chunk[chunk_id]),
                },
            )
        for edge, chunk_id in edges:
            await connection.execute(
                text("""INSERT INTO graph_edges (tenant_id, subject, predicate, object, chunk_id, doc_id)
                        VALUES (:tenant, :subject, :predicate, :object, :chunk, :doc)
                        ON CONFLICT DO NOTHING"""),
                {
                    "tenant": tenant_id,
                    "subject": edge.subject,
                    "predicate": edge.predicate,
                    "object": edge.obj,
                    "chunk": chunk_id,
                    "doc": doc_id,
                },
            )
        await connection.execute(
            text("""INSERT INTO corpus_documents (tenant_id, doc_id, title, content_hash, chunk_count,
                        quarantined_sentences, dataset_version, updated_at)
                    VALUES (:tenant, :doc, :title, :hash, :count, :quarantined, :version, now())
                    ON CONFLICT (tenant_id, doc_id) DO UPDATE SET title = EXCLUDED.title,
                        content_hash = EXCLUDED.content_hash, chunk_count = EXCLUDED.chunk_count,
                        quarantined_sentences = EXCLUDED.quarantined_sentences,
                        dataset_version = EXCLUDED.dataset_version, updated_at = now()"""),
            {
                "tenant": tenant_id,
                "doc": doc_id,
                "title": title,
                "hash": content_hash,
                "count": len(chunks),
                "quarantined": quarantined,
                "version": version,
            },
        )

    async def has_corpus(self, tenant_id: str) -> bool:
        async with self._engine.connect() as connection:
            result = await connection.execute(
                text("SELECT 1 FROM corpus_documents WHERE tenant_id = :tenant LIMIT 1"),
                {"tenant": tenant_id},
            )
            return result.first() is not None

    async def documents(self, tenant_id: str) -> list[dict]:
        async with self._engine.connect() as connection:
            result = await connection.execute(
                text("""SELECT doc_id, title, chunk_count, quarantined_sentences, dataset_version
                        FROM corpus_documents WHERE tenant_id = :tenant ORDER BY doc_id"""),
                {"tenant": tenant_id},
            )
            return [dict(row._mapping) for row in result]

    async def vector_search(
        self, tenant_id: str, vector: list[float], limit: int
    ) -> list[ChunkRef]:
        literal = vector_literal(vector)
        async with self._engine.connect() as connection:
            result = await connection.execute(
                text("""SELECT chunk_id, doc_id, body,
                            1 - (embedding <=> CAST(:query AS vector)) AS score
                        FROM corpus_chunks
                        WHERE tenant_id = :tenant
                        ORDER BY embedding <=> CAST(:query AS vector), chunk_id
                        LIMIT :limit"""),
                {"tenant": tenant_id, "query": literal, "limit": limit},
            )
            return [
                ChunkRef(row.chunk_id, row.doc_id, row.body, round(float(row.score), 4))
                for row in result
            ]

    async def edges_touching(
        self, tenant_id: str, nodes: list[str], predicates: set[str] | None = None
    ) -> list[tuple[Edge, str, str]]:
        """Returns (edge, chunk_id, doc_id) for every edge incident to one of the nodes."""
        if not nodes:
            return []
        params: dict = {"tenant": tenant_id, "nodes": list(nodes)}
        predicate_filter = ""
        if predicates:
            predicate_filter = " AND predicate = ANY(:predicates)"
            params["predicates"] = sorted(predicates)
        async with self._engine.connect() as connection:
            result = await connection.execute(
                text(
                    """SELECT subject, predicate, object, chunk_id, doc_id FROM graph_edges
                        WHERE tenant_id = :tenant AND (subject = ANY(:nodes) OR object = ANY(:nodes))"""
                    + predicate_filter
                    + """
                        ORDER BY subject, predicate, object, chunk_id"""
                ),
                params,
            )
            return [
                (Edge(row.subject, row.predicate, row.object), row.chunk_id, row.doc_id)
                for row in result
            ]

    async def chunks_by_ids(self, tenant_id: str, chunk_ids: list[str]) -> dict[str, ChunkRef]:
        if not chunk_ids:
            return {}
        async with self._engine.connect() as connection:
            result = await connection.execute(
                text(
                    "SELECT chunk_id, doc_id, body FROM corpus_chunks WHERE tenant_id = :tenant AND chunk_id = ANY(:ids)"
                ),
                {"tenant": tenant_id, "ids": list(chunk_ids)},
            )
            return {
                row.chunk_id: ChunkRef(row.chunk_id, row.doc_id, row.body, 0.0) for row in result
            }
