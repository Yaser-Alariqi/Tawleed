from benchmarks.scoring import score_case


def test_perfect_benchmark_case_scores_100():
    expected = {
        "must_have_tables": ["customers", "orders"],
        "must_not_have_tables": ["payments"],
        "must_have_relationships": [["orders", "customer_id", "customers", "customer_id"]],
        "must_have_rules": [{"rule_type": "positive", "table": "orders", "column": "total"}],
        "clarification_required": False,
        "must_have_edge_categories": ["temporal"],
    }
    analysis = {
        "clarification_required": False,
        "tables": [{"name": "customers"}, {"name": "orders"}],
        "relationships": [{
            "source_table": "orders", "source_column": "customer_id",
            "target_table": "customers", "target_column": "customer_id",
        }],
        "business_rules": [{"rule_type": "positive", "table": "orders", "column": "total"}],
        "edge_cases": [{"category": "temporal"}],
    }
    result = score_case(analysis, expected, schema_valid=True)
    assert result["score"] == 100.0


def test_missing_required_relation_reduces_score():
    expected = {
        "must_have_tables": ["customers", "orders"],
        "must_not_have_tables": [],
        "must_have_relationships": [["orders", "customer_id", "customers", "customer_id"]],
        "must_have_rules": [],
        "clarification_required": False,
    }
    analysis = {
        "clarification_required": False,
        "tables": [{"name": "customers"}, {"name": "orders"}],
        "relationships": [],
        "business_rules": [],
    }
    result = score_case(analysis, expected)
    assert result["relationship_recall"] == 0.0
    assert result["score"] == 75.0


def test_invented_tables_are_penalized():
    expected = {
        "must_have_tables": ["customers", "orders"],
        "must_not_have_tables": [],
        "must_have_relationships": [],
        "must_have_rules": [],
        "clarification_required": False,
    }
    analysis = {
        "clarification_required": False,
        "tables": [{"name": "customers"}, {"name": "orders"}, {"name": "payments"}],
        "relationships": [],
        "business_rules": [],
    }
    result = score_case(analysis, expected)
    assert result["unexpected_tables"] == ["payments"]
    assert result["table_recall"] == 1.0
    assert result["table_precision"] == round(2 / 3, 3)
    assert result["table_f1"] < 1.0
    assert result["score"] < 100.0


def test_extra_relationship_reduces_precision_and_score():
    expected = {
        "must_have_tables": ["customers", "orders"],
        "must_have_relationships": [["orders", "customer_id", "customers", "customer_id"]],
        "must_have_rules": [],
        "clarification_required": False,
    }
    analysis = {
        "clarification_required": False,
        "tables": [{"name": "customers"}, {"name": "orders"}],
        "relationships": [
            {"source_table": "orders", "source_column": "customer_id", "target_table": "customers", "target_column": "customer_id"},
            {"source_table": "orders", "source_column": "product_id", "target_table": "products", "target_column": "product_id"},
        ],
        "business_rules": [],
    }
    result = score_case(analysis, expected)
    assert result["relationship_recall"] == 1.0
    assert result["relationship_precision"] == 0.5
    assert result["relationship_f1"] < 1.0
    assert len(result["unexpected_relationships"]) == 1
    assert result["score"] < 100.0


def test_extra_business_rule_reduces_precision_and_score():
    expected = {
        "must_have_tables": ["orders"],
        "must_have_relationships": [],
        "must_have_rules": [{"rule_type": "positive", "table": "orders", "column": "quantity"}],
        "clarification_required": False,
    }
    analysis = {
        "clarification_required": False,
        "tables": [{"name": "orders"}],
        "relationships": [],
        "business_rules": [
            {"rule_type": "positive", "table": "orders", "column": "quantity"},
            {"rule_type": "positive", "table": "orders", "column": "delivery_count"},
        ],
    }
    result = score_case(analysis, expected)
    assert result["rule_recall"] == 1.0
    assert result["rule_precision"] == 0.5
    assert result["rule_f1"] < 1.0
    assert result["unexpected_rule_indices"] == [1]
    assert result["score"] < 100.0


def test_duplicate_relationships_are_reported():
    expected = {
        "must_have_tables": ["customers", "orders"],
        "must_have_relationships": [["orders", "customer_id", "customers", "customer_id"]],
        "must_have_rules": [],
        "clarification_required": False,
    }
    relation = {"source_table": "orders", "source_column": "customer_id", "target_table": "customers", "target_column": "customer_id"}
    analysis = {
        "clarification_required": False,
        "tables": [{"name": "customers"}, {"name": "orders"}],
        "relationships": [relation, relation],
        "business_rules": [],
    }
    result = score_case(analysis, expected)
    assert result["duplicate_relationship_count"] == 1
    assert result["relationship_precision"] == 0.5


def test_schema_invalid_analysis_receives_no_final_credit():
    expected = {
        "must_have_tables": ["customers"],
        "must_have_relationships": [],
        "must_have_rules": [],
        "clarification_required": False,
    }
    analysis = {
        "clarification_required": False,
        "tables": [{"name": "customers"}],
        "relationships": [],
        "business_rules": [],
    }
    result = score_case(analysis, expected, schema_valid=False)
    assert result["raw_score_before_schema_gate"] == 100.0
    assert result["score"] == 0.0


def test_scorer_handles_malformed_collection_types_without_crashing():
    result = score_case(
        {
            "clarification_required": False,
            "tables": None,
            "relationships": "not-a-list",
            "business_rules": None,
            "clarifying_questions": [5, None],
            "edge_cases": None,
        },
        {
            "must_have_tables": ["customers"],
            "must_have_relationships": [],
            "must_have_rules": [],
            "clarification_required": False,
        },
        schema_valid=False,
    )
    assert result["schema_valid"] is False
    assert result["score"] == 0.0
