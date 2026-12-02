"""Focused edge-case generation tests independent of SQLGlot and Streamlit."""

from __future__ import annotations

from core.edge_case_engine import EdgeCaseEngine
from core.schema_models import (
    CheckConstraint,
    ColumnDef,
    ColumnKind,
    DatabaseSchema,
    ForeignKey,
    PrimaryKey,
    TableSchema,
    UniqueConstraint,
)


class _Evaluator:
    expressions = ['"amount" >= 0']

    def evaluate(self, row):
        value = row.get("amount")
        # SQLite CHECK expressions evaluate to NULL (accepted) for NULL input;
        # NOT NULL is a separate constraint and must be tested independently.
        return True if value is None else value >= 0


def _engine(tables, records, evaluator=None):
    schema = DatabaseSchema(tables=tables)
    return EdgeCaseEngine(
        schema=schema,
        valid_records=records,
        stats=object(),
        fake=object(),
        evaluator_factory=lambda _table: evaluator or _Evaluator(),
    )


def test_invalid_specs_keep_their_exact_constraint_metadata():
    parent = TableSchema(
        name="customers",
        columns=[ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER, nullable=False, is_primary_key=True)],
        primary_key=PrimaryKey(columns=["id"]),
    )
    fk = ForeignKey(column="customer_id", referenced_table="customers", referenced_column="id")
    orders = TableSchema(
        name="orders",
        columns=[
            ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER, nullable=False, is_primary_key=True),
            ColumnDef(name="order_no", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False, unique=True),
            ColumnDef(name="amount", sql_type="REAL", kind=ColumnKind.DECIMAL, nullable=False,
                      check_expressions=['"amount" >= 0']),
            ColumnDef(name="customer_id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                      nullable=False, foreign_key=fk),
        ],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[fk],
        check_constraints=[CheckConstraint(expression='"amount" >= 0', columns=["amount"])],
    )
    engine = _engine(
        {"customers": parent, "orders": orders},
        {
            "customers": [{"id": 1}],
            "orders": [{"id": 1, "order_no": "A-1", "amount": 10, "customer_id": 1}],
        },
    )

    invalid = engine.generate_constraint_violations()
    metadata = [item for item in engine.violation_metadata if item.table == "orders"]

    assert len(invalid["orders"]) == 5
    assert [item.intended_constraint for item in metadata] == [
        "PRIMARY KEY", "UNIQUE", "FOREIGN KEY", "NOT NULL", "CHECK"
    ]
    assert [item.row_index for item in metadata] == list(range(5))
    assert [item.intended_columns for item in metadata] == [
        ["id"], ["order_no"], ["customer_id"], ["order_no"], ["amount"]
    ]
    assert metadata[2].intended_detail == "customer_id->customers.id"
    assert metadata[4].intended_detail == '"amount" >= 0'
    assert all(item.expected_validation_outcome == "expected_failure" for item in metadata)
    # Every intended violation is isolated from the other simple constraints.
    rows = invalid["orders"]
    assert rows[0]["id"] == 1 and rows[0]["order_no"] != "A-1"
    assert rows[1]["id"] != 1 and rows[1]["order_no"] == "A-1"
    assert rows[2]["customer_id"] != 1
    assert rows[3]["order_no"] is None
    assert rows[4]["amount"] < 0


def test_nullable_unique_column_does_not_generate_false_duplicate_test():
    table = TableSchema(
        name="profiles",
        columns=[
            ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER, nullable=False, is_primary_key=True),
            ColumnDef(name="email", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=True, unique=True),
        ],
        primary_key=PrimaryKey(columns=["id"]),
    )
    engine = _engine({"profiles": table}, {"profiles": [{"id": 1, "email": None}]})

    invalid = engine.generate_constraint_violations()

    # PK duplication remains available; the nullable UNIQUE test is skipped
    # because SQLite permits multiple NULLs in UNIQUE columns.
    assert len(invalid["profiles"]) == 1
    assert engine.violation_metadata[0].intended_constraint == "PRIMARY KEY"
    assert any("لا توجد قيمة غير فارغة" in warning for warning in engine.warnings)


def test_nullable_composite_unique_column_does_not_generate_false_test():
    table = TableSchema(
        name="memberships",
        columns=[
            ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER, nullable=False, is_primary_key=True),
            ColumnDef(name="group_code", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=True),
            ColumnDef(name="member_code", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=True),
        ],
        primary_key=PrimaryKey(columns=["id"]),
        unique_constraints=[UniqueConstraint(columns=["group_code", "member_code"])],
    )
    engine = _engine(
        {"memberships": table},
        {"memberships": [{"id": 1, "group_code": None, "member_code": "M-1"}]},
    )

    invalid = engine.generate_constraint_violations()

    assert len(invalid["memberships"]) == 1
    assert engine.violation_metadata[0].intended_constraint == "PRIMARY KEY"
    assert any("يسمح بتكراره" in warning for warning in engine.warnings)


def test_valid_edge_rows_receive_fresh_composite_text_and_integer_primary_keys():
    table = TableSchema(
        name="tenant_items",
        columns=[
            ColumnDef(name="tenant_code", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False, is_primary_key=True),
            ColumnDef(name="item_id", sql_type="INTEGER", kind=ColumnKind.INTEGER, nullable=False, is_primary_key=True),
            ColumnDef(name="description", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False),
        ],
        primary_key=PrimaryKey(columns=["tenant_code", "item_id"]),
    )
    engine = _engine(
        {"tenant_items": table},
        {"tenant_items": [{"tenant_code": "TENANT-A", "item_id": 1, "description": "base"}]},
    )

    edge_records, _ = engine.generate_valid_edge_cases()

    assert edge_records["tenant_items"]
    existing_keys = {("TENANT-A", 1)}
    for row in edge_records["tenant_items"]:
        key = (row["tenant_code"], row["item_id"])
        assert key not in existing_keys
        existing_keys.add(key)


def test_short_text_primary_key_uses_a_valid_length_unique_replacement():
    table = TableSchema(
        name="short_codes",
        columns=[
            ColumnDef(name="code", sql_type="VARCHAR(1)", kind=ColumnKind.TEXT,
                      nullable=False, is_primary_key=True, max_length=1),
            ColumnDef(name="label", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False),
        ],
        primary_key=PrimaryKey(columns=["code"]),
    )
    engine = _engine({"short_codes": table}, {"short_codes": [{"code": "A", "label": "base"}]})

    edge_records, _ = engine.generate_valid_edge_cases()

    assert edge_records["short_codes"]
    assert all(len(row["code"]) == 1 for row in edge_records["short_codes"])
    assert len({row["code"] for row in edge_records["short_codes"]} | {"A"}) == len(edge_records["short_codes"]) + 1


def test_composite_unique_collision_is_resolved_without_breaking_the_tuple():
    table = TableSchema(
        name="memberships",
        columns=[
            ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER, nullable=False, is_primary_key=True),
            ColumnDef(name="group_code", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False),
            ColumnDef(name="member_code", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False),
        ],
        primary_key=PrimaryKey(columns=["id"]),
        unique_constraints=[UniqueConstraint(columns=["group_code", "member_code"])],
    )
    base = {"id": 1, "group_code": "G-1", "member_code": "M-1"}
    engine = _engine({"memberships": table}, {"memberships": [base]})

    repaired = engine._fresh_unique_values(
        table,
        {"id": 2, "group_code": "G-1", "member_code": "M-1"},
        [base],
    )

    assert repaired is not None
    assert (repaired["group_code"], repaired["member_code"]) != ("G-1", "M-1")


def test_nullable_unique_value_is_not_changed_to_fabricate_uniqueness():
    table = TableSchema(
        name="profiles",
        columns=[
            ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER, nullable=False, is_primary_key=True),
            ColumnDef(name="email", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=True, unique=True),
        ],
        primary_key=PrimaryKey(columns=["id"]),
    )
    engine = _engine({"profiles": table}, {"profiles": [{"id": 1, "email": None}]})

    repaired = engine._fresh_unique_values(table, {"id": 2, "email": None}, [{"id": 1, "email": None}])

    assert repaired == {"id": 2, "email": None}


def test_constraint_violations_support_text_primary_keys():
    table = TableSchema(
        name="short_codes",
        columns=[
            ColumnDef(name="code", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False, is_primary_key=True),
            ColumnDef(name="slug", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False, unique=True),
            ColumnDef(name="label", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False),
        ],
        primary_key=PrimaryKey(columns=["code"]),
    )
    engine = _engine(
        {"short_codes": table},
        {"short_codes": [{"code": "A-1", "slug": "first", "label": "label"}]},
    )

    invalid = engine.generate_constraint_violations()
    metadata = engine.violation_metadata

    assert metadata[0].intended_constraint == "PRIMARY KEY"
    assert invalid["short_codes"][0]["code"] == "A-1"
    assert invalid["short_codes"][0]["slug"] != "first"
    assert any(item.intended_constraint == "UNIQUE" for item in metadata)


def test_constraint_violations_support_composite_primary_keys():
    table = TableSchema(
        name="memberships",
        columns=[
            ColumnDef(name="tenant_code", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False, is_primary_key=True),
            ColumnDef(name="member_id", sql_type="INTEGER", kind=ColumnKind.INTEGER, nullable=False, is_primary_key=True),
            ColumnDef(name="email", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False, unique=True),
            ColumnDef(name="display_name", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False),
        ],
        primary_key=PrimaryKey(columns=["tenant_code", "member_id"]),
    )
    engine = _engine(
        {"memberships": table},
        {"memberships": [{"tenant_code": "T-1", "member_id": 4, "email": "one@example.test", "display_name": "One"}]},
    )

    invalid = engine.generate_constraint_violations()
    metadata = engine.violation_metadata

    assert metadata[0].intended_constraint == "PRIMARY KEY"
    duplicate_pk_row = invalid["memberships"][0]
    assert (duplicate_pk_row["tenant_code"], duplicate_pk_row["member_id"]) == ("T-1", 4)
    assert duplicate_pk_row["email"] != "one@example.test"
    assert any(item.intended_constraint == "UNIQUE" for item in metadata)


def test_invalid_tests_avoid_collisions_with_valid_edge_rows():
    """Invalid rows must isolate their intended violation from edge rows too."""
    table = TableSchema(
        name="profiles",
        columns=[
            ColumnDef(
                name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                nullable=False, is_primary_key=True,
            ),
            ColumnDef(name="display_name", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False),
            ColumnDef(
                name="email", sql_type="TEXT", kind=ColumnKind.TEXT,
                nullable=False, unique=True,
            ),
        ],
        primary_key=PrimaryKey(columns=["id"]),
    )
    valid = {"profiles": [{"id": 1, "display_name": "A", "email": "a@example.test"}]}
    valid_edges = {
        "profiles": [{"id": 2, "display_name": "B", "email": "b@example.test"}]
    }
    engine = EdgeCaseEngine(
        schema=DatabaseSchema(tables={"profiles": table}),
        valid_records=valid,
        valid_edge_records=valid_edges,
        stats=object(),
        fake=object(),
        evaluator_factory=lambda _table: _Evaluator(),
    )

    invalid = engine.generate_constraint_violations()["profiles"]
    metadata = engine.violation_metadata
    existing_ids = {1, 2}

    # PK test intentionally duplicates id=1, but its non-PK unique value must
    # be new so PK is the only failing constraint.
    pk_test = next(row for row, item in zip(invalid, metadata) if item.intended_constraint == "PRIMARY KEY")
    assert pk_test["id"] == 1
    assert pk_test["email"] not in {"a@example.test", "b@example.test"}

    # UNIQUE and NOT NULL tests use a primary key not found in either dataset.
    for row, item in zip(invalid, metadata):
        if item.intended_constraint in {"UNIQUE", "NOT NULL"}:
            assert row["id"] not in existing_ids


def test_invalid_foreign_key_value_avoids_valid_edge_parent_keys():
    parent = TableSchema(
        name="parents",
        columns=[ColumnDef(
            name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
            nullable=False, is_primary_key=True,
        )],
        primary_key=PrimaryKey(columns=["id"]),
    )
    fk = ForeignKey(column="parent_id", referenced_table="parents", referenced_column="id")
    child = TableSchema(
        name="children",
        columns=[
            ColumnDef(
                name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                nullable=False, is_primary_key=True,
            ),
            ColumnDef(
                name="parent_id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                nullable=False, foreign_key=fk,
            ),
            ColumnDef(name="label", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False),
        ],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[fk],
    )
    valid = {
        "parents": [{"id": 1}],
        "children": [{"id": 1, "parent_id": 1, "label": "C"}],
    }
    valid_edges = {"parents": [{"id": 100001}]}
    engine = EdgeCaseEngine(
        schema=DatabaseSchema(tables={"parents": parent, "children": child}),
        valid_records=valid,
        valid_edge_records=valid_edges,
        stats=object(),
        fake=object(),
        evaluator_factory=lambda _table: _Evaluator(),
    )

    invalid = engine.generate_constraint_violations()
    fk_row_index = next(
        item.row_index for item in engine.violation_metadata
        if item.table == "children" and item.intended_constraint == "FOREIGN KEY"
    )
    target = invalid["children"][fk_row_index]["parent_id"]
    assert target not in {1, 100001}
