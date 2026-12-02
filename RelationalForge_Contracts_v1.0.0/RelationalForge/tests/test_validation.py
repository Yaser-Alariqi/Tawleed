import copy

from core.data_validator import DataValidator, classify_error
from core.generation_engine import GenerationEngine
from core.schema_models import GenerationConfig
from core.schema_parser import parse_schema
from models.schemas import MEDICAL_CLINIC_SQL


def base_result():
    config = GenerationConfig(records_per_table=5, seed=31)
    return GenerationEngine(parse_schema(MEDICAL_CLINIC_SQL), config).generate()


def test_foreign_key_violation_detected():
    result = base_result()
    broken = copy.deepcopy(result.valid_records["prescriptions"][0])
    broken["prescription_id"] = 888888
    broken["patient_id"] = 999999
    result.invalid_records["prescriptions"] = [broken]
    summary = DataValidator().validate(result)
    fk_details = [detail for detail in summary.details if detail.error_type == "FOREIGN KEY"]
    assert fk_details
    assert all(detail.status == "UNVERIFIED_FAILURE" for detail in fk_details)
    assert summary.unverified_failures >= 1


def test_unexpected_valid_failure_is_reported():
    result = base_result()
    duplicate = copy.deepcopy(result.valid_records["patients"][0])
    result.valid_records["patients"].append(duplicate)
    summary = DataValidator().validate(result)
    assert summary.status == "UNEXPECTED_FAILURE"
    assert summary.unexpected_failures >= 1
    assert any(detail.error_type == "UNIQUE" for detail in summary.details)


def test_pragma_checks_are_not_confused_with_integrity_check():
    result = base_result()
    summary = DataValidator().validate(result)
    assert summary.status == "SUCCESS"
    assert summary.pragma_foreign_key_check == []
    assert summary.pragma_integrity_check == "ok"
    assert summary.foreign_key_violations == 0


def test_error_classification():
    assert classify_error("FOREIGN KEY constraint failed") == "FOREIGN KEY"
    assert classify_error("NOT NULL constraint failed: t.c") == "NOT NULL"
    assert classify_error("UNIQUE constraint failed: t.id") == "UNIQUE"
    assert classify_error("CHECK constraint failed: t") == "CHECK"
