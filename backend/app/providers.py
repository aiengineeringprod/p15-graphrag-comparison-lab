"""Chooses fixture or Azure adapters from configuration. Fixture is the default."""

from .config import Settings
from .embeddings import AzureEmbedder, Embedder, FixtureEmbedder
from .graph_extract import Gazetteer
from .llm import AzureChatModel, FixtureModel


def build_embedder(settings: Settings) -> Embedder:
    if settings.provider == "azure":
        return AzureEmbedder(
            endpoint=settings.azure_endpoint,
            deployment=settings.azure_embedding_deployment,
            api_version=settings.azure_api_version,
            api_key=settings.azure_api_key,
            dimension=settings.embedding_dimension,
            max_retries=settings.model_max_retries,
        )
    return FixtureEmbedder(dimension=settings.embedding_dimension)


def build_chat_model(settings: Settings, gazetteer: Gazetteer):
    if settings.provider == "azure":
        return AzureChatModel(
            endpoint=settings.azure_endpoint,
            deployment=settings.azure_chat_deployment,
            api_version=settings.azure_api_version,
            api_key=settings.azure_api_key,
        )
    return FixtureModel(gazetteer)
