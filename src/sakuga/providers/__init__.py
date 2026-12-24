"""Provider factory."""

from __future__ import annotations

import os

from .base import (
    ImageRequest,
    ImageResult,
    LLMRequest,
    LLMResult,
    Provider,
    ProviderError,
    VisionRequest,
    VisionResult,
)


def get_provider(name: str | None = None) -> Provider:
    """Create a provider by name (``SAKUGA_PROVIDER`` env var or ``mock``)."""
    from .settings import load_dotenv

    load_dotenv()  # repo-root .env → os.environ (without overriding real env vars)
    resolved = (name or os.environ.get("SAKUGA_PROVIDER") or "mock").strip().lower()
    if resolved == "mock":
        from .mock import MockProvider

        return MockProvider()
    if resolved in ("openai", "astra", "openai_astra"):
        from .openai_astra import OpenAIAstraProvider

        return OpenAIAstraProvider()
    raise ValueError(f"unknown provider {resolved!r} (expected 'mock' or 'openai')")


__all__ = [
    "Provider",
    "ProviderError",
    "LLMRequest",
    "LLMResult",
    "ImageRequest",
    "ImageResult",
    "VisionRequest",
    "VisionResult",
    "get_provider",
]
