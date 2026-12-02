from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from ai.analysis_models import SystemAnalysis


def valid_analysis_payload() -> dict:
    return {
        "system_name": "متجر إلكتروني",
        "summary_ar": "نظام لإدارة العملاء والطلبات.",
        "clarification_required": False,
        "clarifying_questions": [],
        "assumptions": [],
        "tables": [
            {
                "name": "customers",
                "display_name_ar": "العملاء",
                "purpose_ar": "تخزين العملاء.",
                "is_join_table": False,
                "source": "explicit",
                "columns": [
                    {
                        "name": "customer_id",
                        "display_name_ar": "معرف العميل",
                        "sql_type": "INTEGER",
                        "nullable": False,
                        "primary_key": True,
                        "unique": False,
                        "foreign_key_table": "",
                        "foreign_key_column": "",
                        "description_ar": "المعرف الأساسي للعميل.",
                        "source": "inferred",
                    }
                ],
            },
            {
                "name": "orders",
                "display_name_ar": "الطلبات",
                "purpose_ar": "تخزين الطلبات.",
                "is_join_table": False,
                "source": "explicit",
                "columns": [
                    {
                        "name": "order_id",
                        "display_name_ar": "معرف الطلب",
                        "sql_type": "INTEGER",
                        "nullable": False,
                        "primary_key": True,
                        "unique": False,
                        "foreign_key_table": "",
                        "foreign_key_column": "",
                        "description_ar": "المعرف الأساسي للطلب.",
                        "source": "inferred",
                    },
                    {
                        "name": "customer_id",
                        "display_name_ar": "معرف العميل",
                        "sql_type": "INTEGER",
                        "nullable": False,
                        "primary_key": False,
                        "unique": False,
                        "foreign_key_table": "customers",
                        "foreign_key_column": "customer_id",
                        "description_ar": "العميل صاحب الطلب.",
                        "source": "explicit",
                    },
                ],
            },
        ],
        "relationships": [
            {
                "source_table": "orders",
                "source_column": "customer_id",
                "target_table": "customers",
                "target_column": "customer_id",
                "cardinality": "many_to_one",
                "description_ar": "كل طلب يتبع عميلاً واحداً.",
                "source": "explicit",
            }
        ],
        "business_rules": [],
        "edge_cases": [],
    }


def test_valid_analysis_contract_is_accepted():
    result = SystemAnalysis.model_validate(valid_analysis_payload())
    assert result.tables[1].name == "orders"
    assert result.relationships[0].cardinality == "many_to_one"


def test_extra_fields_are_rejected():
    payload = valid_analysis_payload()
    payload["unexpected"] = "not allowed"
    with pytest.raises(ValidationError):
        SystemAnalysis.model_validate(payload)


def test_unsafe_sql_identifier_is_rejected():
    payload = valid_analysis_payload()
    payload["tables"][0]["name"] = "customers; DROP TABLE users"
    with pytest.raises(ValidationError):
        SystemAnalysis.model_validate(payload)


def test_unknown_foreign_key_target_is_rejected():
    payload = valid_analysis_payload()
    payload["tables"][1]["columns"][1]["foreign_key_table"] = "missing_table"
    payload["relationships"][0]["target_table"] = "missing_table"
    with pytest.raises(ValidationError):
        SystemAnalysis.model_validate(payload)


def test_foreign_key_must_match_relationship_list():
    payload = valid_analysis_payload()
    payload["relationships"] = []
    with pytest.raises(ValidationError):
        SystemAnalysis.model_validate(payload)


def test_duplicate_table_names_are_rejected():
    payload = valid_analysis_payload()
    payload["tables"].append(payload["tables"][0].copy())
    with pytest.raises(ValidationError):
        SystemAnalysis.model_validate(payload)


def test_clarification_requires_a_non_empty_question():
    payload = valid_analysis_payload()
    payload["clarification_required"] = True
    payload["clarifying_questions"] = ["   "]
    with pytest.raises(ValidationError, match="سؤال"):
        SystemAnalysis.model_validate(payload)


def test_incomplete_analysis_can_ask_questions_without_claiming_tables():
    payload = valid_analysis_payload()
    payload["clarification_required"] = True
    payload["clarifying_questions"] = ["ما الحقول الأساسية التي يحتوي عليها الطلب؟"]
    payload["tables"] = []
    payload["relationships"] = []
    result = SystemAnalysis.model_validate(payload)
    assert result.clarification_required is True
    assert result.tables == []


def test_duplicate_relationships_are_rejected():
    payload = valid_analysis_payload()
    payload["relationships"].append(dict(payload["relationships"][0]))
    with pytest.raises(ValidationError, match="تكرار العلاقة"):
        SystemAnalysis.model_validate(payload)


def test_many_to_one_rejects_unique_source_foreign_key():
    payload = valid_analysis_payload()
    payload["tables"][1]["columns"][1]["unique"] = True
    with pytest.raises(ValidationError, match="many_to_one"):
        SystemAnalysis.model_validate(payload)


def test_unique_source_foreign_key_can_be_one_to_one():
    payload = valid_analysis_payload()
    payload["tables"][1]["columns"][1]["unique"] = True
    payload["relationships"][0]["cardinality"] = "one_to_one"
    result = SystemAnalysis.model_validate(payload)
    assert result.relationships[0].cardinality == "one_to_one"


def test_self_referencing_rule_column_must_exist():
    payload = valid_analysis_payload()
    payload["business_rules"] = [{
        "rule_type": "date_after", "table": "orders", "column": "order_id",
        "related_table": "", "related_column": "missing_date", "via_fk": "",
        "expression": "", "description_ar": "ترتيب تاريخي", "source": "explicit",
    }]
    with pytest.raises(ValidationError, match="عمود مرتبط غير موجود"):
        SystemAnalysis.model_validate(payload)


def test_other_rule_requires_explanation():
    payload = valid_analysis_payload()
    payload["business_rules"] = [{
        "rule_type": "other", "table": "orders", "column": "", "related_table": "",
        "related_column": "", "via_fk": "", "expression": "", "description_ar": "قاعدة خاصة",
        "source": "explicit",
    }]
    with pytest.raises(ValidationError, match="شرح تفصيلي"):
        SystemAnalysis.model_validate(payload)

@pytest.mark.parametrize("name", ["customer__id", "customer_id_", "CustomerId", "order-id", "معرف_العميل"])
def test_column_identifiers_must_be_lowercase_snake_case(name):
    payload = valid_analysis_payload()
    payload["tables"][0]["columns"][0]["name"] = name
    with pytest.raises(ValidationError):
        SystemAnalysis.model_validate(payload)


@pytest.mark.parametrize("name", ["customer__data", "customer_data_", "CustomerData", "customer-data"])
def test_table_identifiers_must_be_lowercase_snake_case(name):
    payload = valid_analysis_payload()
    payload["tables"][0]["name"] = name
    with pytest.raises(ValidationError):
        SystemAnalysis.model_validate(payload)


def test_column_description_must_be_non_empty_arabic_text():
    payload = valid_analysis_payload()
    payload["tables"][0]["columns"][0]["description_ar"] = "   "
    with pytest.raises(ValidationError):
        SystemAnalysis.model_validate(payload)


def test_column_display_name_must_contain_arabic_text():
    payload = valid_analysis_payload()
    payload["tables"][0]["columns"][0]["display_name_ar"] = "customer identifier"
    with pytest.raises(ValidationError, match="نص عربي"):
        SystemAnalysis.model_validate(payload)


def test_mixed_arabic_and_technical_column_label_is_accepted():
    payload = valid_analysis_payload()
    payload["tables"][0]["columns"][0]["display_name_ar"] = "معرف Customer ID"
    result = SystemAnalysis.model_validate(payload)
    assert result.tables[0].columns[0].display_name_ar == "معرف Customer ID"


def test_table_purpose_must_contain_arabic_text():
    payload = valid_analysis_payload()
    payload["tables"][0]["purpose_ar"] = "Stores customer records"
    with pytest.raises(ValidationError, match="نص عربي"):
        SystemAnalysis.model_validate(payload)


def test_primary_key_must_exist_exactly_once():
    payload = valid_analysis_payload()
    payload["tables"][0]["columns"][0]["primary_key"] = False
    with pytest.raises(ValidationError, match="مفتاح أساسي واحد"):
        SystemAnalysis.model_validate(payload)


def test_composite_primary_key_is_rejected_by_current_ai_contract():
    payload = valid_analysis_payload()
    payload["tables"][0]["columns"].append({
        "name": "external_ref",
        "display_name_ar": "مرجع خارجي",
        "sql_type": "TEXT",
        "nullable": False,
        "primary_key": True,
        "unique": False,
        "foreign_key_table": "",
        "foreign_key_column": "",
        "description_ar": "مرجع إضافي للاختبار",
        "source": "explicit",
    })
    with pytest.raises(ValidationError, match="مفتاح أساسي واحد"):
        SystemAnalysis.model_validate(payload)


def test_nullable_primary_key_is_rejected():
    payload = valid_analysis_payload()
    payload["tables"][0]["columns"][0]["nullable"] = True
    with pytest.raises(ValidationError, match="قابلاً للقيم الفارغة"):
        SystemAnalysis.model_validate(payload)


def test_nullable_unique_non_primary_key_is_allowed():
    payload = valid_analysis_payload()
    payload["tables"][0]["columns"].append({
        "name": "email",
        "display_name_ar": "البريد الإلكتروني",
        "sql_type": "TEXT",
        "nullable": True,
        "primary_key": False,
        "unique": True,
        "foreign_key_table": "",
        "foreign_key_column": "",
        "description_ar": "بريد إلكتروني اختياري وفريد عند إدخاله",
        "source": "explicit",
    })
    result = SystemAnalysis.model_validate(payload)
    email = result.tables[0].columns[-1]
    assert email.nullable is True
    assert email.unique is True


@pytest.mark.parametrize(
    "sql_type",
    ["INTEGER", "REAL", "TEXT", "BOOLEAN", "DATE", "DATETIME", "TIME", "BLOB", "UNKNOWN"],
)
def test_supported_sql_types_are_accepted(sql_type):
    payload = valid_analysis_payload()
    payload["tables"][0]["columns"].append({
        "name": "extra_value",
        "display_name_ar": "قيمة إضافية",
        "sql_type": sql_type,
        "nullable": True,
        "primary_key": False,
        "unique": False,
        "foreign_key_table": "",
        "foreign_key_column": "",
        "description_ar": "قيمة اختبار لتحديد نوع البيانات",
        "source": "explicit",
    })
    result = SystemAnalysis.model_validate(payload)
    assert result.tables[0].columns[-1].sql_type == sql_type


def test_unsupported_sql_type_is_rejected():
    payload = valid_analysis_payload()
    payload["tables"][0]["columns"][0]["sql_type"] = "VARCHAR"
    with pytest.raises(ValidationError):
        SystemAnalysis.model_validate(payload)


def test_arabic_summary_is_required_even_when_system_name_is_english():
    payload = valid_analysis_payload()
    payload["system_name"] = "RelationalForge Demo"
    payload["summary_ar"] = "An ecommerce database"
    with pytest.raises(ValidationError, match="نص عربي"):
        SystemAnalysis.model_validate(payload)


def test_identifier_length_limit_is_63_characters():
    payload = valid_analysis_payload()
    payload["tables"][0]["columns"].append({
        "name": "a" + "b" * 62,
        "display_name_ar": "معرف طويل",
        "sql_type": "TEXT",
        "nullable": True,
        "primary_key": False,
        "unique": False,
        "foreign_key_table": "",
        "foreign_key_column": "",
        "description_ar": "معرف لا يتجاوز الحد المسموح للطول",
        "source": "explicit",
    })
    SystemAnalysis.model_validate(payload)

    payload["tables"][0]["columns"][-1]["name"] += "b"
    with pytest.raises(ValidationError):
        SystemAnalysis.model_validate(payload)


def test_duplicate_column_names_are_rejected():
    payload = valid_analysis_payload()
    payload["tables"][1]["columns"].append(dict(payload["tables"][1]["columns"][1]))
    with pytest.raises(ValidationError, match="أعمدة مكررة"):
        SystemAnalysis.model_validate(payload)


def test_foreign_key_identifiers_must_follow_sql_safe_snake_case():
    payload = valid_analysis_payload()
    payload["tables"][1]["columns"][1]["foreign_key_table"] = "Customer__Table"
    with pytest.raises(ValidationError):
        SystemAnalysis.model_validate(payload)


def _mock_payload_for_benchmark_case(case: dict) -> dict:
    """Build a deterministic contract fixture; this is not an LLM response."""
    expected = case["expected"]
    columns_by_table: dict[str, set[str]] = {
        table_name: {"id"} for table_name in expected["must_have_tables"]
    }

    for source_table, source_column, target_table, target_column in expected.get("must_have_relationships", []):
        columns_by_table[source_table].add(source_column)
        columns_by_table[target_table].add(target_column)

    for rule in expected.get("must_have_rules", []):
        table_name = rule.get("table")
        column_name = rule.get("column")
        if table_name in columns_by_table and column_name:
            columns_by_table[table_name].add(column_name)
        related_table = rule.get("related_table")
        related_column = rule.get("related_column")
        if related_table in columns_by_table and related_column:
            columns_by_table[related_table].add(related_column)

    tables = []
    for table_name, column_names in columns_by_table.items():
        columns = []
        for column_name in sorted(column_names):
            if column_name == "id" or column_name.endswith("_id"):
                sql_type = "INTEGER"
            elif "date" in column_name:
                sql_type = "DATE"
            elif column_name in {"price", "total", "amount"}:
                sql_type = "REAL"
            elif column_name in {"quantity", "capacity", "limit"}:
                sql_type = "INTEGER"
            else:
                sql_type = "UNKNOWN"
            columns.append({
                "name": column_name,
                "display_name_ar": "المعرف" if column_name == "id" else f"حقل {column_name}",
                "sql_type": sql_type,
                "nullable": column_name != "id",
                "primary_key": column_name == "id",
                "unique": False,
                "foreign_key_table": "",
                "foreign_key_column": "",
                "description_ar": "المعرف الأساسي" if column_name == "id" else f"حقل مستخرج للاختبار: {column_name}",
                "source": "explicit",
            })
        tables.append({
            "name": table_name,
            "display_name_ar": f"جدول {table_name}",
            "purpose_ar": f"تخزين بيانات {table_name}",
            "is_join_table": False,
            "source": "explicit",
            "columns": columns,
        })

    payload = valid_analysis_payload()
    payload.update({
        "system_name": case["category"],
        "summary_ar": case["description"],
        "tables": tables,
        # Phase 2-A fixture: relationship semantics are intentionally tested elsewhere.
        "relationships": [],
        "business_rules": [],
        "edge_cases": [],
    })
    return payload


@pytest.mark.parametrize(
    "case_id",
    ["ecommerce_core", "clinic_temporal", "training_many_to_many", "library_active_loan"],
)
def test_standard_arabic_benchmark_table_and_column_fixtures_match_contract(case_id):
    benchmark_path = Path(__file__).resolve().parents[1] / "benchmarks" / "arabic_cases.json"
    benchmark = json.loads(benchmark_path.read_text(encoding="utf-8"))
    case = next(item for item in benchmark["cases"] if item["id"] == case_id)

    result = SystemAnalysis.model_validate(_mock_payload_for_benchmark_case(case))

    assert [table.name for table in result.tables] == case["expected"]["must_have_tables"]
    assert all(sum(column.primary_key for column in table.columns) == 1 for table in result.tables)


def _business_rule_payload(rule_type, limit):
    payload = valid_analysis_payload()
    payload["business_rules"] = [
        {
            "rule_type": rule_type,
            "table": "customers" if rule_type not in {"minimum_related_records", "maximum_related_records"} else "customers",
            "column": "customer_id" if rule_type not in {"minimum_related_records", "maximum_related_records"} else "",
            "related_table": "orders" if rule_type in {"minimum_related_records", "maximum_related_records"} else "",
            "related_column": "customer_id" if rule_type in {"minimum_related_records", "maximum_related_records", "unique_combination"} else "",
            "via_fk": "customer_id" if rule_type in {"minimum_related_records", "maximum_related_records"} else "",
            "limit": limit,
            "expression": "",
            "description_ar": "قاعدة عمل",
            "source": "explicit",
        }
    ]
    return payload


def test_count_rules_accept_valid_limit():
    for rule_type in ("minimum_related_records", "maximum_related_records"):
        result = SystemAnalysis.model_validate(_business_rule_payload(rule_type, 2))
        assert result.business_rules[0].limit == 2


def test_non_count_rules_accept_null_limit():
    for rule_type in ("not_negative", "positive", "unique_combination"):
        result = SystemAnalysis.model_validate(_business_rule_payload(rule_type, None))
        assert result.business_rules[0].limit is None


def test_non_count_rules_reject_non_null_limit():
    for rule_type in ("not_negative", "positive", "unique_combination"):
        with pytest.raises(ValidationError, match="limit"):
            SystemAnalysis.model_validate(_business_rule_payload(rule_type, 3))


def test_system_prompt_documents_limit_restriction():
    prompt = Path("ai/system_prompt_ar.txt").read_text(encoding="utf-8")
    assert "limit مسموح فقط" in prompt
    assert "minimum_related_records" in prompt
    assert "maximum_related_records" in prompt
