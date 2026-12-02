from __future__ import annotations

import io
import json
from zipfile import ZipFile

import pytest

from core.data_validator import DataValidator
from core.deferred_updates import materialize_deferred_updates
from core.exporter import export_csv_bundle, export_json, export_sql
from core.schema_models import (
    DatabaseSchema,
    DeferredUpdate,
    GenerationConfig,
    GenerationResult,
    ValidationSummary,
)


def _cycle_result() -> GenerationResult:
    schema = DatabaseSchema(
        tables={},
        source_sql=(
            'CREATE TABLE "alpha" ("id" INTEGER PRIMARY KEY NOT NULL, "beta_id" INTEGER NULL REFERENCES "beta" ("id"));\n'
            'CREATE TABLE "beta" ("id" INTEGER PRIMARY KEY NOT NULL, "alpha_id" INTEGER NULL REFERENCES "alpha" ("id"));'
        ),
        sqlite_ddl=[
            'CREATE TABLE "alpha" ("id" INTEGER PRIMARY KEY NOT NULL, "beta_id" INTEGER NULL REFERENCES "beta" ("id"))',
            'CREATE TABLE "beta" ("id" INTEGER PRIMARY KEY NOT NULL, "alpha_id" INTEGER NULL REFERENCES "alpha" ("id"))',
        ],
    )
    return GenerationResult(
        parsed_schema=schema,
        config=GenerationConfig(records_per_table=1),
        insertion_order=["alpha", "beta"],
        valid_records={"alpha": [{"id": 1, "beta_id": None}], "beta": [{"id": 1, "alpha_id": 1}]},
        deferred_updates=[
            DeferredUpdate(
                table="alpha", primary_key_column="id", primary_key_value=1,
                column="beta_id", value=1, reason="cycle test",
            )
        ],
    )


def test_materialize_deferred_updates_returns_copied_complete_rows():
    original = {"alpha": [{"id": 1, "beta_id": None}]}
    update = DeferredUpdate(
        table="alpha", primary_key_column="id", primary_key_value=1,
        column="beta_id", value=7, reason="test",
    )
    effective = materialize_deferred_updates(original, [update])
    assert effective["alpha"][0]["beta_id"] == 7
    assert original["alpha"][0]["beta_id"] is None


def test_materialize_deferred_update_requires_exactly_one_target_row():
    update = DeferredUpdate(
        table="alpha", primary_key_column="id", primary_key_value=99,
        column="beta_id", value=7, reason="test",
    )
    with pytest.raises(ValueError, match="طابق 0 سجلًا"):
        materialize_deferred_updates({"alpha": [{"id": 1, "beta_id": None}]}, [update])


def test_sql_export_applies_deferred_update_after_all_inserts():
    sql = export_sql(_cycle_result())
    first_insert = sql.index('INSERT INTO "alpha"')
    last_insert = sql.index('INSERT INTO "beta"')
    update_position = sql.index('UPDATE "alpha"')
    commit_position = sql.index("COMMIT;")
    assert first_insert < last_insert < update_position < commit_position
    assert 'SET "beta_id" = 1 WHERE "id" = 1' in sql


def test_csv_and_json_exports_materialize_deferred_values():
    result = _cycle_result()
    payload = json.loads(export_json(result, ValidationSummary(status="SUCCESS")))
    assert payload["datasets"]["valid_records"]["alpha"][0]["beta_id"] == 1
    assert payload["deferred_updates_applied_to_valid_records"] is True
    with ZipFile(io.BytesIO(export_csv_bundle(result))) as archive:
        text = archive.read("alpha.csv").decode("utf-8-sig")
    assert "valid,1,1" in text


def test_validator_reports_deferred_update_that_matches_no_row():
    result = GenerationResult(
        parsed_schema=DatabaseSchema(
            sqlite_ddl=[
                'CREATE TABLE "parent" ("id" INTEGER PRIMARY KEY NOT NULL)',
                'CREATE TABLE "child" ("id" INTEGER PRIMARY KEY NOT NULL, "parent_id" INTEGER NULL REFERENCES "parent" ("id"))',
            ]
        ),
        config=GenerationConfig(records_per_table=1),
        insertion_order=["parent", "child"],
        valid_records={"parent": [{"id": 1}], "child": [{"id": 1, "parent_id": None}]},
        deferred_updates=[
            DeferredUpdate(
                table="child", primary_key_column="id", primary_key_value=999,
                column="parent_id", value=1, reason="missing target",
            )
        ],
    )
    summary = DataValidator().validate(result)
    assert summary.status == "UNEXPECTED_FAILURE"
    assert any("طابق 0 سجلًا" in item for item in summary.setup_errors)
