from ai.groq_json_schema import build_analysis_json_schema


def _walk_objects(schema):
    if isinstance(schema, dict):
        if schema.get("type") == "object":
            yield schema
        for value in schema.values():
            yield from _walk_objects(value)
    elif isinstance(schema, list):
        for value in schema:
            yield from _walk_objects(value)


def test_every_json_object_is_closed_for_strict_mode():
    schema = build_analysis_json_schema()
    for item in _walk_objects(schema):
        assert item.get("additionalProperties") is False
        assert set(item.get("required", [])) == set(item.get("properties", {}).keys())


def test_root_contract_contains_all_required_analysis_sections():
    schema = build_analysis_json_schema()
    assert schema["type"] == "object"
    assert set(schema["required"]) == {
        "system_name", "summary_ar", "clarification_required", "clarifying_questions",
        "assumptions", "tables", "relationships", "business_rules", "edge_cases",
    }
