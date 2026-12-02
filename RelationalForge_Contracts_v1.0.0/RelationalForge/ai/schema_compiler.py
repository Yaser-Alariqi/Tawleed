"""Compile reviewed AI analysis into the existing SQL parser and rule format."""

from __future__ import annotations

from dataclasses import dataclass, field

from .analysis_models import SystemAnalysis


@dataclass
class CompilationResult:
    sql: str
    generation_rules: dict
    applied_rules: list[str] = field(default_factory=list)
    unsupported_rules: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _quote(identifier: str) -> str:
    # Identifiers are already validated by SystemAnalysis, still quote them in SQL.
    return '"' + identifier.replace('"', '""') + '"'


def _find_parent_fk(analysis: SystemAnalysis, table_name: str, parent_table: str) -> str | None:
    """Return the only FK to a parent table, or None when the path is ambiguous.

    The parent's comparison column (for example created_at) is not necessarily
    the referenced key column (for example customer_id); the FK locates the
    parent row, then parent_column is read from that row.
    """
    table = next((item for item in analysis.tables if item.name == table_name), None)
    if table is None:
        return None
    matching_foreign_keys = [column for column in table.columns if column.foreign_key_table == parent_table]
    return matching_foreign_keys[0].name if len(matching_foreign_keys) == 1 else None


def compile_analysis(analysis: SystemAnalysis) -> CompilationResult:
    """Turn approved analysis into safe DDL and supported generator rules.

    Unsupported semantic rules are reported, never silently represented as enforced.
    """
    if analysis.clarification_required:
        raise ValueError("لا يمكن اعتماد التحليل قبل الإجابة عن أسئلة التوضيح.")
    if not analysis.tables:
        raise ValueError("لم يستخرج التحليل أي جداول.")

    statements: list[str] = []
    generation_rules: dict = {
        "date_follows_parent": [],
        "date_before_parent": [],
        "copy_from_parent": [],
        "relationship_counts": [],
    }
    applied: list[str] = []
    unsupported: list[str] = []
    warnings: list[str] = []
    unique_constraints: dict[str, list[tuple[str, str]]] = {}
    table_map = {table.name: table for table in analysis.tables}

    for rule in analysis.business_rules:
        if rule.table:
            target_table = table_map.get(rule.table)
            if target_table is None:
                raise ValueError(f"قاعدة العمل تشير إلى جدول غير موجود: {rule.table}")
            target_columns = {column.name for column in target_table.columns}
            if rule.column and rule.column not in target_columns:
                raise ValueError(f"قاعدة العمل تشير إلى عمود غير موجود: {rule.table}.{rule.column}")
            related_table_name = rule.related_table or rule.table
            if rule.related_column and related_table_name in table_map:
                related_columns = {column.name for column in table_map[related_table_name].columns}
                if rule.related_column not in related_columns:
                    raise ValueError(f"قاعدة العمل تشير إلى عمود مرتبط غير موجود: {related_table_name}.{rule.related_column}")
        label = rule.description_ar or f"{rule.rule_type}: {rule.table}.{rule.column}"
        if rule.rule_type in {"minimum_related_records", "maximum_related_records"}:
            if not rule.table or not rule.related_table or rule.limit is None or rule.limit < 1:
                unsupported.append(label + " (حد العدد أو الجدول المرتبط غير مكتمل)")
                continue
            child_table = table_map[rule.related_table]
            candidates = [column for column in child_table.columns if column.foreign_key_table == rule.table]
            selected_fk = rule.via_fk or (candidates[0].name if len(candidates) == 1 else "")
            fk_definition = next((column for column in child_table.columns if column.name == selected_fk), None)
            if fk_definition is None or fk_definition.foreign_key_table != rule.table:
                unsupported.append(label + " (تعذر تحديد المفتاح الخارجي الذي يربط الجدول التابع بالأب)")
                continue
            relationship_rule = {
                "parent_table": rule.table,
                "child_table": rule.related_table,
                "via_fk": selected_fk,
                "minimum": rule.limit if rule.rule_type == "minimum_related_records" else None,
                "maximum": rule.limit if rule.rule_type == "maximum_related_records" else None,
                "description_ar": label,
            }
            generation_rules["relationship_counts"].append(relationship_rule)
            applied.append(label)
        elif rule.rule_type in {"not_negative", "positive"}:
            if not rule.table or not rule.column:
                unsupported.append(label + " (لم يحدد الجدول والعمود)")
                continue
            target_column = next(column for column in table_map[rule.table].columns if column.name == rule.column)
            if target_column.sql_type not in {"INTEGER", "REAL"}:
                unsupported.append(label + " (لا يمكن تطبيق قيد عددي على عمود غير رقمي)")
                continue
            operator = ">= 0" if rule.rule_type == "not_negative" else "> 0"
            unique_constraints.setdefault(rule.table, [])
            unique_constraints[rule.table].append(("CHECK", f'{_quote(rule.column)} {operator}'))
            applied.append(label)
        elif rule.rule_type == "unique_combination":
            if not rule.table or not rule.column or not rule.related_column:
                unsupported.append(label + " (بيانات القيد المركب غير مكتملة)")
                continue
            if rule.column == rule.related_column:
                unsupported.append(label + " (يجب أن يكون العمودان مختلفين)")
                continue
            if rule.related_table and rule.related_table != rule.table:
                unsupported.append(label + " (يجب أن يكون العمودان ضمن الجدول نفسه)")
                continue
            unique_constraints.setdefault(rule.table, []).append(("UNIQUE", f'{_quote(rule.column)}, {_quote(rule.related_column)}'))
            applied.append(label)
        elif rule.rule_type in {"date_after", "date_before_or_equal", "copy_from_parent"}:
            if not rule.table or not rule.column or not rule.related_column:
                unsupported.append(label + " (طرفا القاعدة غير مكتملين)")
                continue
            if rule.related_table and rule.related_table != rule.table:
                fk_column = rule.via_fk or _find_parent_fk(analysis, rule.table, rule.related_table)
                if not fk_column:
                    unsupported.append(label + " (توجد عدة مفاتيح خارجية للجدول المرجعي أو لا يوجد مفتاح واضح؛ حدد via_fk)")
                    continue
                source_table = table_map[rule.table]
                fk_definition = next((column for column in source_table.columns if column.name == fk_column), None)
                if fk_definition is None or fk_definition.foreign_key_table != rule.related_table:
                    unsupported.append(label + " (المفتاح الخارجي المحدد لا يشير إلى الجدول المرجعي المطلوب)")
                    continue
                base_rule = {
                    "table": rule.table,
                    "column": rule.column,
                    "via_fk": fk_column,
                    "parent_table": rule.related_table,
                    "parent_column": rule.related_column,
                    "offset_days": [0, 30],
                }
            else:
                base_rule = {"table": rule.table, "column": rule.column, "self_column": rule.related_column, "offset_days": [0, 30]}

            if rule.rule_type in {"date_after", "date_before_or_equal"}:
                date_column = next(column for column in table_map[rule.table].columns if column.name == rule.column)
                reference_table_name = rule.related_table or rule.table
                reference_column = next(column for column in table_map[reference_table_name].columns if column.name == rule.related_column)
                allowed_date_types = {"DATE", "DATETIME", "TEXT"}
                if date_column.sql_type not in allowed_date_types or reference_column.sql_type not in allowed_date_types:
                    unsupported.append(label + " (تتطلب القاعدة أعمدة DATE أو DATETIME أو TEXT بصيغة تاريخ قابلة للقراءة)")
                    continue
            elif rule.rule_type == "copy_from_parent":
                target_column = next(column for column in table_map[rule.table].columns if column.name == rule.column)
                reference_table_name = rule.related_table or rule.table
                reference_column = next(column for column in table_map[reference_table_name].columns if column.name == rule.related_column)
                target_type = "TEXT" if target_column.sql_type == "UNKNOWN" else target_column.sql_type
                reference_type = "TEXT" if reference_column.sql_type == "UNKNOWN" else reference_column.sql_type
                if target_type != reference_type:
                    unsupported.append(label + " (نوع العمود المراد نسخه لا يطابق نوع العمود المرجعي)")
                    continue

            if rule.rule_type == "date_after":
                generation_rules["date_follows_parent"].append(base_rule)
            elif rule.rule_type == "date_before_or_equal":
                generation_rules["date_before_parent"].append(base_rule)
            else:
                generation_rules["copy_from_parent"].append(base_rule)
            applied.append(label)
        else:
            unsupported.append(label + f" (نوع القاعدة {rule.rule_type} غير مفروض آليًا في الإصدار الحالي)")

    for table in analysis.tables:
        primary_keys = [column for column in table.columns if column.primary_key]
        if len(primary_keys) != 1:
            raise ValueError(f"يجب أن يحتوي الجدول {table.display_name_ar} على مفتاح أساسي واحد فقط في هذا الإصدار.")
        definitions: list[str] = []
        for column in table.columns:
            sql_type = column.sql_type
            if sql_type == "UNKNOWN":
                sql_type = "TEXT"
                warnings.append(f"تم تحويل نوع العمود {table.name}.{column.name} من UNKNOWN إلى TEXT مؤقتًا.")
            parts = [_quote(column.name), sql_type]
            if column.primary_key:
                # SQLite historically permits NULL in some non-INTEGER PRIMARY KEY
                # declarations unless NOT NULL is explicit. Keep the contract exact.
                parts.extend(["PRIMARY KEY", "NOT NULL"])
            elif not column.nullable:
                parts.append("NOT NULL")
            if column.unique and not column.primary_key:
                parts.append("UNIQUE")
            if column.foreign_key_table:
                parts.append(
                    f"REFERENCES {_quote(column.foreign_key_table)} ({_quote(column.foreign_key_column)})"
                )
            definitions.append(" ".join(parts))

        for kind, expression in unique_constraints.get(table.name, []):
            definitions.append(f"{kind} ({expression})")
        statements.append(f"CREATE TABLE {_quote(table.name)} (\n    " + ",\n    ".join(definitions) + "\n);")

    sql = "\n\n".join(statements) + "\n"
    if generation_rules["date_follows_parent"] or generation_rules["date_before_parent"]:
        warnings.append("عند توليد البيانات الزمنية يستخدم المحرك فرقًا اصطناعيًا بين 0 و30 يومًا للحفاظ على اتجاه القاعدة؛ هذا نطاق توليد تجريبي وليس قيدًا إضافيًا مستنتجًا من وصف المستخدم.")
    if unsupported:
        warnings.append("بعض قواعد العمل مستخرجة لكنها غير مطبقة آليًا؛ راجع قائمة القواعد غير المدعومة قبل الاعتماد على النتائج.")
    return CompilationResult(
        sql=sql,
        generation_rules={key: value for key, value in generation_rules.items() if value},
        applied_rules=applied,
        unsupported_rules=unsupported,
        warnings=warnings,
    )


def validate_generation_rules_compatible(schema, generation_rules: dict) -> list[str]:
    """Check that AI-derived rules still point to columns after a user edits generated SQL."""
    errors: list[str] = []
    for group in ("date_follows_parent", "date_before_parent", "copy_from_parent"):
        for rule in generation_rules.get(group, []):
            table_name = rule.get("table", "")
            column_name = rule.get("column", "")
            table = schema.tables.get(table_name)
            if table is None:
                errors.append(f"القاعدة تشير إلى جدول غير موجود بعد تعديل SQL: {table_name}")
                continue
            if table.column(column_name) is None:
                errors.append(f"القاعدة تشير إلى عمود غير موجود بعد تعديل SQL: {table_name}.{column_name}")
            if rule.get("self_column") and table.column(rule["self_column"]) is None:
                errors.append(f"العمود المرجعي غير موجود بعد تعديل SQL: {table_name}.{rule['self_column']}")
            if rule.get("via_fk"):
                fk_column = table.column(rule["via_fk"])
                if fk_column is None or fk_column.foreign_key is None:
                    errors.append(f"المفتاح الخارجي المطلوب للقاعدة غير موجود: {table_name}.{rule['via_fk']}")
                    continue
                expected_parent = rule.get("parent_table")
                if expected_parent and fk_column.foreign_key.referenced_table != expected_parent:
                    errors.append(
                        f"المفتاح الخارجي {table_name}.{rule['via_fk']} لم يعد يشير إلى الجدول المرجعي المتوقع {expected_parent}"
                    )
                    continue
                parent_table = schema.tables.get(fk_column.foreign_key.referenced_table)
                parent_column = rule.get("parent_column", "")
                if parent_table is None or parent_table.column(parent_column) is None:
                    errors.append(f"العمود المرجعي للقاعدة غير موجود: {fk_column.foreign_key.referenced_table}.{parent_column}")
    for rule in generation_rules.get("relationship_counts", []):
        child_name = rule.get("child_table", "")
        parent_name = rule.get("parent_table", "")
        child = schema.tables.get(child_name)
        parent = schema.tables.get(parent_name)
        fk_name = rule.get("via_fk", "")
        fk_column = child.column(fk_name) if child else None
        if child is None or parent is None or fk_column is None or fk_column.foreign_key is None:
            errors.append(f"مسار علاقة عدد السجلات لم يعد موجودًا: {child_name}.{fk_name} → {parent_name}")
        elif fk_column.foreign_key.referenced_table != parent_name:
            errors.append(f"المفتاح {child_name}.{fk_name} لم يعد يشير إلى {parent_name}")
        elif parent.column(fk_column.foreign_key.referenced_column) is None:
            errors.append(f"العمود المرجعي لمفتاح {child_name}.{fk_name} لم يعد موجودًا")
    return errors
