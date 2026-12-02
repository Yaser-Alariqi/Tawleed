from core.data_validator import DataValidator
from core.generation_engine import GenerationEngine
from core.schema_models import GenerationConfig
from core.schema_parser import parse_schema
from models.schemas import MEDICAL_CLINIC_SQL


def generate():
    config = GenerationConfig(records_per_table=5, seed=23, edge_case_mode=True)
    return GenerationEngine(parse_schema(MEDICAL_CLINIC_SQL), config).generate()


def test_unicode_values_generated():
    result = generate()
    values = [str(item.value) for item in result.edge_case_metadata]
    assert any("أحمد" in value for value in values)
    assert any(any(ord(char) > 127 for char in value) for value in values)


def test_valid_edge_cases_pass_database():
    result = generate()
    assert result.total_valid_edge_records > 0
    validation = DataValidator().validate(result)
    edge_failures = [
        detail
        for detail in validation.details
        if detail.record_type == "valid_edge" and detail.status.startswith("UNEXPECTED")
    ]
    assert edge_failures == []


def test_constraint_violation_tests_generated_and_separated():
    result = generate()
    violations = [item for item in result.edge_case_metadata if item.category == "constraint_violation"]
    assert violations
    assert all(item.expected_validation_outcome == "expected_failure" for item in violations)
    assert result.total_invalid_records > 0
    normal_ids = {id(row) for rows in result.valid_records.values() for row in rows}
    edge_ids = {id(row) for rows in result.valid_edge_records.values() for row in rows}
    invalid_ids = {id(row) for rows in result.invalid_records.values() for row in rows}
    assert invalid_ids.isdisjoint(normal_ids | edge_ids)


def test_invalid_tests_are_rejected_by_sqlite():
    result = generate()
    validation = DataValidator().validate(result)
    assert validation.expected_failures > 0
    assert validation.unexpected_successes == 0


def test_invalid_edge_case_metadata_matches_invalid_rows():
    result = generate()
    invalid_count = result.total_invalid_records
    invalid_metadata = [
        item for item in result.edge_case_metadata
        if item.category == "constraint_violation"
    ]
    assert invalid_count > 0
    assert len(invalid_metadata) == invalid_count
    assert all(item.expected_validation_outcome == "expected_failure" for item in invalid_metadata)
    assert all(getattr(item, "intended_constraint", None) for item in invalid_metadata)
