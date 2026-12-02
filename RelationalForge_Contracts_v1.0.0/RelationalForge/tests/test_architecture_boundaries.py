"""Guard the new application layer against presentation coupling."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def test_application_services_do_not_depend_on_presentation_or_streamlit():
    forbidden = ("ui", "presentation", "streamlit")
    for path in (ROOT / "application").rglob("*.py"):
        for imported in _imports(path):
            assert not any(imported == name or imported.startswith(name + ".") for name in forbidden), (
                f"Presentation dependency found in {path.relative_to(ROOT)}: {imported}"
            )


def test_domain_facade_has_no_presentation_dependency():
    for path in (ROOT / "domain").rglob("*.py"):
        for imported in _imports(path):
            assert not imported.startswith(("ui", "presentation", "streamlit"))
