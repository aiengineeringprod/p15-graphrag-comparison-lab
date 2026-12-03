"""Hybrid RAG: run vector and graph retrieval, then fuse the two rankings with reciprocal rank fusion."""

from ..contracts import PathStep
from ..llm import ChunkRef
from . import graph_rag, vector_rag
from .base import Retrieval, RetrievalContext

RRF_K = 60


async def retrieve(ctx: RetrievalContext, question: str) -> Retrieval:
    vector = await vector_rag.retrieve(ctx, question)
    graph = await graph_rag.retrieve(ctx, question)
    scores: dict[str, float] = {}
    by_id: dict[str, ChunkRef] = {}
    for ranking in (vector.chunks, graph.chunks):
        for rank, chunk in enumerate(ranking, start=1):
            scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (RRF_K + rank)
            by_id.setdefault(chunk.chunk_id, chunk)
    fused_ids = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))[: ctx.top_k]
    chunks = [
        ChunkRef(chunk_id, by_id[chunk_id].doc_id, by_id[chunk_id].text, round(scores[chunk_id], 6))
        for chunk_id in fused_ids
    ]
    path = [
        *[PathStep(step=f"vector.{step.step}", detail=step.detail) for step in vector.path],
        *[PathStep(step=f"graph.{step.step}", detail=step.detail) for step in graph.path],
        PathStep(
            step="fusion",
            detail=f"reciprocal rank fusion k={RRF_K} over {len(scores)} unique chunks",
        ),
    ]
    return Retrieval(
        chunks=chunks,
        path=path,
        retrieval_calls=vector.retrieval_calls + graph.retrieval_calls,
        hops=graph.hops,
    )
