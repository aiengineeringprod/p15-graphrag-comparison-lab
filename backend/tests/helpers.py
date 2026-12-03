"""Shared test doubles. FakeCorpus and FakeRuns mirror the SQL stores in memory, using the real
ingestion preparation, so unit tests exercise real chunking, extraction and retrieval logic."""

from dataclasses import dataclass, field

from app.config import Settings
from app.contracts import Principal
from app.corpus import prepare_documents
from app.dataset import Dataset, default_dataset
from app.embeddings import FixtureEmbedder, fixture_vector
from app.graph_extract import Edge, Gazetteer
from app.llm import ChunkRef, FixtureModel

TENANT_A = "tenant-a"
TENANT_B = "tenant-b"
CONTRIBUTOR_KEY = "contributor-key-" + "x" * 40
READER_KEY = "reader-key-" + "y" * 40
OTHER_TENANT_KEY = "other-tenant-key-" + "z" * 40
AUTH_KEYS = {
    CONTRIBUTOR_KEY: {"tenant_id": TENANT_A, "caller_id": "alice", "role": "contributor"},
    READER_KEY: {"tenant_id": TENANT_A, "caller_id": "rita", "role": "reader"},
    OTHER_TENANT_KEY: {"tenant_id": TENANT_B, "caller_id": "bob", "role": "contributor"},
}


def make_settings(
    database_url: str = "postgresql+asyncpg://unused", provider: str = "fixture"
) -> Settings:
    return Settings(
        database_url=database_url,
        auth_keys={key: Principal.model_validate(value) for key, value in AUTH_KEYS.items()},
        provider=provider,
        model_max_retries=2,
    )


def principal_for(
    tenant: str = TENANT_A, role: str = "contributor", caller: str = "alice"
) -> Principal:
    return Principal(tenant_id=tenant, caller_id=caller, role=role)


@dataclass
class FakeCorpus:
    dataset: Dataset = field(default_factory=default_dataset)
    tenant: str = TENANT_A
    chunks: dict[str, ChunkRef] = field(default_factory=dict)
    vectors: dict[str, list[float]] = field(default_factory=dict)
    edges: list[tuple[Edge, str, str]] = field(default_factory=list)
    documents_by_tenant: dict[str, list[dict]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        gazetteer = Gazetteer(self.dataset)
        for doc_id, title, _hash, chunks, quarantined, edges in prepare_documents(
            self.tenant, self.dataset, gazetteer
        ):
            for chunk_id, _index, body in chunks:
                self.chunks[chunk_id] = ChunkRef(chunk_id, doc_id, body, 0.0)
                self.vectors[chunk_id] = fixture_vector(body, 384)
            self.edges.extend((edge, chunk_id, doc_id) for edge, chunk_id in edges)
            self.documents_by_tenant.setdefault(self.tenant, []).append(
                {
                    "doc_id": doc_id,
                    "title": title,
                    "chunk_count": len(chunks),
                    "quarantined_sentences": quarantined,
                    "dataset_version": self.dataset.version,
                }
            )

    async def has_corpus(self, tenant_id: str) -> bool:
        return tenant_id == self.tenant

    async def documents(self, tenant_id: str) -> list[dict]:
        return self.documents_by_tenant.get(tenant_id, [])

    async def vector_search(
        self, tenant_id: str, vector: list[float], limit: int
    ) -> list[ChunkRef]:
        if tenant_id != self.tenant:
            return []
        scored = []
        for chunk_id, chunk in self.chunks.items():
            score = sum(a * b for a, b in zip(vector, self.vectors[chunk_id], strict=True))
            scored.append(ChunkRef(chunk_id, chunk.doc_id, chunk.text, round(score, 4)))
        scored.sort(key=lambda item: (-item.score, item.chunk_id))
        return scored[:limit]

    async def edges_touching(self, tenant_id: str, nodes: list[str], predicates=None):
        if tenant_id != self.tenant or not nodes:
            return []
        wanted = set(nodes)
        return [
            (edge, chunk_id, doc_id)
            for edge, chunk_id, doc_id in self.edges
            if (edge.subject in wanted or edge.obj in wanted)
            and (not predicates or edge.predicate in predicates)
        ]

    async def chunks_by_ids(self, tenant_id: str, chunk_ids: list[str]):
        if tenant_id != self.tenant:
            return {}
        return {
            chunk_id: self.chunks[chunk_id] for chunk_id in chunk_ids if chunk_id in self.chunks
        }


@dataclass
class FakeRuns:
    compare: dict[tuple[str, str], dict] = field(default_factory=dict)
    benchmarks: dict[tuple[str, str], dict] = field(default_factory=dict)

    async def find_compare(self, tenant_id: str, key: str):
        return self.compare.get((tenant_id, key))

    async def save_compare(
        self,
        *,
        run_id,
        tenant_id,
        caller_id,
        idempotency_key,
        request_hash,
        question,
        status,
        result,
        trace_id,
    ) -> bool:
        if (tenant_id, idempotency_key) in self.compare:
            return False
        self.compare[(tenant_id, idempotency_key)] = {
            "run_id": run_id,
            "request_hash": request_hash,
            "result": result,
        }
        return True

    async def get_compare(self, tenant_id: str, run_id: str):
        for (tenant, _key), row in self.compare.items():
            if tenant == tenant_id and row["run_id"] == run_id:
                return row["result"]
        return None

    async def list_compare(self, tenant_id: str, limit: int = 50):
        return []

    async def save_benchmark(self, **kwargs) -> None:
        self.benchmarks[(kwargs["tenant_id"], kwargs["run_id"])] = kwargs["summary"]

    async def get_benchmark(self, tenant_id: str, run_id: str):
        return self.benchmarks.get((tenant_id, run_id))


def fake_services(
    corpus: FakeCorpus | None = None, runs: FakeRuns | None = None, provider: str = "fixture"
):
    from app.compare import Services

    dataset = default_dataset()
    gazetteer = Gazetteer(dataset)
    return Services(
        settings=make_settings(provider=provider),
        dataset=dataset,
        gazetteer=gazetteer,
        embedder=FixtureEmbedder(384),
        model=FixtureModel(gazetteer),
        corpus=corpus or FakeCorpus(dataset=dataset),
        runs=runs or FakeRuns(),
    )
