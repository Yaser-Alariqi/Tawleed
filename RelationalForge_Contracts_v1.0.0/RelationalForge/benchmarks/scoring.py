"""Deterministic, explainable scoring for the Arabic schema-analysis benchmark."""

from __future__ import annotations

import re
from typing import Any


def _norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().casefold())


def _items(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _join_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(str(item) for item in value)
    return str(value or "")


def _table_names(analysis: dict[str, Any]) -> set[str]:
    return {_norm(item.get("name")) for item in _items(analysis.get("tables")) if isinstance(item, dict)}


def _relationship_list(analysis: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    result = []
    for item in _items(analysis.get("relationships")):
        if isinstance(item, dict):
            result.append((
                _norm(item.get("source_table")),
                _norm(item.get("source_column")),
                _norm(item.get("target_table")),
                _norm(item.get("target_column")),
            ))
    return result


def _precision_recall_f1(matched: int, expected_count: int, actual_count: int) -> tuple[float, float, float]:
    """Return precision, recall and F1, treating two empty sets as a perfect match."""
    if expected_count == 0 and actual_count == 0:
        return 1.0, 1.0, 1.0
    precision = matched / actual_count if actual_count else 0.0
    recall = matched / expected_count if expected_count else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if precision + recall else 0.0
    return precision, recall, f1


def _rule_matches(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    for key, expected_value in expected.items():
        if key == "rule_type":
            if _norm(actual.get(key)) != _norm(expected_value):
                return False
        elif _norm(actual.get(key)) != _norm(expected_value):
            return False
    return True


def score_case(analysis: dict[str, Any], expected: dict[str, Any], schema_valid: bool = True) -> dict[str, Any]:
    """Score required coverage and precision, penalizing unsupported inventions.

    Weights: tables 35, relationship F1 25, rule F1 20, edge categories 10,
    clarification behavior 10. This remains a benchmark aid, not a substitute
    for human review.
    """
    actual_tables = _table_names(analysis)
    required_tables = {_norm(item) for item in expected.get("must_have_tables", [])}
    forbidden_tables = {_norm(item) for item in expected.get("must_not_have_tables", [])}
    matched_tables = required_tables & actual_tables
    table_precision, table_recall, table_f1 = _precision_recall_f1(
        len(matched_tables), len(required_tables), len(actual_tables)
    )
    forbidden_found = forbidden_tables & actual_tables
    unexpected_tables = actual_tables - required_tables - forbidden_tables

    actual_relationship_list = _relationship_list(analysis)
    actual_relationships = set(actual_relationship_list)
    required_relationships = {
        tuple(_norm(part) for part in item)
        for item in expected.get("must_have_relationships", [])
    }
    matched_relationships = required_relationships & actual_relationships
    relationship_precision, relationship_recall, relationship_f1 = _precision_recall_f1(
        len(matched_relationships), len(required_relationships), len(actual_relationship_list)
    )
    unexpected_relationships = sorted(actual_relationships - required_relationships)
    duplicate_relationship_count = max(0, len(actual_relationship_list) - len(actual_relationships))

    actual_rules = [item for item in _items(analysis.get("business_rules")) if isinstance(item, dict)]
    required_rules = expected.get("must_have_rules", [])
    matched_rule_indices: set[int] = set()
    for wanted in required_rules:
        for index, actual in enumerate(actual_rules):
            if index not in matched_rule_indices and _rule_matches(actual, wanted):
                matched_rule_indices.add(index)
                break
    rule_precision, rule_recall, rule_f1 = _precision_recall_f1(
        len(matched_rule_indices), len(required_rules), len(actual_rules)
    )
    unexpected_rule_indices = [index for index in range(len(actual_rules)) if index not in matched_rule_indices]

    expected_clarification = expected.get("clarification_required")
    actual_clarification = analysis.get("clarification_required")
    clarification_match = 1.0 if actual_clarification is expected_clarification else 0.0

    clarification_text = _join_text(analysis.get("clarifying_questions"))
    question_keywords = expected.get("must_ask_about", [])
    asked_keywords = [word for word in question_keywords if _norm(word) in _norm(clarification_text)]
    question_coverage = len(asked_keywords) / len(question_keywords) if question_keywords else 1.0

    forbidden_keywords = expected.get("must_not_mention_keywords", [])
    combined_text = " ".join([
        _join_text(analysis.get("summary_ar")),
        _join_text(analysis.get("assumptions")),
        _join_text(analysis.get("business_rules")),
        _join_text(analysis.get("edge_cases")),
    ])
    forbidden_keywords_found = [word for word in forbidden_keywords if _norm(word) in _norm(combined_text)]

    expected_edge_categories = {_norm(item) for item in expected.get("must_have_edge_categories", [])}
    actual_edge_categories = {
        _norm(item.get("category"))
        for item in _items(analysis.get("edge_cases"))
        if isinstance(item, dict)
    }
    matched_edge_categories = expected_edge_categories & actual_edge_categories
    edge_case_recall = (
        len(matched_edge_categories) / len(expected_edge_categories) if expected_edge_categories else 1.0
    )

    clarification_component = clarification_match
    if question_keywords:
        clarification_component = clarification_match * question_coverage

    raw_score = (
        35.0 * table_f1
        + 25.0 * relationship_f1
        + 20.0 * rule_f1
        + 10.0 * edge_case_recall
        + 10.0 * clarification_component
    )
    penalty = min(20.0, 5.0 * len(forbidden_found))
    if forbidden_keywords_found:
        penalty = min(20.0, penalty + 3.0 * len(forbidden_keywords_found))
    # An analysis that fails the contract cannot safely enter the generation
    # engine. Keep the diagnostic raw score, but give unusable output no final
    # benchmark credit.
    final_score = max(0.0, round(raw_score - penalty, 2)) if schema_valid else 0.0

    return {
        "score": final_score,
        "raw_score_before_schema_gate": round(raw_score - penalty, 2),
        "schema_valid": schema_valid,
        "table_precision": round(table_precision, 3),
        "table_recall": round(table_recall, 3),
        "table_f1": round(table_f1, 3),
        "matched_tables": sorted(matched_tables),
        "missing_tables": sorted(required_tables - actual_tables),
        "unexpected_tables": sorted(unexpected_tables),
        "forbidden_tables_found": sorted(forbidden_found),
        "relationship_precision": round(relationship_precision, 3),
        "relationship_recall": round(relationship_recall, 3),
        "relationship_f1": round(relationship_f1, 3),
        "matched_relationships": [list(item) for item in sorted(matched_relationships)],
        "missing_relationships": [list(item) for item in sorted(required_relationships - actual_relationships)],
        "unexpected_relationships": [list(item) for item in unexpected_relationships],
        "duplicate_relationship_count": duplicate_relationship_count,
        "rule_precision": round(rule_precision, 3),
        "rule_recall": round(rule_recall, 3),
        "rule_f1": round(rule_f1, 3),
        "matched_rule_count": len(matched_rule_indices),
        "required_rule_count": len(required_rules),
        "actual_rule_count": len(actual_rules),
        "unexpected_rule_indices": unexpected_rule_indices,
        "edge_case_recall": round(edge_case_recall, 3),
        "matched_edge_categories": sorted(matched_edge_categories),
        "missing_edge_categories": sorted(expected_edge_categories - actual_edge_categories),
        "clarification_match": bool(clarification_match),
        "clarification_question_coverage": round(question_coverage, 3),
        "forbidden_keywords_found": forbidden_keywords_found,
        "penalty": penalty,
    }
