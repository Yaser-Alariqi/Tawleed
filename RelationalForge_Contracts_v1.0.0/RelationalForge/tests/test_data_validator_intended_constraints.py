"""SQLite integration checks for deliberately invalid records.

These tests intentionally do not import SQLGlot: the validator's contract can
be tested directly against a small, explicit SQLite schema.
"""

from __future__ import annotations

from core.data_validator import DataValidator
from core.schema_models import (
    CheckConstraint,
    ColumnDef,
    ColumnKind,
    DatabaseSchema,
    EdgeCaseRecord,
    ForeignKey,
    GenerationConfig,
    GenerationResult,
    PrimaryKey,
    TableSchema,
    UniqueConstraint,
)


DDL = [
    'CREATE TABLE "parent" ("id" INTEGER PRIMARY KEY NOT NULL)',
    '''CREATE TABLE "sample" (
        "id" INTEGER PRIMARY KEY NOT NULL,
        "code" TEXT NOT NULL UNIQUE,
        "price" REAL NOT NULL CHECK ("price" >= 0),
        "category" TEXT NOT NULL CHECK ("category" IN ('A', 'B')),
        "parent_id" INTEGER NOT NULL,
        FOREIGN KEY ("parent_id") REFERENCES "parent" ("id")
    )''',
]


VALID_PARENT = [{"id": 1}]
VALID_SAMPLE = [
    {"id": 1, "code": "valid-1", "price": 12.5, "category": "A", "parent_id": 1}
]


def _meta(
    index: int,
    constraint: str,
    columns: list[str],
    detail: str | None = None,
) -> EdgeCaseRecord:
    return EdgeCaseRecord(
        table="sample",
        column=columns[0],
        category="constraint_violation",
        value=index,
        description=f"تجربة قيد {constraint}",
        expected_validation_outcome="expected_failure",
        row_index=index,
        intended_constraint=constraint,
        intended_columns=columns,
        intended_detail=detail,
    )


def _result(
    invalid_rows: list[dict],
    constraints: list[tuple[str, list[str], str | None]],
) -> GenerationResult:
    parent = TableSchema(
        name="parent",
        columns=[ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                           nullable=False, is_primary_key=True)],
        primary_key=PrimaryKey(columns=["id"]),
    )
    parent_fk = ForeignKey(
        column="parent_id", referenced_table="parent", referenced_column="id"
    )
    sample = TableSchema(
        name="sample",
        columns=[
            ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                      nullable=False, is_primary_key=True),
            ColumnDef(name="code", sql_type="TEXT", kind=ColumnKind.TEXT,
                      nullable=False, unique=True),
            ColumnDef(name="price", sql_type="REAL", kind=ColumnKind.DECIMAL,
                      nullable=False, check_expressions=["price >= 0"]),
            ColumnDef(name="category", sql_type="TEXT", kind=ColumnKind.TEXT,
                      nullable=False, check_expressions=["category IN ('A', 'B')"]),
            ColumnDef(name="parent_id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                      nullable=False, foreign_key=parent_fk),
        ],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[parent_fk],
        check_constraints=[
            CheckConstraint(expression="price >= 0", columns=["price"]),
            CheckConstraint(expression="category IN ('A', 'B')", columns=["category"]),
        ],
    )
    return GenerationResult(
        parsed_schema=DatabaseSchema(tables={"parent": parent, "sample": sample}, sqlite_ddl=DDL),
        config=GenerationConfig(records_per_table=1, edge_case_mode=True, seed=1),
        insertion_order=["parent", "sample"],
        valid_records={"parent": VALID_PARENT, "sample": VALID_SAMPLE},
        invalid_records={"sample": invalid_rows},
        edge_case_metadata=[
            _meta(
                i,
                name,
                columns,
                detail,
            )
            for i, (name, columns, detail) in enumerate(constraints)
        ],
    )


def test_invalid_rows_fail_for_the_constraint_they_target():
    rows = [
        # Duplicate primary key, with other unique values kept fresh.
        {"id": 1, "code": "pk-case", "price": 9, "category": "A", "parent_id": 1},
        # Duplicate UNIQUE code, with a fresh primary key.
        {"id": 2, "code": "valid-1", "price": 9, "category": "A", "parent_id": 1},
        # NOT NULL only.
        {"id": 3, "code": "not-null-case", "price": 9, "category": None, "parent_id": 1},
        # CHECK only.
        {"id": 4, "code": "check-case", "price": -1, "category": "A", "parent_id": 1},
        # FOREIGN KEY only.
        {"id": 5, "code": "fk-case", "price": 9, "category": "A", "parent_id": 999},
    ]
    result = _result(
        rows,
        [
            ("PRIMARY KEY", ["id"], None),
            ("UNIQUE", ["code"], None),
            ("NOT NULL", ["category"], None),
            ("CHECK", ["price"], "price >= 0"),
            ("FOREIGN KEY", ["parent_id"], "parent_id->parent.id"),
        ],
    )

    summary = DataValidator().validate(result)

    invalid_details = [item for item in summary.details if item.record_type == "invalid_test"]
    assert len(invalid_details) == 5
    assert all(item.status == "EXPECTED_FAILURE" for item in invalid_details)
    assert summary.expected_failures == 5
    assert summary.unexpected_failures == 0
    assert summary.unexpected_successes == 0
    assert summary.status == "SUCCESS"


def test_invalid_row_rejected_for_wrong_constraint_is_unexpected():
    # The test is declared as CHECK, but NULL causes SQLite to stop at NOT NULL.
    rows = [
        {"id": 2, "code": "wrong-reason", "price": -1, "category": None, "parent_id": 1}
    ]
    result = _result(rows, [("CHECK", ["price"], "price >= 0")])

    summary = DataValidator().validate(result)

    detail = next(item for item in summary.details if item.record_type == "invalid_test")
    assert detail.status == "UNEXPECTED_FAILURE"
    assert detail.error_type == "NOT NULL"
    assert "كان الاختبار يستهدف CHECK" in detail.message
    assert summary.expected_failures == 0
    assert summary.unexpected_failures == 1
    assert summary.status == "UNEXPECTED_FAILURE"


def test_legacy_invalid_record_without_intent_is_not_reported_as_verified():
    rows = [
        {"id": 1, "code": "legacy", "price": 9, "category": "A", "parent_id": 1}
    ]
    result = _result(rows, [("UNIQUE", ["code"], None)])
    result.edge_case_metadata = []

    summary = DataValidator().validate(result)

    detail = next(item for item in summary.details if item.record_type == "invalid_test")
    assert detail.status == "UNVERIFIED_FAILURE"
    assert "لا توجد بيانات وصفية" in detail.message
    assert summary.expected_failures == 0
    assert summary.unverified_failures == 1
    assert summary.unexpected_failures == 0
    assert summary.status == "UNEXPECTED_FAILURE"


def test_unique_error_must_match_the_exact_target_column():
    rows = [
        {"id": 2, "code": "valid-1", "price": 9, "category": "A", "parent_id": 1}
    ]
    result = _result(rows, [("UNIQUE", ["category"], None)])

    summary = DataValidator().validate(result)

    detail = next(item for item in summary.details if item.record_type == "invalid_test")
    assert detail.error_type == "UNIQUE"
    assert detail.status == "UNEXPECTED_FAILURE"
    assert "أبلغ عن تعارض في ('code',)" in detail.message
    assert summary.expected_failures == 0
    assert summary.unexpected_failures == 1


def test_duplicate_metadata_for_same_invalid_row_is_unverified():
    rows = [
        {"id": 2, "code": "valid-1", "price": 9, "category": "A", "parent_id": 1}
    ]
    result = _result(rows, [("UNIQUE", ["code"], None)])
    result.edge_case_metadata.append(result.edge_case_metadata[0].model_copy(deep=True))

    summary = DataValidator().validate(result)

    detail = next(item for item in summary.details if item.record_type == "invalid_test")
    assert detail.status == "UNVERIFIED_FAILURE"
    assert "أكثر من بيانات وصفية" in detail.message
    assert summary.unverified_failures == 1


def test_unknown_constraint_label_fails_closed_as_unverified():
    rows = [
        {"id": 2, "code": "valid-1", "price": 9, "category": "A", "parent_id": 1}
    ]
    result = _result(rows, [("SOMETHING_ELSE", ["code"], None)])

    summary = DataValidator().validate(result)

    detail = next(item for item in summary.details if item.record_type == "invalid_test")
    assert detail.status == "UNVERIFIED_FAILURE"
    assert "نوع القيد المقصود غير معروف" in detail.message


def test_foreign_key_failure_must_match_the_target_relationship():
    ddl = [
        'CREATE TABLE "parent_a" ("id" INTEGER PRIMARY KEY NOT NULL)',
        'CREATE TABLE "parent_b" ("id" INTEGER PRIMARY KEY NOT NULL)',
        '''CREATE TABLE "child" (
            "id" INTEGER PRIMARY KEY NOT NULL,
            "a_id" INTEGER NOT NULL,
            "b_id" INTEGER NOT NULL,
            FOREIGN KEY ("a_id") REFERENCES "parent_a" ("id"),
            FOREIGN KEY ("b_id") REFERENCES "parent_b" ("id")
        )''',
    ]
    parent_a_fk = ForeignKey(column="a_id", referenced_table="parent_a", referenced_column="id")
    parent_b_fk = ForeignKey(column="b_id", referenced_table="parent_b", referenced_column="id")
    parent_a = TableSchema(
        name="parent_a",
        columns=[ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                           nullable=False, is_primary_key=True)],
        primary_key=PrimaryKey(columns=["id"]),
    )
    parent_b = TableSchema(
        name="parent_b",
        columns=[ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                           nullable=False, is_primary_key=True)],
        primary_key=PrimaryKey(columns=["id"]),
    )
    child = TableSchema(
        name="child",
        columns=[
            ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                      nullable=False, is_primary_key=True),
            ColumnDef(name="a_id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                      nullable=False, foreign_key=parent_a_fk),
            ColumnDef(name="b_id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                      nullable=False, foreign_key=parent_b_fk),
        ],
        primary_key=PrimaryKey(columns=["id"]),
        foreign_keys=[parent_a_fk, parent_b_fk],
    )
    result = GenerationResult(
        parsed_schema=DatabaseSchema(
            tables={"parent_a": parent_a, "parent_b": parent_b, "child": child},
            sqlite_ddl=ddl,
        ),
        config=GenerationConfig(records_per_table=1, edge_case_mode=True, seed=1),
        insertion_order=["parent_a", "parent_b", "child"],
        valid_records={
            "parent_a": [{"id": 1}],
            "parent_b": [{"id": 2}],
        },
        invalid_records={"child": [{"id": 1, "a_id": 999, "b_id": 2}]},
        edge_case_metadata=[
            EdgeCaseRecord(
                table="child",
                column="b_id",
                category="constraint_violation",
                value=999,
                description="استهداف علاقة غير مطابقة",
                expected_validation_outcome="expected_failure",
                row_index=0,
                intended_constraint="FOREIGN KEY",
                intended_columns=["b_id"],
                intended_detail="b_id->parent_b.id",
            )
        ],
    )

    summary = DataValidator().validate(result)

    detail = next(item for item in summary.details if item.record_type == "invalid_test")
    assert detail.status == "UNEXPECTED_FAILURE"
    assert "المفتاح الخارجي المستهدف" in detail.message
    assert summary.expected_failures == 0
    assert summary.unexpected_failures == 1


def test_missing_invalid_row_for_metadata_is_recorded_as_unverified():
    result = _result([], [("UNIQUE", ["code"], None)])

    summary = DataValidator().validate(result)

    assert summary.unverified_failures == 1
    assert any("بيانات وصفية يتيمة" in message for message in summary.setup_errors)
    assert summary.status == "UNEXPECTED_FAILURE"


def test_metadata_row_index_is_scoped_to_the_exact_invalid_record():
    rows = [
        # This row duplicates the PK but has no metadata.
        {"id": 1, "code": "new-code", "price": 9, "category": "A", "parent_id": 1},
        # This row duplicates UNIQUE code and is explicitly mapped to row 1.
        {"id": 2, "code": "valid-1", "price": 9, "category": "A", "parent_id": 1},
    ]
    result = _result(rows, [("UNIQUE", ["code"], None)])
    result.edge_case_metadata[0].row_index = 1

    summary = DataValidator().validate(result)

    details = [item for item in summary.details if item.record_type == "invalid_test"]
    assert [item.status for item in details] == ["UNVERIFIED_FAILURE", "EXPECTED_FAILURE"]
    assert details[1].row_index == 1
    assert summary.unverified_failures == 1
    assert summary.expected_failures == 1


def test_check_failure_with_multiple_same_column_checks_is_not_guessed():
    ddl = [
        '''CREATE TABLE "checked" (
            "id" INTEGER PRIMARY KEY NOT NULL,
            "price" REAL NOT NULL CHECK ("price" >= 0) CHECK ("price" <= 100)
        )'''
    ]
    table = TableSchema(
        name="checked",
        columns=[
            ColumnDef(name="id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                      nullable=False, is_primary_key=True),
            ColumnDef(name="price", sql_type="REAL", kind=ColumnKind.DECIMAL,
                      nullable=False),
        ],
        primary_key=PrimaryKey(columns=["id"]),
        check_constraints=[
            CheckConstraint(expression='"price" >= 0', columns=["price"]),
            CheckConstraint(expression='"price" <= 100', columns=["price"]),
        ],
    )
    result = GenerationResult(
        parsed_schema=DatabaseSchema(tables={"checked": table}, sqlite_ddl=ddl),
        config=GenerationConfig(records_per_table=1, edge_case_mode=True, seed=1),
        insertion_order=["checked"],
        invalid_records={"checked": [{"id": 2, "price": -1}]},
        edge_case_metadata=[
            EdgeCaseRecord(
                table="checked",
                column="price",
                category="constraint_violation",
                value=-1,
                description="اختبار CHECK معين دون معرفة أي شرط خالفه SQLite",
                expected_validation_outcome="expected_failure",
                row_index=0,
                intended_constraint="CHECK",
                intended_columns=["price"],
                intended_detail='"price" >= 0',
            )
        ],
    )

    summary = DataValidator().validate(result)

    detail = next(item for item in summary.details if item.record_type == "invalid_test")
    assert detail.status == "UNVERIFIED_FAILURE"
    assert "أكثر من CHECK عليه" in detail.message
    assert summary.unverified_failures == 1


def test_composite_primary_and_unique_errors_match_full_ordered_column_sets():
    ddl = [
        '''CREATE TABLE "memberships" (
            "tenant" TEXT NOT NULL,
            "member_id" INTEGER NOT NULL,
            "note" TEXT NOT NULL,
            PRIMARY KEY ("tenant", "member_id"),
            UNIQUE ("tenant", "note")
        )'''
    ]
    table = TableSchema(
        name="memberships",
        columns=[
            ColumnDef(name="tenant", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False,
                      is_primary_key=True),
            ColumnDef(name="member_id", sql_type="INTEGER", kind=ColumnKind.INTEGER,
                      nullable=False, is_primary_key=True),
            ColumnDef(name="note", sql_type="TEXT", kind=ColumnKind.TEXT, nullable=False),
        ],
        primary_key=PrimaryKey(columns=["tenant", "member_id"]),
        unique_constraints=[UniqueConstraint(columns=["tenant", "note"])],
    )
    result = GenerationResult(
        parsed_schema=DatabaseSchema(tables={"memberships": table}, sqlite_ddl=ddl),
        config=GenerationConfig(records_per_table=1, edge_case_mode=True, seed=1),
        insertion_order=["memberships"],
        valid_records={"memberships": [{"tenant": "T1", "member_id": 1, "note": "same"}]},
        invalid_records={
            "memberships": [
                {"tenant": "T1", "member_id": 1, "note": "other"},
                {"tenant": "T1", "member_id": 2, "note": "same"},
            ]
        },
        edge_case_metadata=[
            EdgeCaseRecord(
                table="memberships", column="tenant", category="constraint_violation",
                value=["T1", 1], description="تكرار المفتاح الأساسي المركب",
                expected_validation_outcome="expected_failure", row_index=0,
                intended_constraint="PRIMARY KEY", intended_columns=["tenant", "member_id"],
            ),
            EdgeCaseRecord(
                table="memberships", column="tenant", category="constraint_violation",
                value=["T1", "same"], description="تكرار القيد الفريد المركب",
                expected_validation_outcome="expected_failure", row_index=1,
                intended_constraint="UNIQUE", intended_columns=["tenant", "note"],
            ),
        ],
    )

    summary = DataValidator().validate(result)

    invalid_details = [item for item in summary.details if item.record_type == "invalid_test"]
    assert [item.status for item in invalid_details] == ["EXPECTED_FAILURE", "EXPECTED_FAILURE"]
    assert summary.expected_failures == 2
    assert summary.unexpected_failures == 0
    assert summary.unverified_failures == 0
    assert summary.status == "SUCCESS"
