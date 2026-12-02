from __future__ import annotations

import io
import json
import urllib.error

import pytest

from ai import groq_client
from ai.groq_client import GroqAPIError, analyze_arabic_description


def test_groq_client_handles_http_401(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":{"message":"bad key"}}'))

    monkeypatch.setattr(groq_client.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(GroqAPIError, match="مفتاح"):
        analyze_arabic_description("أريد نظاماً بسيطاً لإدارة العملاء وتخزين بياناتهم الأساسية.", "bad-key")


def test_groq_client_handles_http_403(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, io.BytesIO(b'{"error":{"message":"denied"}}'))

    monkeypatch.setattr(groq_client.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(GroqAPIError, match="403"):
        analyze_arabic_description("أريد نظاماً بسيطاً لإدارة العملاء وتخزين بياناتهم الأساسية.", "bad-key")


def test_groq_client_handles_http_429(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 429, "Too Many", {}, io.BytesIO(b'{"error":{"message":"rate"}}'))

    monkeypatch.setattr(groq_client.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(GroqAPIError, match="حد الاستخدام"):
        analyze_arabic_description("أريد نظاماً بسيطاً لإدارة العملاء وتخزين بياناتهم الأساسية.", "key")


def test_groq_client_handles_timeout(monkeypatch):
    def fake_urlopen(request, timeout):
        raise TimeoutError()

    monkeypatch.setattr(groq_client.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(GroqAPIError, match="مهلة"):
        analyze_arabic_description("أريد نظاماً بسيطاً لإدارة العملاء وتخزين بياناتهم الأساسية.", "key")


def test_groq_client_handles_invalid_response_format(monkeypatch):
    response_data = {"choices": [{"finish_reason": "stop", "message": {"content": "not json"}}]}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(response_data).encode("utf-8")

    monkeypatch.setattr(groq_client.urllib.request, "urlopen", lambda request, timeout: FakeResponse())
    with pytest.raises(GroqAPIError, match="التحقق البنيوي"):
        analyze_arabic_description("أريد نظاماً بسيطاً لإدارة العملاء وتخزين بياناتهم الأساسية.", "key")
