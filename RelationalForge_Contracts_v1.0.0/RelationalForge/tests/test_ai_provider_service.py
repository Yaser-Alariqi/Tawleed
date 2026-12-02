from __future__ import annotations

import io
import json

import pytest

from ai import ai_service, gemini_client, groq_client
from ai.ai_service import (
    AIProviderError,
    analyze_description,
    get_default_model,
    get_provider_models,
    normalize_provider,
    validate_provider,
)


def test_normalize_provider_accepts_supported_values():
    assert normalize_provider("Groq") == "groq"
    assert normalize_provider("GEMINI") == "gemini"


def test_normalize_provider_rejects_unknown():
    with pytest.raises(ValueError):
        normalize_provider("openai")


def test_provider_routing_uses_groq(monkeypatch):
    captured = {}

    def fake_groq(description, api_key, model=None, timeout=90):
        captured.update(provider="groq", description=description, api_key=api_key, model=model, timeout=timeout)
        return "groq-result", {"model": model}

    monkeypatch.setattr(groq_client, "analyze_arabic_description", fake_groq)
    result, metadata = analyze_description("ظˆطµظپ ط¹ط±ط¨ظٹ ظƒط§ظپظچ ظ„ط§ط®طھط¨ط§ط± ط§ظ„طھظˆط¬ظٹظ‡.", "groq-key", provider="groq", model="openai/gpt-oss-120b")
    assert result == "groq-result"
    assert captured["provider"] == "groq"
    assert captured["api_key"] == "groq-key"


def test_provider_routing_uses_gemini(monkeypatch):
    captured = {}

    def fake_gemini(description, api_key, model=None, timeout=90):
        captured.update(provider="gemini", description=description, api_key=api_key, model=model, timeout=timeout)
        return "gemini-result", {"model": model}

    monkeypatch.setattr(gemini_client, "analyze_arabic_description", fake_gemini)
    result, metadata = analyze_description("ظˆطµظپ ط¹ط±ط¨ظٹ ظƒط§ظپظچ ظ„ط§ط®طھط¨ط§ط± ط§ظ„طھظˆط¬ظٹظ‡.", "gemini-key", provider="gemini", model="gemini-3.8-flash")
    assert result == "gemini-result"
    assert captured["provider"] == "gemini"
    assert captured["api_key"] == "gemini-key"


def test_provider_failure_isolation(monkeypatch):
    def failing_groq(description, api_key, model=None, timeout=90):
        raise RuntimeError("groq failed")

    monkeypatch.setattr(groq_client, "analyze_arabic_description", failing_groq)
    with pytest.raises(RuntimeError, match="groq failed"):
        analyze_description("ظˆطµظپ ط¹ط±ط¨ظٹ ظƒط§ظپظچ ظ„ط§ط®طھط¨ط§ط± ط§ظ„طھظˆط¬ظٹظ‡.", "groq-key", provider="groq")

    # Gemini path is independent and not invoked by the failing Groq call.
    assert get_default_model("gemini") == "gemini-3.8-flash"


def test_get_provider_models_and_default():
    assert "openai/gpt-oss-120b" in get_provider_models("groq")
    assert "gemini-3.8-flash" in get_provider_models("gemini")
    assert get_default_model("groq") == "openai/gpt-oss-120b"
    assert get_default_model("gemini") == "gemini-3.8-flash"


def test_validate_provider_routes(monkeypatch):
    monkeypatch.setattr(groq_client, "validate_provider_configuration", lambda api_key, model=None, timeout=30: {"provider": "groq", "ok": True})
    monkeypatch.setattr(gemini_client, "validate_provider_configuration", lambda api_key, model=None, timeout=30: {"provider": "gemini", "ok": True})
    assert validate_provider("groq", "key")["provider"] == "groq"
    assert validate_provider("gemini", "key")["provider"] == "gemini"
