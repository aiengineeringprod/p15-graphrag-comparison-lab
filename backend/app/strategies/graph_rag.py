"""Graph RAG: gazetteer entity linking, then a bounded breadth-first walk over stored edges.

Each chunk is scored by the hops of the edges that cite it (1/hop). When the question names a
relation (see RELATION_CUES), only edges with that predicate are walked. Only chunks that asserted
an edge on the walk are cited, so every citation has a stated relation behind it.
"""

from ..contracts import PathStep
from ..graph_extract import active_predicates
from ..llm import ChunkRef
from .base import Retrieval, RetrievalContext

MAX_HOPS = 2


async def retrieve(ctx: RetrievalContext, question: str) -> Retrieval:
    seeds = sorted(ctx.gazetteer.entities_in(question))
    path = [PathStep(step="entity_linking", detail=f"matched: {', '.join(seeds) or 'none'}")]
    if not seeds:
        path.append(
            PathStep(
                step="no_seed", detail="no known entity in the question, so the graph is not walked"
            )
        )
        return Retrieval(chunks=[], path=path, retrieval_calls=0, hops=0)

    named = active_predicates(question) or None
    frontier = set(seeds)
    visited = set(seeds)
    scores: dict[str, float] = {}
    seen_edges: set[tuple[str, str, str, str]] = set()
    calls = 0
    hops_used = 0
    for hop in range(1, MAX_HOPS + 1):
        incident = await ctx.store.edges_touching(ctx.tenant_id, sorted(frontier), predicates=named)
        calls += 1
        new_steps = []
        new_nodes: set[str] = set()
        for edge, chunk_id, _doc_id in incident:
            key = (edge.subject, edge.predicate, edge.obj, chunk_id)
            if key in seen_edges:
                continue
            seen_edges.add(key)
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / hop
            new_steps.append(f"{edge.subject} -{edge.predicate}-> {edge.obj}")
            for node in (edge.subject, edge.obj):
                if node not in visited:
                    new_nodes.add(node)
        if not new_steps:
            break
        hops_used = hop
        path.append(PathStep(step=f"hop_{hop}", detail="; ".join(sorted(set(new_steps)))))
        visited |= new_nodes
        frontier = new_nodes
        if not frontier:
            break

    ranked_ids = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))[: ctx.top_k]
    rows = await ctx.store.chunks_by_ids(ctx.tenant_id, ranked_ids)
    chunks = [
        ChunkRef(chunk_id, rows[chunk_id].doc_id, rows[chunk_id].text, round(scores[chunk_id], 4))
        for chunk_id in ranked_ids
        if chunk_id in rows
    ]
    path.append(
        PathStep(step="rank", detail=f"{len(scores)} candidate chunks, top-{ctx.top_k} kept")
    )
    return Retrieval(chunks=chunks, path=path, retrieval_calls=calls, hops=hops_used)
