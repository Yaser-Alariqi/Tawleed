from core.generation_engine import GenerationEngine
from core.relational_manager import CheckEvaluator
from core.schema_models import GenerationConfig
from core.schema_parser import parse_schema
from models.schemas import ECOMMERCE_SQL, MEDICAL_CLINIC_SQL


def generate(sql: str, **kwargs):
    config = GenerationConfig(records_per_table=5, seed=11, **kwargs)
    return GenerationEngine(parse_schema(sql), config).generate()


def test_generates_type_compatible_values():
    result = generate(ECOMMERCE_SQL)
    for row in result.valid_records["products"]:
        assert isinstance(row["product_name"], str)
        assert isinstance(row["price"], (int, float)) and row["price"] > 0
        assert isinstance(row["stock_quantity"], int) and row["stock_quantity"] >= 0
    for row in result.valid_records["customers"]:
        assert isinstance(row["is_active"], bool)
        assert "@" in row["email"]


def test_reproducibility_with_same_seed():
    first = generate(MEDICAL_CLINIC_SQL)
    second = generate(MEDICAL_CLINIC_SQL)
    assert first.valid_records == second.valid_records


def test_not_null_constraints_respected():
    for sql in (MEDICAL_CLINIC_SQL, ECOMMERCE_SQL):
        schema = parse_schema(sql)
        result = generate(sql)
        for table_name, rows in result.valid_records.items():
            for column in schema.tables[table_name].columns:
                if not column.nullable:
                    assert all(row.get(column.name) is not None for row in rows)


def test_unique_constraints_respected():
    result = generate(ECOMMERCE_SQL)
    customers = result.valid_records["customers"]
    assert len({row["email"] for row in customers}) == len(customers)
    products = result.valid_records["products"]
    assert len({row["sku"] for row in products}) == len(products)
    items = result.valid_records["order_items"]
    assert len({(row["order_id"], row["product_id"]) for row in items}) == len(items)


def test_check_constraints_respected():
    result = generate(ECOMMERCE_SQL)
    schema = parse_schema(ECOMMERCE_SQL)
    evaluator = CheckEvaluator([c.expression for c in schema.tables["products"].check_constraints])
    for row in result.valid_records["products"]:
        assert evaluator.evaluate(row) is not False
        assert row["price"] > 0 and row["stock_quantity"] >= 0
    orders = result.valid_records["orders"]
    assert all(row["status"] in {"pending", "paid", "shipped", "delivered", "cancelled"} for row in orders)
