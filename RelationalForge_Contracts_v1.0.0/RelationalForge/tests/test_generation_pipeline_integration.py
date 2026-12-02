"""End-to-end generation/SQLite/export smoke test using a hand-built schema.

The schema intentionally has no CHECK expressions so the test exercises the
real generation and SQLite path without depending on SQLGlot parsing behavior.
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import zipfile

from core.business_rule_validator import validate_generation_business_rules
from core.data_validator import DataValidator
from core.exporter import export_csv_bundle, export_json, export_sql, export_validation_report
from core.generation_engine import GenerationEngine
from core.schema_models import (
    ColumnDef,
    ColumnKind,
    DatabaseSchema,
    ForeignKey,
    GenerationConfig,
    PrimaryKey,
    TableSchema,
    UniqueConstraint,
)


def _column(name, kind, *, primary_key=False, unique=False, foreign_key=None):
    return ColumnDef(
        name=name,
        sql_type=kind.upper(),
        kind=ColumnKind(kind),
        nullable=False,
        is_primary_key=primary_key,
        unique=unique,
        foreign_key=foreign_key,
    )


def _sample_schema():
    customers = TableSchema(
        name="customers",
        columns=[
            _column("customer_id", "integer", primary_key=True),
            _column("name", "text"),
            _column("email", "text", unique=True),
        ],
        primary_key=PrimaryKey(columns=["customer_id"]),
    )
    products = TableSchema(
        name="products",
        columns=[
            _column("product_id", "integer", primary_key=True),
            _column("product_name", "text"),
            _column("price", "decimal"),
            _column("sku", "text", unique=True),
        ],
        primary_key=PrimaryKey(columns=["product_id"]),
    )
    customer_fk = ForeignKey(
        column="customer_id", referenced_table="customers", referenced_column="customer_id"
    )
    orders = TableSchema(
        name="orders",
        columns=[
            _column("order_id", "integer", primary_key=True),
            _column("customer_id", "integer", foreign_key=customer_fk),
            _column("order_date", "date"),
            _column("shipping_date", "date"),
            _column("status", "text"),
        ],
        primary_key=PrimaryKey(columns=["order_id"]),
        foreign_keys=[customer_fk],
    )
    order_fk = ForeignKey(column="order_id", referenced_table="orders", referenced_column="order_id")
    product_fk = ForeignKey(column="product_id", referenced_table="products", referenced_column="product_id")
    order_items = TableSchema(
        name="order_items",
        columns=[
            _column("item_id", "integer", primary_key=True),
            _column("order_id", "integer", foreign_key=order_fk),
            _column("product_id", "integer", foreign_key=product_fk),
            _column("quantity", "integer"),
        ],
        primary_key=PrimaryKey(columns=["item_id"]),
        foreign_keys=[order_fk, product_fk],
        unique_constraints=[UniqueConstraint(columns=["order_id", "product_id"])],
    )
    ddl = [
        "CREATE TABLE customers (customer_id INTEGER PRIMARY KEY NOT NULL, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE)",
        "CREATE TABLE products (product_id INTEGER PRIMARY KEY NOT NULL, product_name TEXT NOT NULL, price REAL NOT NULL, sku TEXT NOT NULL UNIQUE)",
        "CREATE TABLE orders (order_id INTEGER PRIMARY KEY NOT NULL, customer_id INTEGER NOT NULL REFERENCES customers(customer_id), order_date TEXT NOT NULL, shipping_date TEXT NOT NULL, status TEXT NOT NULL)",
        "CREATE TABLE order_items (item_id INTEGER PRIMARY KEY NOT NULL, order_id INTEGER NOT NULL REFERENCES orders(order_id), product_id INTEGER NOT NULL REFERENCES products(product_id), quantity INTEGER NOT NULL, UNIQUE(order_id, product_id))",
    ]
    schema = DatabaseSchema(
        tables={table.name: table for table in (customers, products, orders, order_items)},
        source_sql=";\n".join(ddl) + ";",
        sqlite_ddl=ddl,
    )
    return schema, ddl


def test_generation_to_sqlite_validation_and_exports_are_consistent():
    schema, ddl = _sample_schema()
    rules = {
        "relationship_counts": [
            {"child_table": "orders", "via_fk": "customer_id", "parent_table": "customers", "minimum": 1, "maximum": 2},
            {"child_table": "order_items", "via_fk": "order_id", "parent_table": "orders", "minimum": 1, "maximum": 2},
        ],
        "date_follows_parent": [
            {"table": "orders", "column": "shipping_date", "self_column": "order_date", "offset_days": [0, 7]}
        ],
    }
    config = GenerationConfig(
        records_per_table=5, seed=41, edge_case_mode=True, business_rules=rules
    )
    result = GenerationEngine(schema, config).generate()

    # Normal records: expected counts, foreign-key integrity and relationship limits.
    assert result.blocked_tables == []
    assert set(result.insertion_order) == set(schema.tables)
    assert all(len(result.valid_records[table]) == 5 for table in schema.tables)
    customer_ids = {row["customer_id"] for row in result.valid_records["customers"]}
    product_ids = {row["product_id"] for row in result.valid_records["products"]}
    order_ids = {row["order_id"] for row in result.valid_records["orders"]}
    assert all(row["customer_id"] in customer_ids for row in result.valid_records["orders"])
    assert all(row["order_id"] in order_ids and row["product_id"] in product_ids for row in result.valid_records["order_items"])

    for parent in result.valid_records["customers"]:
        related = sum(row["customer_id"] == parent["customer_id"] for row in result.valid_records["orders"])
        assert 1 <= related <= 2
    for parent in result.valid_records["orders"]:
        related = sum(row["order_id"] == parent["order_id"] for row in result.valid_records["order_items"])
        assert 1 <= related <= 2
    assert all(row["shipping_date"] >= row["order_date"] for row in result.valid_records["orders"])
    assert validate_generation_business_rules(schema, result, rules) == []

    # Valid, valid-edge and deliberately invalid datasets are checked separately.
    validation = DataValidator().validate(result)
    assert validation.status == "SUCCESS", validation.model_dump()
    assert validation.pragma_integrity_check.lower() == "ok"
    assert validation.pragma_foreign_key_check == []
    assert validation.expected_failures == result.total_invalid_records
    assert validation.unexpected_failures == 0
    assert validation.unexpected_successes == 0
    assert validation.unverified_failures == 0

    # SQL seed must execute against the reviewed DDL without FK or integrity errors.
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        for statement in ddl:
            connection.execute(statement)
        connection.executescript(export_sql(result))
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        connection.close()

    # CSV contains the normal and valid-edge rows only; no invalid test records.
    bundle = export_csv_bundle(result)
    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        assert set(archive.namelist()) == {f"{name}.csv" for name in result.insertion_order}
        for table in result.insertion_order:
            with archive.open(f"{table}.csv") as handle:
                rows = list(csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8-sig")))
            expected = len(result.valid_records.get(table, [])) + len(result.valid_edge_records.get(table, []))
            assert len(rows) == expected
            assert all(row["_record_type"] in {"valid", "valid_edge"} for row in rows)

    # Machine-readable outputs preserve verification status and generated data.
    payload = json.loads(export_json(result, validation))
    assert payload["validation_summary"]["status"] == "SUCCESS"
    assert payload["datasets"]["valid_records"]["orders"]
    report = json.loads(export_validation_report(validation, generation_result=result))
    assert report["overall_status"] == "SUCCESS"
