"""Store-level behaviour: tenant-scoped vector and graph reads, idempotent re-ingestion."""

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from app.corpus import CorpusStore
from app.dataset import default_dataset
from app.db import initialize_schema
from app.embeddings import FixtureEmbedder
from app.graph_extract import Gazetteer
from app.runs import RunStore

pytestmark = pytest.mark.db


async def test_ingest_then_reads_are_scoped_to_the_tenant(clean_database):
    engine = create_async_engine(clean_database)
    await initialize_schema(engine)
    dataset = default_dataset()
    store = CorpusStore(engine, FixtureEmbedder(384), Gazetteer(dataset))
    first = await store.ingest("tenant-a", dataset)
    assert first.outcome == "created" and first.documents == 12
    assert (await store.ingest("tenant-a", dataset)).outcome == "unchanged"
    assert await store.has_corpus("tenant-a") and not await store.has_corpus("tenant-b")
    assert await store.vector_search("tenant-b", [0.0] * 384, 5) == []
    assert await store.edges_touching("tenant-b", ["Veldt Robotics"]) == []
    edges = await store.edges_touching("tenant-a", ["Pelican Semiconductors"])
    assert any(edge.predicate == "ACQUIRED" for edge, _chunk, _doc in edges)
    assert (
        await RunStore(engine).get_compare("tenant-b", "00000000-0000-0000-0000-000000000000")
        is None
    )
    await engine.dispose()


async def test_changed_document_replaces_its_chunks_and_edges(clean_database):
    engine = create_async_engine(clean_database)
    await initialize_schema(engine)
    dataset = default_dataset()
    store = CorpusStore(engine, FixtureEmbedder(384), Gazetteer(dataset))
    await store.ingest("tenant-a", dataset)
    edited = dataset.model_copy(
        update={
            "documents": [
                doc.model_copy(update={"text": doc.text + " Veldt Robotics is led by Priya Lind."})
                if doc.doc_id == "veldt-leadership"
                else doc
                for doc in dataset.documents
            ]
        }
    )
    outcome = await store.ingest("tenant-a", edited)
    assert outcome.outcome == "updated"
    await engine.dispose()
