"""Infrastructure adapter for the existing Groq/Gemini integration."""
from __future__ import annotations

from typing import Any

from ai.ai_service import (
    SUPPORTED_PROVIDERS,
    analyze_description,
    get_default_model,
    get_provider_models,
    normalize_provider,
    validate_provider,
)


class AIProviderGateway:
    """Expose provider operations behind a small replaceable gateway."""

    def providers(self) -> dict[str, dict[str, Any]]:
        return {
            key: {"name": name, "default_model": get_default_model(key), "models": get_provider_models(key)}
            for key, name in SUPPORTED_PROVIDERS.items()
        }

    def analyze(self, description: str, api_key: str, provider: str, model: str | None = None):
        return analyze_description(description, api_key, provider=normalize_provider(provider), model=model)

    def validate(self, api_key: str, provider: str, model: str | None = None) -> dict[str, Any]:
        return validate_provider(api_key=api_key, provider=normalize_provider(provider), model=model)
