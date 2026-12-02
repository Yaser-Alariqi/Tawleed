from __future__ import annotations

import csv
import io
import json
from zipfile import ZipFile

from core.exporter import export_csv_bundle, export_json, export_schema_sql, export_validation_report
from core.schema_models import DatabaseSchema, GenerationConfig, GenerationResult, TableSchema


def simple_result() -> GenerationResult:
    schema = DatabaseSchema(
        tables={"customers": TableSchema(name="customers")},
        source_sql='CREATE TABLE "customers" ("customer_id" INTEGER PRIMARY KEY NOT NULL);',
    )
    return GenerationResult(
        parsed_schema=schema,
        config=GenerationConfig(records_per_table=2),
        insertion_order=["customers"],
        valid_records={"customers": [{"customer_id": 1, "name": "علي"}]},
        valid_edge_records={"customers": [{"customer_id": 2, "name": "سارة"}]},
        invalid_records={"customers": [{"customer_id": -1, "name": "bad"}]},
    )


def test_csv_bundle_exports_valid_and_valid_edge_but_not_invalid_rows():
    bundle = export_csv_bundle(simple_result())
    with ZipFile(io.BytesIO(bundle)) as archive:
        assert archive.namelist() == ["customers.csv"]
        text = archive.read("customers.csv").decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    assert [row["_record_type"] for row in rows] == ["valid", "valid_edge"]
    assert [row["customer_id"] for row in rows] == ["1", "2"]


def test_json_export_includes_ai_and_business_validation_when_supplied():
    payload = json.loads(
        export_json(
            simple_result(),
            ai_analysis={"system_name": "تجريبي"},
            business_rule_issues=[{"table": "customers", "row_index": 1}],
            ai_metadata={"model": "openai/gpt-oss-120b", "response_id": "test-id"},
        )
    )
    assert payload["ai_analysis"]["system_name"] == "تجريبي"
    assert payload["ai_metadata"]["response_id"] == "test-id"
    assert payload["business_rule_issues"][0]["table"] == "customers"


def test_schema_sql_export_contains_reviewed_ddl():
    ddl = export_schema_sql(simple_result())
    assert 'CREATE TABLE "customers"' in ddl


def test_validation_report_includes_edge_case_and_compilation_context():
    from core.schema_models import ValidationSummary
    class Compilation:
        applied_rules = ["السعر غير سالب"]
        unsupported_rules = ["حد أقصى للطلبات"]
        warnings = ["قاعدة غير مدعومة"]

    report = json.loads(export_validation_report(
        ValidationSummary(status="SUCCESS"),
        generation_result=simple_result(),
        ai_compilation=Compilation(),
    ))
    assert report["generation"]["records_per_table"] == 2
    assert report["business_rule_compilation"]["unsupported_rules"] == ["حد أقصى للطلبات"]
    assert report["overall_status"] == "PARTIALLY_VERIFIED"
    assert report["verification_scope"]["fully_verified"] is False
    assert report["verification_scope"]["unsupported_business_rule_count"] == 1


def test_validation_report_marks_business_rule_issue_as_overall_failure():
    from core.schema_models import ValidationSummary
    report = json.loads(export_validation_report(
        ValidationSummary(status="SUCCESS"),
        business_rule_issues=[{"table": "orders", "message": "date comparison invalid"}],
        ai_analysis={"system_name": "متجر"},
        ai_metadata={"model": "openai/gpt-oss-120b"},
    ))
    assert report["status"] == "SUCCESS"  # SQLite-only result remains explicit
    assert report["overall_status"] == "UNEXPECTED_FAILURE"
    assert report["business_rule_issue_count"] == 1
    assert report["ai_analysis"]["system_name"] == "متجر"


def test_json_export_marks_unapplied_ai_rules_as_partially_verified():
    from core.schema_models import ValidationSummary

    class Compilation:
        applied_rules = ["السعر غير سالب"]
        unsupported_rules = ["مطابقة مالك الشحنة"]
        warnings = []

    payload = json.loads(export_json(
        simple_result(),
        ValidationSummary(status="SUCCESS"),
        ai_analysis={"system_name": "تجريبي"},
        ai_compilation=Compilation(),
    ))
    assert payload["overall_status"] == "PARTIALLY_VERIFIED"
    assert payload["business_rule_compilation"]["unsupported_rules"] == ["مطابقة مالك الشحنة"]
    assert payload["method_comparison"]["ai_does_not_generate_records"] is True


def test_json_export_marks_disabled_available_rules_as_partial():
    from core.schema_models import ValidationSummary

    payload = json.loads(export_json(
        simple_result(),
        ValidationSummary(status="SUCCESS"),
        business_rules_available=True,
        business_rules_enabled=False,
    ))
    assert payload["overall_status"] == "PARTIALLY_VERIFIED"
    assert payload["business_rules_available"] is True
    assert payload["business_rules_enabled"] is False


def test_validation_report_marks_disabled_available_rules_as_partial():
    from core.schema_models import ValidationSummary

    payload = json.loads(export_validation_report(
        ValidationSummary(status="SUCCESS"),
        business_rules_available=True,
        business_rules_enabled=False,
    ))
    assert payload["overall_status"] == "PARTIALLY_VERIFIED"
    assert payload["verification_scope"]["fully_verified"] is False
    assert "لم تُفعّل" in payload["verification_scope"]["note"]
