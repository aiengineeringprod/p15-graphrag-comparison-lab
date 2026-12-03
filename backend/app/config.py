"""Process configuration. Secrets come from the environment, never from source."""

import json
import os
from dataclasses import dataclass, field

from .contracts import Principal

SERVICE_VERSION = "1.0.0"


@dataclass(frozen=True)
class Settings:
    database_url: str
    auth_keys: dict[str, Principal]
    provider: str = "fixture"
    azure_endpoint: str = ""
    azure_chat_deployment: str = ""
    azure_embedding_deployment: str = ""
    azure_api_version: str = "2024-10-21"
    azure_api_key: str = field(default="", repr=False)
    embedding_dimension: int = 384
    model_max_retries: int = 2
    default_deadline_ms: int = 2000
    default_token_budget: int = 2000
    # Illustrative USD prices per 1K tokens. They are NOT the Azure price list.
    price_prompt_per_1k: float = 0.00015
    price_completion_per_1k: float = 0.0006

    @classmethod
    def from_env(cls) -> "Settings":
        keys = json.loads(os.environ["AUTH_KEYS"])
        if not isinstance(keys, dict) or not keys:
            raise ValueError("AUTH_KEYS must be a non-empty object")
        if any(len(key) < 32 or key.startswith("replace-") for key in keys):
            raise ValueError("Every API key must be random and at least 32 characters")
        provider = os.getenv("MODEL_PROVIDER", "fixture")
        if provider not in {"fixture", "azure"}:
            raise ValueError("MODEL_PROVIDER must be fixture or azure")
        endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "")
        chat = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT", "")
        embedding = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "")
        if provider == "azure" and not (endpoint and chat and embedding):
            raise ValueError("Azure provider requires endpoint, chat and embedding deployments")
        return cls(
            database_url=os.environ["DATABASE_URL"],
            auth_keys={key: Principal.model_validate(value) for key, value in keys.items()},
            provider=provider,
            azure_endpoint=endpoint,
            azure_chat_deployment=chat,
            azure_embedding_deployment=embedding,
            azure_api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21"),
            azure_api_key=os.getenv("AZURE_OPENAI_API_KEY", ""),
        )
