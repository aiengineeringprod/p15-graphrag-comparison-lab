"""Embedding adapters. The fixture embedder is deterministic and offline; it is lexical, not semantic."""

import hashlib
import math
from typing import Protocol

import httpx

from .reliability import TransientModelError, with_retries
from .text import STOPWORDS, stem, tokens


class Embedder(Protocol):
    name: str
    dimension: int

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


def fixture_vector(text: str, dimension: int) -> list[float]:
    """Signed feature hashing over stemmed unigrams and raw bigrams. blake2b keeps it stable across processes."""
    words = tokens(text)
    features = [stem(word) for word in words if word not in STOPWORDS]
    features += [f"{left}_{right}" for left, right in zip(words, words[1:], strict=False)]
    vector = [0.0] * dimension
    for feature in features:
        digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "big") % dimension
        vector[index] += 1.0 if digest[4] & 1 else -1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


class FixtureEmbedder:
    name = "fixture-feature-hash"

    def __init__(self, dimension: int = 384):
        self.dimension = dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [fixture_vector(text, self.dimension) for text in texts]


class AzureEmbedder:
    """Azure OpenAI embeddings over REST with an explicit timeout and bounded retries."""

    def __init__(
        self,
        endpoint: str,
        deployment: str,
        api_version: str,
        api_key: str,
        dimension: int = 384,
        max_retries: int = 2,
    ):
        self.name = f"azure:{deployment}"
        self.dimension = dimension
        self._url = f"{endpoint.rstrip('/')}/openai/deployments/{deployment}/embeddings"
        self._params = {"api-version": api_version}
        self._headers = {"api-key": api_key}
        self._max_retries = max_retries
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(10.0))

    async def embed(self, texts: list[str]) -> list[list[float]]:
        async def call(_attempt: int) -> list[list[float]]:
            response = await self._client.post(
                self._url,
                params=self._params,
                headers=self._headers,
                json={"input": texts, "dimensions": self.dimension},
            )
            if response.status_code in {408, 429, 500, 502, 503, 504}:
                raise TransientModelError(f"embedding status {response.status_code}")
            response.raise_for_status()
            data = sorted(response.json()["data"], key=lambda item: item["index"])
            return [item["embedding"] for item in data]

        vectors, _attempts = await with_retries(call, self._max_retries)
        return vectors

    async def aclose(self) -> None:
        await self._client.aclose()
