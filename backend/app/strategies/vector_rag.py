"""Vector RAG: one query embedding, one cosine top-k search in pgvector, tenant filter in SQL."""

from ..contracts import PathStep
from .base import Retrieval, RetrievalContext


async def retrieve(ctx: RetrievalContext, question: str) -> Retrieval:
    [query_vector] = await ctx.embedder.embed([question])
    chunks = await ctx.store.vector_search(ctx.tenant_id, query_vector, ctx.top_k)
    path = [
        PathStep(step="embed_query", detail=f"{ctx.embedder.name}, {len(query_vector)} dimensions"),
        PathStep(
            step="pgvector_search", detail=f"cosine top-{ctx.top_k}, tenant filter applied in SQL"
        ),
    ]
    return Retrieval(chunks=chunks, path=path, retrieval_calls=1, hops=0)
