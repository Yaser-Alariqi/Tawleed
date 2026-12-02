"""Compatibility guards for the RelationalForge v1 application/API contracts."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from application.contracts import GenerationInput
from application.services.generation_service import generate_data
from application.transport import from_transport_data, to_transport_data
from presentation.api.main import app


ROOT = Path(__file__).resolve().parents[1]
CLIENT = TestClient(app)
DDL = "CREATE TABLE contract_people (id INTEGER PRIMARY KEY, name TEXT NOT NULL);"


def test_generation_rule_flags_have_one_shared_meaning():
    enabled_without_rules = generate_data(
        ddl=DDL,
        records_per_table=1,
        edge_case_mode=False,
        use_business_rules=True,
        business_rules={},
        business_rules_available=False,
    )
    assert enabled_without_rules.business_rules_available is False
    # This flag records the user's toggle, not whether a rule dictionary exists.
    assert enabled_without_rules.business_rules_enabled is True

    disabled_with_declared_rules = generate_data(
        ddl=DDL,
        records_per_table=1,
        edge_case_mode=False,
        use_business_rules=False,
        business_rules={"relationship_counts": [{"table": "contract_people"}]},
        business_rules_available=True,
    )
    assert disabled_with_declared_rules.business_rules_available is True
    assert disabled_with_declared_rules.business_rules_enabled is False


def test_api_counts_unsupported_ai_rules_as_available_and_reports_partial_coverage():
    response = CLIENT.post(
        "/api/v1/generate",
        json={
            "ddl": DDL,
            "records_per_table": 1,
            "edge_case_mode": False,
            "use_business_rules": True,
            "ai_analysis": {"business_rules": [{"rule_type": "unsupported_future_rule"}]},
            "compilation": {
                "applied_rules": [],
                "unsupported_rules": ["unsupported_future_rule"],
                "warnings": [],
            },
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["business_rules_available"] is True
    assert payload["business_rules_enabled"] is True
    assert payload["overall_status"] == "PARTIALLY_VERIFIED"


def test_api_rule_enabled_flag_matches_the_user_toggle_when_no_rules_exist():
    response = CLIENT.post(
        "/api/v1/generate",
        json={"ddl": DDL, "records_per_table": 1, "edge_case_mode": False, "use_business_rules": True},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["business_rules_available"] is False
    assert payload["business_rules_enabled"] is True

    disabled = CLIENT.post(
        "/api/v1/generate",
        json={"ddl": DDL, "records_per_table": 1, "edge_case_mode": False, "use_business_rules": False},
    )
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["business_rules_enabled"] is False


def test_seed_is_required_when_reproducibility_toggle_is_enabled():
    with pytest.raises(ValidationError, match="seed مطلوب"):
        GenerationInput(ddl=DDL, use_seed=True, seed=None)

    response = CLIENT.post(
        "/api/v1/generate",
        json={"ddl": DDL, "records_per_table": 1, "edge_case_mode": False, "use_seed": True, "seed": None},
    )
    assert response.status_code == 422


def test_transport_preserves_reserved_marker_mapping_without_confusing_it_with_bytes():
    marker_mapping = {
        "$relationalforge_type": "bytes",
        "hex": "414243",
    }
    payload = {
        "actual_blob": b"ABC",
        "user_json_value": marker_mapping,
        "nested": [{"$relationalforge_type": "other", "value": 3}],
    }
    encoded = to_transport_data(payload)
    assert encoded["actual_blob"] == {"$relationalforge_type": "bytes", "hex": "414243"}
    assert encoded["user_json_value"]["$relationalforge_type"] == "mapping"
    assert from_transport_data(encoded) == payload


def test_frontend_calls_only_registered_v1_endpoints():
    script = (ROOT / "web/app.js").read_text(encoding="utf-8")
    called_paths = set(re.findall(r"api\(['\"](/api/v1/[^'\"]+)['\"]", script))
    registered_paths = {
        route.path
        for route in app.routes
        if getattr(route, "methods", None)
    }
    assert called_paths
    assert called_paths <= registered_paths


def test_openapi_v1_exposes_explicit_response_contracts():
    schema = app.openapi()
    paths = schema["paths"]
    assert set(paths) >= {
        "/api/v1/health",
        "/api/v1/ai/providers",
        "/api/v1/ai/validate",
        "/api/v1/templates",
        "/api/v1/workspace/prepare",
        "/api/v1/workspace/approve",
        "/api/v1/generate",
        "/api/v1/exports/bundle",
    }
    generation_response = paths["/api/v1/generate"]["post"]["responses"]["200"]
    assert generation_response["content"]["application/json"]["schema"]["$ref"].endswith("/GenerationResponse")
    prepare_response = paths["/api/v1/workspace/prepare"]["post"]["responses"]["200"]
    assert prepare_response["content"]["application/json"]["schema"]["$ref"].endswith("/WorkspacePrepareResponse")


def test_request_contract_rejects_unknown_properties():
    response = CLIENT.post("/api/v1/generate", json={"ddl": DDL, "records_per_table": 1, "future_field": True})
    assert response.status_code == 422


def test_provider_and_template_endpoint_payload_shapes_match_frontend_consumers():
    providers = CLIENT.get("/api/v1/ai/providers")
    assert providers.status_code == 200, providers.text
    for provider, config in providers.json()["providers"].items():
        assert provider in {"groq", "gemini"}
        assert set(config) == {"name", "default_model", "models"}
        assert config["default_model"] in config["models"]

    templates = CLIENT.get("/api/v1/templates")
    assert templates.status_code == 200, templates.text
    for template in templates.json()["templates"].values():
        assert {"label", "description", "sql", "business_rules"} <= set(template)


def test_ai_validation_endpoint_does_not_echo_supplied_secret(monkeypatch: pytest.MonkeyPatch):
    import presentation.api.main as api_module

    class FakeGateway:
        def validate(self, api_key: str, provider: str, model: str | None = None):
            assert api_key == "fake-contract-test-secret"
            return {"provider": provider, "model": model, "ok": True}

    monkeypatch.setattr(api_module, "AIProviderGateway", FakeGateway)
    response = CLIENT.post(
        "/api/v1/ai/validate",
        json={"provider": "groq", "model": "test-model", "api_key": "fake-contract-test-secret"},
    )
    assert response.status_code == 200, response.text
    assert "fake-contract-test-secret" not in response.text
    assert response.json() == {
        "status": "ok",
        "provider": "groq",
        "details": {"provider": "groq", "model": "test-model", "ok": True},
    }


def test_export_bundle_has_stable_file_manifest():
    generated = CLIENT.post(
        "/api/v1/generate",
        json={"ddl": DDL, "records_per_table": 1, "edge_case_mode": False},
    )
    assert generated.status_code == 200, generated.text
    payload = generated.json()
    exported = CLIENT.post(
        "/api/v1/exports/bundle",
        json={"generation_result": payload["generation_result"], "validation": payload["validation"]},
    )
    assert exported.status_code == 200, exported.text
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        assert set(archive.namelist()) == {
            "schema.sql",
            "seed.sql",
            "data.json",
            "validation_report.json",
            "relationalforge_csv.zip",
        }


def test_unsupported_provider_error_is_readable_arabic():
    from ai.ai_service import normalize_provider

    with pytest.raises(ValueError, match="مزود الذكاء الاصطناعي غير مدعوم"):
        normalize_provider("not-a-provider")


def test_ai_validation_input_rejects_workspace_only_fields():
    response = CLIENT.post(
        "/api/v1/ai/validate",
        json={"provider": "groq", "api_key": "fake-key", "description": "not part of validation"},
    )
    assert response.status_code == 422


def test_openapi_snapshot_matches_registered_routes_and_binary_export_media_type():
    import json

    snapshot_path = ROOT / "contracts/openapi-v1.json"
    assert snapshot_path.is_file()
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    current = app.openapi()
    snapshot_operations = {
        (path, method)
        for path, methods in snapshot["paths"].items()
        for method in methods
    }
    current_operations = {
        (path, method)
        for path, methods in current["paths"].items()
        for method in methods
    }
    assert snapshot_operations == current_operations
    export_200 = current["paths"]["/api/v1/exports/bundle"]["post"]["responses"]["200"]
    assert "application/zip" in export_200["content"]
    assert export_200["content"]["application/zip"]["schema"]["format"] == "binary"


def test_api_validation_rejects_missing_or_blank_provider_key():
    response = CLIENT.post("/api/v1/ai/validate", json={"provider": "groq", "api_key": "   "})
    assert response.status_code == 422
    assert response.json()["detail"] == "أدخل مفتاح API لاختبار الاتصال."


@pytest.mark.parametrize("records_per_table", [0, 101])
def test_api_generation_limit_matches_engine_and_both_frontends(records_per_table: int):
    response = CLIENT.post(
        "/api/v1/generate",
        json={"ddl": DDL, "records_per_table": records_per_table, "edge_case_mode": False},
    )
    assert response.status_code == 422
