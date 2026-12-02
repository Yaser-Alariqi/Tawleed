from __future__ import annotations

import json

from tools import run_model_benchmark


def test_benchmark_uses_same_model_specific_payload_as_application(monkeypatch):
    response_body = {
        "id": "benchmark-test",
        "choices": [{
            "finish_reason": "stop",
            "message": {"content": json.dumps({"system_name": "x"})},
        }],
    }

    class FakeResponse:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self): return json.dumps(response_body).encode("utf-8")

    captured = {}

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr(run_model_benchmark.urllib.request, "urlopen", fake_urlopen)
    response = run_model_benchmark.call_groq(
        "local-test-key", "qwen/qwen3.8-27b", "تعليمات عربية", "أريد نظام متجر إلكتروني يحتوي على عملاء ومنتجات وطلبات شراء مترابطة.", 5
    )
    assert response["ok"] is True
    payload = captured["payload"]
    assert payload["model"] == "qwen/qwen3.8-27b"
    assert payload["messages"][0]["role"] == "system"
    assert payload["messages"][0]["content"] == "تعليمات عربية"
    assert payload["messages"][1]["role"] == "user"
    assert "أريد نظام متجر إلكتروني" in payload["messages"][1]["content"]
    assert payload["reasoning_format"] == "hidden"
    assert payload["max_completion_tokens"] == 7000
    assert "local-test-key" not in json.dumps(payload)


def test_benchmark_marks_incomplete_response_as_invalid():
    parsed, errors, meta = run_model_benchmark.extract_analysis({
        "ok": True,
        "body": {
            "choices": [{
                "finish_reason": "length",
                "message": {"content": "{}"},
            }],
            "usage": {},
        },
    })
    assert parsed == {}
    assert any("incomplete_response" in item for item in errors)
    assert meta["finish_reason"] == "length"


def test_benchmark_marks_model_refusal_as_invalid():
    parsed, errors, _ = run_model_benchmark.extract_analysis({
        "ok": True,
        "body": {
            "choices": [{
                "finish_reason": "stop",
                "message": {"content": "{}", "refusal": "not allowed"},
            }],
        },
    })
    assert parsed == {}
    assert "model_refusal" in errors
