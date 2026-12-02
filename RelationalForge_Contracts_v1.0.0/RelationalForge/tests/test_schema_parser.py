from core.schema_parser import parse_schema
from models.schemas import ECOMMERCE_SQL, MEDICAL_CLINIC_SQL


def test_parse_medical_clinic_schema():
    schema = parse_schema(MEDICAL_CLINIC_SQL)
    assert set(schema.tables) == {"patients", "doctors", "prescriptions", "appointments"}
    assert schema.tables["patients"].primary_key.columns == ["patient_id"]
    assert schema.tables["patients"].column("full_name").nullable is False
    assert schema.tables["patients"].column("email").unique is True
    assert schema.tables["patients"].column("registration_date").default is not None
    assert any("gender IN" in c.expression for c in schema.tables["patients"].check_constraints)
    assert not schema.unsupported_features


def test_parse_ecommerce_schema():
    schema = parse_schema(ECOMMERCE_SQL)
    assert set(schema.tables) == {"customers", "products", "orders", "order_items"}
    products = schema.tables["products"]
    assert products.column("price").check_expressions == ["price > 0"]
    assert [u.columns for u in schema.tables["order_items"].unique_constraints] == [["order_id", "product_id"]]
    assert not schema.unsupported_features


def test_primary_keys_detected():
    medical = parse_schema(MEDICAL_CLINIC_SQL)
    ecommerce = parse_schema(ECOMMERCE_SQL)
    assert medical.tables["prescriptions"].primary_key.columns == ["prescription_id"]
    assert ecommerce.tables["orders"].primary_key.columns == ["order_id"]
    assert medical.tables["patients"].column("patient_id").is_autoincrement is True


def test_foreign_keys_detected():
    schema = parse_schema(MEDICAL_CLINIC_SQL)
    fks = {(fk.column, fk.referenced_table, fk.referenced_column) for fk in schema.tables["prescriptions"].foreign_keys}
    assert ("patient_id", "patients", "patient_id") in fks
    assert ("doctor_id", "doctors", "doctor_id") in fks
    assert schema.tables["prescriptions"].foreign_keys[0].on_delete == "CASCADE"


def test_unsupported_sql_reported_explicitly():
    schema = parse_schema("CREATE VIEW v AS SELECT 1; CREATE TABLE t (id INTEGER PRIMARY KEY);")
    assert "t" in schema.tables
    assert schema.unsupported_features
    assert any("VIEW" in item or "غير مدعومة" in item for item in schema.unsupported_features)
