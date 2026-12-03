"""Bounded retries and deadline helpers. Retries are only for transient errors."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")
BACKOFF_SECONDS = (0.05, 0.1, 0.2, 0.4)


class TransientModelError(Exception):
    """A retryable dependency failure (rate limit, 5xx, injected transient fault)."""


class ModelOutputInvalid(Exception):
    """Model output failed validation. It is never retried and never used as evidence."""


async def with_retries(call: Callable[[int], Awaitable[T]], max_retries: int) -> tuple[T, int]:
    """Run call(attempt) up to 1 + max_retries times. Returns (result, attempts)."""
    attempt = 0
    while True:
        attempt += 1
        try:
            return await call(attempt), attempt
        except TransientModelError:
            if attempt > max_retries:
                raise
            await asyncio.sleep(BACKOFF_SECONDS[min(attempt - 1, len(BACKOFF_SECONDS) - 1)])
