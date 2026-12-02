from __future__ import annotations

import json
from pathlib import Path


def test_arabic_benchmark_dataset_is_complete_and_has_unique_ids():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "benchmarks" / "arabic_cases.json").read_text(encoding="utf-8"))
    cases = payload["cases"]
    ids = [case["id"] for case in cases]
    assert payload["language"] == "ar"
    assert len(cases) == 7
    assert len(ids) == len(set(ids))
    assert all(any("\u0600" <= char <= "\u06ff" for char in case["description"]) for case in cases)
    assert all("must_have_tables" in case["expected"] for case in cases)
