from core.relationship_count_planner import RelationshipCountPlanner


def _parents():
    return [{"id": 1}, {"id": 2}, {"id": 3}]


def _first(length: int) -> int:
    return 0


def test_minimum_count_planner_distributes_child_rows_to_underfilled_parents():
    planner = RelationshipCountPlanner([{
        "parent_table": "orders", "child_table": "order_items", "via_fk": "order_id",
        "minimum": 1, "maximum": None,
    }])
    parents = _parents()
    first = planner.choose_parent(
        child_table="order_items", fk_column="order_id", parent_table="orders",
        referenced_column="id", pool=parents, choose_index=_first,
    )
    assert first == parents[0]
    planner.record_child_row("order_items", {"order_id": 1})
    second = planner.choose_parent(
        child_table="order_items", fk_column="order_id", parent_table="orders",
        referenced_column="id", pool=parents, choose_index=_first,
    )
    assert second == parents[1]


def test_maximum_count_planner_never_assigns_above_limit():
    planner = RelationshipCountPlanner([{
        "parent_table": "orders", "child_table": "order_items", "via_fk": "order_id",
        "minimum": None, "maximum": 1,
    }])
    parents = _parents()[:2]
    first = planner.choose_parent(
        child_table="order_items", fk_column="order_id", parent_table="orders",
        referenced_column="id", pool=parents, choose_index=_first,
    )
    planner.record_child_row("order_items", {"order_id": first["id"]})
    second = planner.choose_parent(
        child_table="order_items", fk_column="order_id", parent_table="orders",
        referenced_column="id", pool=parents, choose_index=_first,
    )
    planner.record_child_row("order_items", {"order_id": second["id"]})
    third = planner.choose_parent(
        child_table="order_items", fk_column="order_id", parent_table="orders",
        referenced_column="id", pool=parents, choose_index=_first,
    )
    assert third is None


def test_minimum_and_maximum_limits_are_combined_safely():
    planner = RelationshipCountPlanner([
        {"parent_table": "orders", "child_table": "order_items", "via_fk": "order_id", "minimum": 1, "maximum": None},
        {"parent_table": "orders", "child_table": "order_items", "via_fk": "order_id", "minimum": None, "maximum": 2},
    ])
    assert planner.limits_for("order_items", "order_id", "orders") == (1, 2)
