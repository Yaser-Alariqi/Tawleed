from application.services.schema_service import parse_ddl
from application.services.workspace_service import approve_workspace, prepare_workspace
from domain.errors import DomainOperationError


VALID_DDL = """
CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL
);
CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    amount REAL NOT NULL CHECK (amount >= 0),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);
"""


def test_schema_service_uses_existing_parser_contract():
    schema = parse_ddl(VALID_DDL)
    assert schema.table_names == ["customers", "orders"]
    assert schema.tables["orders"].foreign_keys[0].referenced_table == "customers"


def test_schema_service_rejects_blank_schema():
    try:
        parse_ddl("  ")
    except DomainOperationError as exc:
        assert "أدخل مخطط SQL" in str(exc)
    else:
        raise AssertionError("Blank SQL must be rejected")


def test_prepare_workspace_sql_only_does_not_need_ai_key():
    prepared = prepare_workspace(ddl=VALID_DDL)
    assert prepared["mode"] == "sql"
    assert prepared["analysis"] is None
    assert list(prepared["schema"]["tables"]) == ["customers", "orders"]


def test_approve_workspace_keeps_user_supplied_ddl():
    approved = approve_workspace(ddl=VALID_DDL)
    assert approved["ddl"].strip() == VALID_DDL.strip()
    assert approved["generation_rules"] == {}
    assert list(approved["schema"]["tables"]) == ["customers", "orders"]


def test_template_rules_are_kept_and_checked_during_sql_approval():
    from models.schemas import TEMPLATES
    template = TEMPLATES["ecommerce"]
    approved = approve_workspace(ddl=template["sql"], generation_rules=template["business_rules"])
    assert approved["generation_rules"] == template["business_rules"]
    assert approved["schema"]["tables"]
