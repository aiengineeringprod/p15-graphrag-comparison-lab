"""Shared retrieval contract. A strategy returns ranked chunks plus the path it took."""

from dataclasses import dataclass, field

from ..contracts import PathStep
from ..corpus import CorpusStore
from ..embeddings import Embedder
from ..graph_extract import Gazetteer
from ..llm import ChunkRef


@dataclass(frozen=True)
class RetrievalContext:
    tenant_id: str
    store: CorpusStore
    embedder: Embedder
    gazetteer: Gazetteer
    top_k: int


@dataclass(frozen=True)
class Retrieval:
    chunks: list[ChunkRef]
    path: list[PathStep] = field(default_factory=list)
    retrieval_calls: int = 0
    hops: int = 0
