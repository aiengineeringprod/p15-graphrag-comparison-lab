"""One module per retrieval strategy. Each exposes retrieve(ctx, question) -> Retrieval."""

from ..contracts import StrategyInfo
from . import graph_rag, hybrid_rag, vector_rag
from .base import Retrieval, RetrievalContext

RETRIEVERS = {
    "vector": vector_rag.retrieve,
    "graph": graph_rag.retrieve,
    "hybrid": hybrid_rag.retrieve,
}

STRATEGY_INFO = [
    StrategyInfo(
        name="vector",
        summary="Embed the question and take the nearest chunks from pgvector.",
        uses_embeddings=True,
        uses_graph=False,
    ),
    StrategyInfo(
        name="graph",
        summary="Link entities in the question, walk up to two hops of extracted edges, "
        "and cite the chunks that asserted them.",
        uses_embeddings=False,
        uses_graph=True,
    ),
    StrategyInfo(
        name="hybrid",
        summary="Fuse the vector and graph rankings with reciprocal rank fusion (k=60).",
        uses_embeddings=True,
        uses_graph=True,
    ),
]

__all__ = ["RETRIEVERS", "STRATEGY_INFO", "Retrieval", "RetrievalContext"]
