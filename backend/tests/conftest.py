import asyncio
import os

import pytest

DB_URL = os.getenv("TEST_DATABASE_URL", "")
if DB_URL and "p15_test" not in DB_URL:
    raise RuntimeError("TEST_DATABASE_URL must name a database that starts with p15_test")


def pytest_collection_modifyitems(config, items):
    if DB_URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL not set; database tests skipped")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def database_url() -> str:
    return DB_URL


@pytest.fixture
def clean_database(database_url):
    """Drops this project's tables so each database test starts empty."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    async def reset() -> None:
        engine = create_async_engine(database_url)
        async with engine.begin() as connection:
            for table in (
                "corpus_chunks",
                "corpus_documents",
                "graph_edges",
                "compare_runs",
                "benchmark_runs",
            ):
                await connection.execute(text(f"DROP TABLE IF EXISTS {table}"))
        await engine.dispose()

    asyncio.run(reset())
    yield database_url
