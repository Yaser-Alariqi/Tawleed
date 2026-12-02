import copy
import json
import sqlite3

from core.data_validator import DataValidator
from core.exporter import export_json, export_sql, export_validation_report, sql_literal
from core.generation_engine import GenerationEngine
from core.schema_models import GenerationConfig
from core.schema_parser import parse_schema
from models.schemas import MEDICAL_CLINIC_SQL


def base_result():
    config = GenerationConfig(records_per_table=5, seed=41, edge_case_mode=True)
    return GenerationEngine(parse_schema(MEDICAL_CLINIC_SQL), config).generate()


def test_sql_export_is_valid_and_excludes_invalid_tests():
    result = base_result()
    sql = export_sql(result)
    assert "PRAGMA foreign_keys = ON;" in sql
    assert "BEGIN TRANSACTION;" in sql
    assert "COMMIT;" in sql
    assert "900000" not in sql
    assert sql.count("INSERT INTO") >= result.total_valid_records

    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        for ddl in result.parsed_schema.sqlite_ddl:
            connection.execute(ddl)
        connection.executescript(sql)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()


def test_sql_literal_escapes_quotes_and_null():
    assert sql_literal(None) == "NULL"
    assert sql_literal("O'Brien") == "'O''Brien'"
    assert sql_literal(True) == "1"
    result = base_result()
    changed = copy.deepcopy(result)
    changed.valid_records["patients"][0]["full_name"] = "O'Brien; DROP TABLE patients; --"
    assert "'O''Brien; DROP TABLE patients; --'" in export_sql(changed)


def test_json_export_contains_configuration_and_datasets():
    result = base_result()
    validation = DataValidator().validate(result)
    payload = json.loads(export_json(result, validation))
    assert payload["project"] == "توليد"
    assert payload["configuration"]["seed"] == 41
    assert payload["configuration"]["edge_case_mode"] is True
    assert "patients" in payload["datasets"]["valid_records"]
    assert "patients" in payload["datasets"]["invalid_tests"]
    assert payload["edge_case_metadata"]
    assert payload["validation_summary"]["status"] == "SUCCESS"


def test_validation_report_is_valid_json():
    summary = DataValidator().validate(base_result())
    report = json.loads(export_validation_report(summary))
    assert report["total_records_tested"] > 0
    assert report["pragma_integrity_check"] == "ok"


def test_csv_export_bundle_contains_one_file_per_table():
    from zipfile import ZipFile
    from io import BytesIO
    from core.exporter import export_csv_bundle

    result = base_result()
    bundle = export_csv_bundle(result)
    with ZipFile(BytesIO(bundle)) as archive:
        names = set(archive.namelist())
    assert names == {f"{table}.csv" for table in result.insertion_order}
