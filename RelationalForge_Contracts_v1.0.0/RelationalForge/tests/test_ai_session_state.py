from ai.session_state import invalidate_ai_downstream_state


def test_changing_ai_description_invalidates_all_derived_artifacts():
    state = {
        "ai_analysis": {"system_name": "متجر"},
        "ai_review_checked": True,
        "ai_approved": True,
        "ai_compilation": object(),
        "ai_generation_rules": {"date_follows_parent": [{}]},
        "schema": object(),
        "generation_result": object(),
        "validation": object(),
        "active_generation_rules": {"date_follows_parent": [{}]},
        "business_rule_issues": [{"message": "old"}],
    }
    invalidate_ai_downstream_state(state)
    assert state["ai_analysis"]["system_name"] == "متجر"  # retained only for stale review notice
    assert state["ai_review_checked"] is False
    assert state["ai_approved"] is False
    assert state["ai_compilation"] is None
    assert state["ai_generation_rules"] == {}
    assert state["schema"] is None
    assert state["generation_result"] is None
    assert state["validation"] is None
    assert state["active_generation_rules"] == {}
    assert state["business_rule_issues"] == []
