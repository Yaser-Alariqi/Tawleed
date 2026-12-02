from __future__ import annotations

from core.business_rule_validator import validate_generation_business_rules
from core.schema_models import (
    ColumnDef,
    DatabaseSchema,
    ForeignKey,
    GenerationConfig,
    GenerationResult,
    TableSchema,
)


def make_data():
    customers = TableSchema(
        name="customers",
        columns=[ColumnDef(name="customer_id", sql_type="INTEGER", is_primary_key=True, nullable=False),
                 ColumnDef(name="created_at", sql_type="DATE", kind="date", nullable=False)],
    )
    orders = TableSchema(
        name="orders",
        columns=[ColumnDef(name="order_id", sql_type="INTEGER", is_primary_key=True, nullable=False),
                 ColumnDef(name="customer_id", sql_type="INTEGER", nullable=False,
                           foreign_key=ForeignKey(column="customer_id", referenced_table="customers", referenced_column="customer_id")),
                 ColumnDef(name="order_date", sql_type="DATE", kind="date", nullable=False)],
    )
    schema = DatabaseSchema(tables={"customers": customers, "orders": orders})
    result = GenerationResult(
        parsed_schema=schema,
        config=GenerationConfig(records_per_table=1),
        insertion_order=["customers", "orders"],
        valid_records={
            "customers": [{"customer_id": 1, "created_at": "2025-03-10"}],
            "orders": [{"order_id": 1, "customer_id": 1, "order_date": "2025-03-09"}],
        },
    )
    rules = {
        "date_follows_parent": [{
            "table": "orders", "column": "order_date", "via_fk": "customer_id",
            "parent_column": "created_at", "offset_days": [0, 30],
        }]
    }
    return schema, result, rules


def test_business_rule_validator_detects_child_date_before_parent_date():
    schema, result, rules = make_data()
    issues = validate_generation_business_rules(schema, result, rules)
    assert len(issues) == 1
    assert issues[0]["table"] == "orders"


def test_business_rule_validator_accepts_valid_parent_date_order():
    schema, result, rules = make_data()
    result.valid_records["orders"][0]["order_date"] = "2025-03-10"
    assert validate_generation_business_rules(schema, result, rules) == []


def test_business_rule_validator_reports_ambiguous_timezone_comparison():
    schema, result, rules = make_data()
    result.valid_records["customers"][0]["created_at"] = "2025-03-10"
    result.valid_records["orders"][0]["order_date"] = "2025-03-11T00:00:00+03:00"
    issues = validate_generation_business_rules(schema, result, rules)
    assert len(issues) == 1
    assert "منطقة زمنية" in issues[0]["message"]


def test_business_rule_validator_reports_unparseable_date_instead_of_crashing():
    schema, result, rules = make_data()
    result.valid_records["orders"][0]["order_date"] = "not-a-date"
    issues = validate_generation_business_rules(schema, result, rules)
    assert len(issues) == 1
    assert "تعذر تفسير" in issues[0]["message"]


def test_business_rule_validator_detects_minimum_related_records():
    from core.schema_models import ColumnDef, DatabaseSchema, ForeignKey, GenerationConfig, GenerationResult, TableSchema

    orders = TableSchema(
        name="orders",
        columns=[ColumnDef(name="order_id", sql_type="INTEGER", is_primary_key=True, nullable=False)],
    )
    items = TableSchema(
        name="order_items",
        columns=[
            ColumnDef(name="item_id", sql_type="INTEGER", is_primary_key=True, nullable=False),
            ColumnDef(name="order_id", sql_type="INTEGER", nullable=False,
                      foreign_key=ForeignKey(column="order_id", referenced_table="orders", referenced_column="order_id")),
        ],
    )
    schema = DatabaseSchema(tables={"orders": orders, "order_items": items})
    result = GenerationResult(
        parsed_schema=schema,
        config=GenerationConfig(records_per_table=2),
        insertion_order=["orders", "order_items"],
        valid_records={
            "orders": [{"order_id": 1}, {"order_id": 2}],
            "order_items": [{"item_id": 1, "order_id": 1}],
        },
    )
    rules = {"relationship_counts": [{
        "parent_table": "orders", "child_table": "order_items", "via_fk": "order_id",
        "minimum": 1, "maximum": None,
    }]}
    issues = validate_generation_business_rules(schema, result, rules)
    assert len(issues) == 1
    assert issues[0]["table"] == "orders"
    assert issues[0]["actual_count"] == 0
    assert "الحد الأدنى 1" in issues[0]["message"]


def test_business_rule_validator_detects_maximum_related_records():
    from core.schema_models import ColumnDef, DatabaseSchema, ForeignKey, GenerationConfig, GenerationResult, TableSchema

    orders = TableSchema(
        name="orders",
        columns=[ColumnDef(name="order_id", sql_type="INTEGER", is_primary_key=True, nullable=False)],
    )
    items = TableSchema(
        name="order_items",
        columns=[
            ColumnDef(name="item_id", sql_type="INTEGER", is_primary_key=True, nullable=False),
            ColumnDef(name="order_id", sql_type="INTEGER", nullable=False,
                      foreign_key=ForeignKey(column="order_id", referenced_table="orders", referenced_column="order_id")),
        ],
    )
    schema = DatabaseSchema(tables={"orders": orders, "order_items": items})
    result = GenerationResult(
        parsed_schema=schema,
        config=GenerationConfig(records_per_table=2),
        insertion_order=["orders", "order_items"],
        valid_records={
            "orders": [{"order_id": 1}],
            "order_items": [{"item_id": 1, "order_id": 1}, {"item_id": 2, "order_id": 1}],
        },
    )
    rules = {"relationship_counts": [{
        "parent_table": "orders", "child_table": "order_items", "via_fk": "order_id",
        "minimum": None, "maximum": 1,
    }]}
    issues = validate_generation_business_rules(schema, result, rules)
    assert len(issues) == 1
    assert issues[0]["actual_count"] == 2
    assert "الحد الأقصى 1" in issues[0]["message"]


def test_minimum_related_records_counts_valid_edge_child_records_too():
    from core.schema_models import ColumnDef, DatabaseSchema, ForeignKey, GenerationConfig, GenerationResult, TableSchema

    parent = TableSchema(name="orders", columns=[ColumnDef(name="order_id", sql_type="INTEGER", is_primary_key=True, nullable=False)])
    child = TableSchema(name="items", columns=[
        ColumnDef(name="item_id", sql_type="INTEGER", is_primary_key=True, nullable=False),
        ColumnDef(name="order_id", sql_type="INTEGER", nullable=False, foreign_key=ForeignKey(column="order_id", referenced_table="orders", referenced_column="order_id")),
    ])
    schema = DatabaseSchema(tables={"orders": parent, "items": child})
    result = GenerationResult(
        parsed_schema=schema, config=GenerationConfig(), insertion_order=["orders", "items"],
        valid_records={"orders": [{"order_id": 1}], "items": []},
        valid_edge_records={"items": [{"item_id": 99, "order_id": 1}]},
    )
    rules = {"relationship_counts": [{"parent_table": "orders", "child_table": "items", "via_fk": "order_id", "minimum": 1, "maximum": None}]}
    assert validate_generation_business_rules(schema, result, rules) == []
