from fastapi.testclient import TestClient

from presentation.api.main import app

client = TestClient(app)
DDL = """
CREATE TABLE people (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  age INTEGER CHECK (age >= 0)
);
"""


def test_health_and_web_frontend_are_served():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    home = client.get("/")
    assert home.status_code == 200
    assert "RelationalForge" in home.text


def test_templates_endpoint_exposes_existing_templates():
    response = client.get("/api/v1/templates")
    assert response.status_code == 200
    assert set(response.json()["templates"]) == {"medical_clinic", "ecommerce"}


def test_sql_only_workspace_prepare_and_approve():
    prepared = client.post("/api/v1/workspace/prepare", json={"ddl": DDL})
    assert prepared.status_code == 200, prepared.text
    data = prepared.json()
    assert data["mode"] == "sql"
    assert list(data["schema"]["tables"]) == ["people"]

    approved = client.post("/api/v1/workspace/approve", json={"ddl": DDL})
    assert approved.status_code == 200, approved.text
    assert list(approved.json()["schema"]["tables"]) == ["people"]


def test_workspace_approval_rejects_unknown_fields():
    response = client.post("/api/v1/workspace/approve", json={"ddl": DDL, "unexpected": True})
    assert response.status_code == 422


def test_generation_and_export_end_to_end():
    generated = client.post("/api/v1/generate", json={
        "ddl": DDL,
        "records_per_table": 4,
        "edge_case_mode": True,
        "use_seed": True,
        "seed": 42,
    })
    assert generated.status_code == 200, generated.text
    payload = generated.json()
    assert payload["metrics"]["tables"] == 1
    assert payload["metrics"]["valid_records"] == 4
    assert payload["validation"]["total_records_tested"] > 0

    exported = client.post("/api/v1/exports/bundle", json={
        "generation_result": payload["generation_result"],
        "validation": payload["validation"],
        "business_rule_issues": payload["business_rule_issues"],
        "business_rules_available": payload["business_rules_available"],
        "business_rules_enabled": payload["business_rules_enabled"],
    })
    assert exported.status_code == 200, exported.text
    assert exported.headers["content-type"].startswith("application/zip")
    assert len(exported.content) > 100


def test_api_rejects_invalid_generation_request():
    response = client.post("/api/v1/generate", json={"ddl": "not sql", "records_per_table": 3})
    assert response.status_code == 422


def test_binary_blob_values_survive_api_transport_and_sql_export():
    import io
    import zipfile

    blob_ddl = "CREATE TABLE blobs (id INTEGER PRIMARY KEY, data BLOB NOT NULL);"
    generated = client.post("/api/v1/generate", json={
        "ddl": blob_ddl, "records_per_table": 2, "edge_case_mode": False,
        "use_seed": True, "seed": 42,
    })
    assert generated.status_code == 200, generated.text
    payload = generated.json()
    blob = payload["generation_result"]["valid_records"]["blobs"][0]["data"]
    assert blob["$relationalforge_type"] == "bytes"
    assert len(bytes.fromhex(blob["hex"])) > 0

    exported = client.post("/api/v1/exports/bundle", json={
        "generation_result": payload["generation_result"],
        "validation": payload["validation"],
    })
    assert exported.status_code == 200, exported.text
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        seed_sql = archive.read("seed.sql").decode("utf-8")
        assert f"X'{blob['hex']}'" in seed_sql
