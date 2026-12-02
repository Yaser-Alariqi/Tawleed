from __future__ import annotations

from core.dependency_manager import analyze_dependencies
from core.schema_models import (
    ColumnDef,
    ColumnKind,
    DatabaseSchema,
    ForeignKey,
    PrimaryKey,
    TableSchema,
)


def _cycle_schema(*, nullable: bool = True, child_pk_type: str = "INTEGER", parent_ref: str = "id") -> DatabaseSchema:
    alpha_pk_kind = ColumnKind.INTEGER if child_pk_type == "INTEGER" else ColumnKind.TEXT
    alpha = TableSchema(
        name="alpha",
        columns=[
            ColumnDef(name="id", sql_type=child_pk_type, kind=alpha_pk_kind, nullable=False, is_primary_key=True),
            ColumnDef(
                name="beta_id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                nullable=nullable,
                foreign_key=ForeignKey(column="beta_id", referenced_table="beta", referenced_column=parent_ref),
            ),
        ],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[ForeignKey(column="beta_id", referenced_table="beta", referenced_column=parent_ref)],
    )
    beta = TableSchema(
        name="beta",
        columns=[
            ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER, nullable=False, is_primary_key=True),
            ColumnDef(
                name="alpha_id", sql_type="INTEGER", kind=ColumnKind.INTEGER, nullable=True,
                foreign_key=ForeignKey(column="alpha_id", referenced_table="alpha", referenced_column="id"),
            ),
        ],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[ForeignKey(column="alpha_id", referenced_table="alpha", referenced_column="id")],
    )
    return DatabaseSchema(tables={"alpha": alpha, "beta": beta})


def test_nullable_cycle_with_single_integer_primary_keys_is_deferred_safely():
    analysis = analyze_dependencies(_cycle_schema())
    assert analysis.cycles
    assert analysis.blocked_tables == set()
    assert any("قابلة للمعالجة" in item for item in analysis.warnings)


def test_cycle_with_non_integer_child_primary_key_is_blocked():
    analysis = analyze_dependencies(_cycle_schema(child_pk_type="TEXT"))
    assert analysis.blocked_tables == {"alpha", "beta"}
    assert any("ليس INTEGER" in item for item in analysis.warnings)


def test_cycle_with_not_null_foreign_key_is_blocked():
    analysis = analyze_dependencies(_cycle_schema(nullable=False))
    assert analysis.blocked_tables == {"alpha", "beta"}
    assert any("غير قابل لـ NULL" in item for item in analysis.warnings)


def test_cycle_referencing_non_primary_column_is_blocked():
    schema = _cycle_schema(parent_ref="external_code")
    schema.tables["beta"].columns.append(
        ColumnDef(name="external_code", sql_type="INTEGER", kind=ColumnKind.INTEGER, nullable=False, unique=True)
    )
    analysis = analyze_dependencies(schema)
    assert analysis.blocked_tables == {"alpha", "beta"}
    assert any("لا يشير مباشرةً إلى المفتاح INTEGER الأساسي" in item for item in analysis.warnings)
