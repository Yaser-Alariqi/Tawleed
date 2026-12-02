from core.generation_engine import GenerationEngine
from core.schema_models import GenerationConfig
from core.schema_parser import parse_schema
from models.schemas import (
    ECOMMERCE_SQL,
    MEDICAL_CLINIC_SQL,
    business_rules_for,
)


def build(sql: str, template: str):
    config = GenerationConfig(
        records_per_table=5,
        seed=17,
        business_rules=business_rules_for(template),
    )
    return GenerationEngine(parse_schema(sql), config).generate()


def test_foreign_keys_reference_existing_parents():
    result = build(MEDICAL_CLINIC_SQL, "medical_clinic")
    patient_ids = {row["patient_id"] for row in result.valid_records["patients"]}
    doctor_ids = {row["doctor_id"] for row in result.valid_records["doctors"]}
    assert patient_ids and doctor_ids
    for row in result.valid_records["prescriptions"]:
        assert row["patient_id"] in patient_ids
        assert row["doctor_id"] in doctor_ids

    ecommerce = build(ECOMMERCE_SQL, "ecommerce")
    order_ids = {row["order_id"] for row in ecommerce.valid_records["orders"]}
    product_ids = {row["product_id"] for row in ecommerce.valid_records["products"]}
    for row in ecommerce.valid_records["order_items"]:
        assert row["order_id"] in order_ids
        assert row["product_id"] in product_ids


def test_parent_tables_come_before_children():
    result = build(ECOMMERCE_SQL, "ecommerce")
    order = result.insertion_order
    assert order.index("customers") < order.index("orders")
    assert order.index("products") < order.index("order_items")
    assert order.index("orders") < order.index("order_items")


def test_configurable_business_rules_applied():
    medical = build(MEDICAL_CLINIC_SQL, "medical_clinic")
    patients = {row["patient_id"]: row for row in medical.valid_records["patients"]}
    for row in medical.valid_records["prescriptions"]:
        assert row["prescribed_date"] >= patients[row["patient_id"]]["registration_date"]

    ecommerce = build(ECOMMERCE_SQL, "ecommerce")
    for row in ecommerce.valid_records["orders"]:
        assert row["shipping_date"] >= row["order_date"]
    products = {row["product_id"]: row for row in ecommerce.valid_records["products"]}
    for row in ecommerce.valid_records["order_items"]:
        assert row["unit_price"] == products[row["product_id"]]["price"]
