from core.dependency_manager import analyze_dependencies
from core.schema_parser import parse_schema
from models.schemas import ECOMMERCE_SQL


def test_correct_dependency_ordering():
    analysis = analyze_dependencies(parse_schema(ECOMMERCE_SQL))
    order = analysis.order
    assert order.index("customers") < order.index("orders") < order.index("order_items")
    assert order.index("products") < order.index("order_items")
    assert not analysis.cycles
    assert not analysis.blocked_tables


def test_circular_dependency_detected():
    sql = """
    CREATE TABLE a (id INTEGER PRIMARY KEY, b_id INTEGER REFERENCES b(id));
    CREATE TABLE b (id INTEGER PRIMARY KEY, a_id INTEGER REFERENCES a(id));
    """
    analysis = analyze_dependencies(parse_schema(sql))
    assert analysis.cycles
    assert set(analysis.cycles[0]) == {"a", "b"}
    assert not analysis.blocked_tables
    assert any("NULL" in warning for warning in analysis.warnings)


def test_unsafe_cycle_is_blocked():
    sql = """
    CREATE TABLE a (id INTEGER PRIMARY KEY, b_id INTEGER NOT NULL REFERENCES b(id));
    CREATE TABLE b (id INTEGER PRIMARY KEY, a_id INTEGER NOT NULL REFERENCES a(id));
    """
    analysis = analyze_dependencies(parse_schema(sql))
    assert analysis.cycles
    assert analysis.blocked_tables == {"a", "b"}
    assert any("NOT NULL" in warning for warning in analysis.warnings)
