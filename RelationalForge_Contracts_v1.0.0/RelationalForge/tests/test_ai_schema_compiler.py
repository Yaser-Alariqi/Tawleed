from __future__ import annotations

import pytest

from ai.analysis_models import ColumnAnalysis, SystemAnalysis
from ai.schema_compiler import compile_analysis


def sample_analysis() -> SystemAnalysis:
    return SystemAnalysis.model_validate(
        {
            "system_name": "متجر",
            "summary_ar": "متجر إلكتروني تجريبي.",
            "clarification_required": False,
            "clarifying_questions": [],
            "assumptions": [],
            "tables": [
                {
                    "name": "customers",
                    "display_name_ar": "العملاء",
                    "purpose_ar": "بيانات العملاء",
                    "is_join_table": False,
                    "source": "explicit",
                    "columns": [
                        {
                            "name": "customer_id", "display_name_ar": "معرف العميل", "sql_type": "INTEGER",
                            "nullable": False, "primary_key": True, "unique": False,
                            "foreign_key_table": "", "foreign_key_column": "", "description_ar": "المعرف",
                            "source": "inferred",
                        },
                        {
                            "name": "created_at", "display_name_ar": "تاريخ التسجيل", "sql_type": "DATETIME",
                            "nullable": False, "primary_key": False, "unique": False,
                            "foreign_key_table": "", "foreign_key_column": "", "description_ar": "تاريخ التسجيل",
                            "source": "explicit",
                        },
                    ],
                },
                {
                    "name": "orders",
                    "display_name_ar": "الطلبات",
                    "purpose_ar": "طلبات العملاء",
                    "is_join_table": False,
                    "source": "explicit",
                    "columns": [
                        {
                            "name": "order_id", "display_name_ar": "معرف الطلب", "sql_type": "INTEGER",
                            "nullable": False, "primary_key": True, "unique": False,
                            "foreign_key_table": "", "foreign_key_column": "", "description_ar": "المعرف",
                            "source": "inferred",
                        },
                        {
                            "name": "customer_id", "display_name_ar": "معرف العميل", "sql_type": "INTEGER",
                            "nullable": False, "primary_key": False, "unique": False,
                            "foreign_key_table": "customers", "foreign_key_column": "customer_id",
                            "description_ar": "صاحب الطلب", "source": "explicit",
                        },
                        {
                            "name": "order_date", "display_name_ar": "تاريخ الطلب", "sql_type": "DATETIME",
                            "nullable": False, "primary_key": False, "unique": False,
                            "foreign_key_table": "", "foreign_key_column": "", "description_ar": "تاريخ الطلب",
                            "source": "explicit",
                        },
                        {
                            "name": "total", "display_name_ar": "الإجمالي", "sql_type": "REAL",
                            "nullable": False, "primary_key": False, "unique": False,
                            "foreign_key_table": "", "foreign_key_column": "", "description_ar": "إجمالي الطلب",
                            "source": "explicit",
                        },
                    ],
                },
            ],
            "relationships": [
                {
                    "source_table": "orders", "source_column": "customer_id", "target_table": "customers",
                    "target_column": "customer_id", "cardinality": "many_to_one",
                    "description_ar": "كل طلب يتبع عميلاً", "source": "explicit",
                }
            ],
            "business_rules": [
                {
                    "rule_type": "not_negative", "table": "orders", "column": "total", "related_table": "",
                    "related_column": "", "via_fk": "", "expression": "", "description_ar": "الإجمالي غير سالب", "source": "explicit",
                },
                {
                    "rule_type": "date_after", "table": "orders", "column": "order_date", "related_table": "customers",
                    "related_column": "created_at", "via_fk": "customer_id", "expression": "", "description_ar": "تاريخ الطلب بعد التسجيل", "source": "explicit",
                },
                {
                    "rule_type": "maximum_related_records", "table": "customers", "column": "", "related_table": "orders",
                    "related_column": "", "via_fk": "customer_id", "limit": 5, "expression": "الحد الأقصى 5 طلبات لكل عميل", "description_ar": "حد أقصى للطلبات", "source": "explicit",
                },
            ],
            "edge_cases": [],
        }
    )


def test_compiler_builds_safe_ddl_and_fk_rules():
    analysis = sample_analysis()
    compiled = compile_analysis(analysis)
    assert 'CREATE TABLE "customers"' in compiled.sql
    assert 'REFERENCES "customers" ("customer_id")' in compiled.sql
    assert 'CHECK ("total" >= 0)' in compiled.sql
    assert compiled.generation_rules["date_follows_parent"][0]["via_fk"] == "customer_id"
    assert not compiled.unsupported_rules
    assert compiled.generation_rules["relationship_counts"] == [{
        "parent_table": "customers",
        "child_table": "orders",
        "via_fk": "customer_id",
        "minimum": None,
        "maximum": 5,
        "description_ar": "حد أقصى للطلبات",
    }]


def test_compiler_refuses_analysis_needing_clarification():
    analysis = sample_analysis().model_copy(update={"clarification_required": True})
    with pytest.raises(ValueError, match="التوضيح"):
        compile_analysis(analysis)


def test_compiler_rejects_missing_rule_column():
    analysis = sample_analysis()
    bad_rule = analysis.business_rules[0].model_copy(update={"column": "missing_column"})
    analysis = analysis.model_copy(update={"business_rules": [bad_rule, *analysis.business_rules[1:]]})
    with pytest.raises(ValueError, match="عمود غير موجود"):
        compile_analysis(analysis)


def test_compiled_ddl_executes_in_sqlite():
    import sqlite3

    compiled = compile_analysis(sample_analysis())
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(compiled.sql)
        connection.execute("INSERT INTO customers (customer_id, created_at) VALUES (1, '2025-01-01')")
        connection.execute("INSERT INTO orders (order_id, customer_id, order_date, total) VALUES (1, 1, '2025-01-02', 10)")
        try:
            connection.execute("INSERT INTO orders (order_id, customer_id, order_date, total) VALUES (2, 1, '2025-01-02', -1)")
            raise AssertionError("CHECK constraint should reject a negative total")
        except sqlite3.IntegrityError:
            pass
    finally:
        connection.close()


def test_generation_rule_compatibility_detects_removed_ai_column():
    from ai.schema_compiler import validate_generation_rules_compatible
    from core.schema_models import ColumnDef, DatabaseSchema, ForeignKey, TableSchema

    schema = DatabaseSchema(
        tables={
            "customers": TableSchema(
                name="customers",
                columns=[ColumnDef(name="customer_id", sql_type="INTEGER", is_primary_key=True, nullable=False)],
            ),
            "orders": TableSchema(
                name="orders",
                columns=[
                    ColumnDef(name="customer_id", sql_type="INTEGER", nullable=False,
                              foreign_key=ForeignKey(column="customer_id", referenced_table="customers", referenced_column="customer_id")),
                    ColumnDef(name="order_date", sql_type="DATE", kind="date"),
                ],
            ),
        }
    )
    rules = {
        "date_follows_parent": [{
            "table": "orders", "column": "order_date", "via_fk": "customer_id", "parent_column": "created_at",
        }]
    }
    errors = validate_generation_rules_compatible(schema, rules)
    assert any("created_at" in item for item in errors)


def test_primary_key_is_explicitly_not_null_in_compiled_sql():
    compiled = compile_analysis(sample_analysis())
    assert '"customer_id" INTEGER PRIMARY KEY NOT NULL' in compiled.sql


def test_date_rule_uses_selected_fk_to_parent_not_parent_comparison_column():
    analysis = sample_analysis()
    payload = analysis.model_dump()
    customers = payload["tables"][0]
    customers["columns"].append({
        "name": "external_ref", "display_name_ar": "مرجع خارجي", "sql_type": "TEXT",
        "nullable": False, "primary_key": False, "unique": True,
        "foreign_key_table": "", "foreign_key_column": "", "description_ar": "مرجع", "source": "explicit",
    })
    orders = payload["tables"][1]
    orders["columns"].append({
        "name": "billing_customer_ref", "display_name_ar": "مرجع عميل الفوترة", "sql_type": "TEXT",
        "nullable": False, "primary_key": False, "unique": False,
        "foreign_key_table": "customers", "foreign_key_column": "external_ref",
        "description_ar": "عميل الفوترة", "source": "explicit",
    })
    payload["relationships"].append({
        "source_table": "orders", "source_column": "billing_customer_ref", "target_table": "customers",
        "target_column": "external_ref", "cardinality": "many_to_one",
        "description_ar": "مرجع الفوترة", "source": "explicit",
    })
    # The date rule explicitly selects customer_id, while created_at remains
    # the comparison attribute on the referenced customer row.
    payload["business_rules"][1]["via_fk"] = "customer_id"
    result = compile_analysis(SystemAnalysis.model_validate(payload))
    date_rule = result.generation_rules["date_follows_parent"][0]
    assert date_rule["via_fk"] == "customer_id"
    assert date_rule["parent_column"] == "created_at"


def test_ambiguous_parent_fk_is_not_guessed():
    analysis = sample_analysis()
    payload = analysis.model_dump()
    customers = payload["tables"][0]
    customers["columns"].append({
        "name": "external_ref", "display_name_ar": "مرجع خارجي", "sql_type": "TEXT",
        "nullable": False, "primary_key": False, "unique": True,
        "foreign_key_table": "", "foreign_key_column": "", "description_ar": "مرجع", "source": "explicit",
    })
    orders = payload["tables"][1]
    orders["columns"].append({
        "name": "billing_customer_ref", "display_name_ar": "مرجع عميل الفوترة", "sql_type": "TEXT",
        "nullable": False, "primary_key": False, "unique": False,
        "foreign_key_table": "customers", "foreign_key_column": "external_ref",
        "description_ar": "عميل الفوترة", "source": "explicit",
    })
    payload["relationships"].append({
        "source_table": "orders", "source_column": "billing_customer_ref", "target_table": "customers",
        "target_column": "external_ref", "cardinality": "many_to_one",
        "description_ar": "مرجع الفوترة", "source": "explicit",
    })
    payload["business_rules"][1]["via_fk"] = ""
    result = compile_analysis(SystemAnalysis.model_validate(payload))
    assert not result.generation_rules.get("date_follows_parent")
    assert any("via_fk" in message for message in result.unsupported_rules)


def test_invalid_via_fk_is_rejected_by_analysis_contract():
    payload = sample_analysis().model_dump()
    payload["business_rules"][1]["via_fk"] = "order_id"
    with pytest.raises(ValueError, match="via_fk"):
        SystemAnalysis.model_validate(payload)


def test_single_parent_fk_is_resolved_automatically_when_unique():
    analysis = sample_analysis()
    payload = analysis.model_dump()
    payload["business_rules"][1]["via_fk"] = ""
    compiled = compile_analysis(SystemAnalysis.model_validate(payload))
    date_rule = compiled.generation_rules["date_follows_parent"][0]
    assert date_rule["via_fk"] == "customer_id"
    assert date_rule["parent_table"] == "customers"
    assert date_rule["parent_column"] == "created_at"


def test_compiler_does_not_apply_copy_rule_when_column_types_differ():
    payload = sample_analysis().model_dump()
    payload["business_rules"] = [{
        "rule_type": "copy_from_parent",
        "table": "orders",
        "column": "total",
        "related_table": "customers",
        "related_column": "created_at",
        "via_fk": "customer_id",
        "expression": "",
        "description_ar": "نسخ تاريخ التسجيل إلى إجمالي الطلب",
        "source": "explicit",
    }]
    compiled = compile_analysis(SystemAnalysis.model_validate(payload))
    assert not compiled.generation_rules.get("copy_from_parent")
    assert any("نوع العمود" in item for item in compiled.unsupported_rules)


def test_compiler_applies_minimum_related_records_using_child_fk():
    analysis = sample_analysis()
    payload = analysis.model_dump()
    payload["business_rules"] = [{
        "rule_type": "minimum_related_records",
        "table": "customers",
        "column": "",
        "related_table": "orders",
        "related_column": "",
        "via_fk": "customer_id",
        "limit": 2,
        "expression": "",
        "description_ar": "يجب أن يكون لكل عميل طلبان على الأقل",
        "source": "explicit",
    }]
    compiled = compile_analysis(SystemAnalysis.model_validate(payload))
    assert compiled.generation_rules["relationship_counts"] == [{
        "parent_table": "customers", "child_table": "orders", "via_fk": "customer_id",
        "minimum": 2, "maximum": None,
        "description_ar": "يجب أن يكون لكل عميل طلبان على الأقل",
    }]
    assert not compiled.unsupported_rules


def test_count_rule_requires_limit():
    payload = sample_analysis().model_dump()
    payload["business_rules"] = [{
        "rule_type": "minimum_related_records", "table": "customers", "column": "",
        "related_table": "orders", "related_column": "", "via_fk": "customer_id",
        "limit": None, "expression": "", "description_ar": "طلب واحد على الأقل", "source": "explicit",
    }]
    with pytest.raises(ValueError, match="limit"):
        SystemAnalysis.model_validate(payload)


def test_contradictory_minimum_and_maximum_count_rules_are_rejected():
    payload = sample_analysis().model_dump()
    base = {
        "table": "customers", "column": "", "related_table": "orders",
        "related_column": "", "via_fk": "customer_id", "expression": "",
        "description_ar": "حد علاقة الطلبات", "source": "explicit",
    }
    payload["business_rules"] = [
        {**base, "rule_type": "minimum_related_records", "limit": 4},
        {**base, "rule_type": "maximum_related_records", "limit": 2},
    ]
    with pytest.raises(ValueError, match="متعارضة"):
        SystemAnalysis.model_validate(payload)


def test_unknown_sql_type_compiles_to_text_with_explicit_warning():
    analysis = sample_analysis()
    analysis.business_rules = []
    analysis.tables[0].columns.append(
        ColumnAnalysis.model_validate({
            "name": "undetermined_value",
            "display_name_ar": "قيمة غير محددة النوع",
            "sql_type": "UNKNOWN",
            "nullable": True,
            "primary_key": False,
            "unique": False,
            "foreign_key_table": "",
            "foreign_key_column": "",
            "description_ar": "لم يحدد الوصف نوع هذه القيمة بأمان",
            "source": "inferred",
        })
    )

    result = compile_analysis(analysis)

    assert '"undetermined_value" TEXT' in result.sql
    assert any("UNKNOWN" in warning and "undetermined_value" in warning for warning in result.warnings)
