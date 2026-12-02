from core.dependency_manager import analyze_dependencies
from core.schema_models import (
    ColumnDef,
    ColumnKind,
    DatabaseSchema,
    ForeignKey,
    PrimaryKey,
    TableSchema,
    UniqueConstraint,
)


def _table(name, columns, *, primary_key=None, foreign_keys=None, unique_constraints=None):
    return TableSchema(
        name=name,
        columns=columns,
        primary_key=primary_key,
        foreign_keys=foreign_keys or [],
        unique_constraints=unique_constraints or [],
    )


def _integer_column(name, *, nullable=True, unique=False, foreign_key=None):
    return ColumnDef(
        name=name,
        sql_type="INTEGER",
        kind=ColumnKind.INTEGER,
        nullable=nullable,
        unique=unique,
        foreign_key=foreign_key,
    )


def test_valid_foreign_key_to_single_primary_key_is_not_blocked():
    parent = _table(
        "parents",
        [_integer_column("id", nullable=False)],
        primary_key=PrimaryKey(columns=["id"]),
    )
    fk = ForeignKey(column="parent_id", referenced_table="parents", referenced_column="id")
    child = _table(
        "children",
        [_integer_column("id", nullable=False), _integer_column("parent_id", foreign_key=fk)],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[fk],
    )

    result = analyze_dependencies(DatabaseSchema(tables={"parents": parent, "children": child}))

    assert result.blocked_tables == set()
    assert result.order.index("parents") < result.order.index("children")


def test_valid_foreign_key_to_alternate_unique_column_is_supported():
    parent = _table(
        "parents",
        [_integer_column("id", nullable=False), _integer_column("external_id", unique=True)],
        primary_key=PrimaryKey(columns=["id"]),
    )
    fk = ForeignKey(column="parent_external_id", referenced_table="parents", referenced_column="external_id")
    child = _table(
        "children",
        [_integer_column("id", nullable=False), _integer_column("parent_external_id", foreign_key=fk)],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[fk],
    )

    result = analyze_dependencies(DatabaseSchema(tables={"parents": parent, "children": child}))

    assert result.blocked_tables == set()


def test_missing_parent_table_blocks_child_and_its_descendants():
    missing_fk = ForeignKey(column="ghost_id", referenced_table="ghosts", referenced_column="id")
    child = _table(
        "children",
        [_integer_column("id", nullable=False), _integer_column("ghost_id", foreign_key=missing_fk)],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[missing_fk],
    )
    grandchild_fk = ForeignKey(column="child_id", referenced_table="children", referenced_column="id")
    grandchild = _table(
        "grandchildren",
        [_integer_column("id", nullable=False), _integer_column("child_id", foreign_key=grandchild_fk)],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[grandchild_fk],
    )

    result = analyze_dependencies(DatabaseSchema(tables={"children": child, "grandchildren": grandchild}))

    assert result.blocked_tables == {"children", "grandchildren"}
    assert any("غير موجود" in warning for warning in result.warnings)
    assert any("يعتمد على جدول آخر" in warning for warning in result.warnings)


def test_missing_referenced_column_blocks_child():
    parent = _table(
        "parents", [_integer_column("id", nullable=False)], primary_key=PrimaryKey(columns=["id"])
    )
    fk = ForeignKey(column="parent_code", referenced_table="parents", referenced_column="unknown_code")
    child = _table(
        "children",
        [_integer_column("id", nullable=False), _integer_column("parent_code", foreign_key=fk)],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[fk],
    )

    result = analyze_dependencies(DatabaseSchema(tables={"parents": parent, "children": child}))

    assert "children" in result.blocked_tables
    assert any("غير موجود" in warning and "unknown_code" in warning for warning in result.warnings)


def test_non_unique_referenced_column_blocks_child():
    parent = _table(
        "parents", [_integer_column("id", nullable=False), _integer_column("code")],
        primary_key=PrimaryKey(columns=["id"]),
    )
    fk = ForeignKey(column="parent_code", referenced_table="parents", referenced_column="code")
    child = _table(
        "children",
        [_integer_column("id", nullable=False), _integer_column("parent_code", foreign_key=fk)],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[fk],
    )

    result = analyze_dependencies(DatabaseSchema(tables={"parents": parent, "children": child}))

    assert "children" in result.blocked_tables
    assert any("ليس مفتاحًا أساسيًا أو UNIQUE" in warning for warning in result.warnings)


def test_composite_foreign_key_is_not_misrepresented_as_independent_columns():
    parent = _table(
        "parent_versions",
        [_integer_column("tenant_id", nullable=False), _integer_column("version_id", nullable=False)],
        primary_key=PrimaryKey(columns=["tenant_id", "version_id"]),
    )
    fk1 = ForeignKey(
        column="tenant_id", referenced_table="parent_versions", referenced_column="tenant_id", is_composite=True
    )
    fk2 = ForeignKey(
        column="version_id", referenced_table="parent_versions", referenced_column="version_id", is_composite=True
    )
    child = _table(
        "child_rows",
        [
            _integer_column("id", nullable=False),
            _integer_column("tenant_id", foreign_key=fk1),
            _integer_column("version_id", foreign_key=fk2),
        ],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[fk1, fk2],
    )

    result = analyze_dependencies(DatabaseSchema(tables={"parent_versions": parent, "child_rows": child}))

    assert "child_rows" in result.blocked_tables
    assert any("العلاقة المركبة" in warning for warning in result.warnings)


def test_foreign_key_table_and_column_names_are_canonicalised_case_insensitively():
    parent = _table(
        "Parents", [_integer_column("ParentID", nullable=False)], primary_key=PrimaryKey(columns=["ParentID"])
    )
    fk = ForeignKey(column="parentid", referenced_table="parents", referenced_column="parentid")
    child = _table(
        "Children",
        [_integer_column("id", nullable=False), _integer_column("parentid", foreign_key=fk)],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[fk],
    )

    result = analyze_dependencies(DatabaseSchema(tables={"Parents": parent, "Children": child}))

    assert result.blocked_tables == set()
    assert fk.referenced_table == "Parents"
    assert fk.referenced_column == "ParentID"
    assert fk.column == "parentid"
    assert result.order.index("Parents") < result.order.index("Children")


def test_unique_constraint_can_be_a_single_column_parent_key():
    parent = _table(
        "parents",
        [_integer_column("id", nullable=False), _integer_column("code")],
        primary_key=PrimaryKey(columns=["id"]),
        unique_constraints=[UniqueConstraint(columns=["code"])],
    )
    fk = ForeignKey(column="parent_code", referenced_table="parents", referenced_column="code")
    child = _table(
        "children",
        [_integer_column("id", nullable=False), _integer_column("parent_code", foreign_key=fk)],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[fk],
    )

    result = analyze_dependencies(DatabaseSchema(tables={"parents": parent, "children": child}))

    assert result.blocked_tables == set()
