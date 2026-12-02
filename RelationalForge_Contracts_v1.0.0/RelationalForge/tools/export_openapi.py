"""Regenerate the checked-in RelationalForge v1 OpenAPI contract snapshot."""
from __future__ import annotations

import json
from pathlib import Path

from presentation.api.main import app


ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "contracts" / "openapi-v1.json"


def main() -> None:
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    DESTINATION.write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"Updated contract snapshot: {DESTINATION.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
