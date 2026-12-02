"""Run the same Arabic schema-analysis cases against selected Groq models.

The API key is read only from GROQ_API_KEY. It is never saved in the results.
Uses Python's standard library; no SDK or requests dependency is required.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.analysis_models import SystemAnalysis  # noqa: E402
from ai.groq_client import API_URL, build_groq_payload  # noqa: E402
from benchmarks.scoring import score_case  # noqa: E402

DEFAULT_MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
]


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_prompt() -> str:
    return (ROOT / "ai" / "system_prompt_ar.txt").read_text(encoding="utf-8")


def call_groq(api_key: str, model: str, system_prompt: str, user_prompt: str, timeout: int) -> dict[str, Any]:
    # Use the same prompt composition, strict schema and model-specific settings
    # as the real application. The benchmark must not score a different setup.
    try:
        payload = build_groq_payload(
            user_prompt,
            model=model,
            max_completion_tokens=7000,
            system_prompt=system_prompt,
        )
    except Exception as exc:
        return {"ok": False, "error_type": type(exc).__name__, "error": str(exc)}

    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=encoded,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            elapsed = time.perf_counter() - start
            return {"ok": True, "elapsed_seconds": round(elapsed, 3), "http_status": response.status, "body": json.loads(body)}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        elapsed = time.perf_counter() - start
        return {"ok": False, "elapsed_seconds": round(elapsed, 3), "http_status": exc.code, "error_body": body}
    except Exception as exc:  # network errors/timeouts are recorded per case, not hidden
        elapsed = time.perf_counter() - start
        return {"ok": False, "elapsed_seconds": round(elapsed, 3), "error_type": type(exc).__name__, "error": str(exc)}


def extract_analysis(response: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str], dict[str, Any]]:
    if not response.get("ok"):
        return None, ["api_request_failed"], {}
    body = response.get("body", {})
    try:
        choice = body["choices"][0]
        message = choice["message"]
        content = message.get("content")
        finish_reason = choice.get("finish_reason")
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        return None, [f"response_parse_error: {type(exc).__name__}: {exc}"], {
            "finish_reason": None,
            "usage": body.get("usage", {}),
        }

    errors: list[str] = []
    if message.get("refusal"):
        errors.append("model_refusal")
    if finish_reason not in (None, "stop"):
        errors.append(f"incomplete_response: {finish_reason}")
    if not isinstance(content, str) or not content.strip():
        errors.append("empty_or_non_text_content")
        parsed = None
    else:
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            parsed = None
            errors.append(f"response_json_error: {exc}")

    if parsed is not None:
        try:
            SystemAnalysis.model_validate(parsed)
        except Exception as exc:
            errors.append(f"schema_or_semantic_validation_error: {exc}")
    meta = {
        "finish_reason": finish_reason,
        "usage": body.get("usage", {}),
        "response_id": body.get("id"),
    }
    return parsed, errors, meta


def main() -> int:
    parser = argparse.ArgumentParser(description="قارن نماذج Groq على أوصاف عربية لمخططات قواعد البيانات")
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS, help="معرفات النماذج المراد اختبارها")
    parser.add_argument("--case-ids", nargs="*", default=None, help="معرفات حالات محددة؛ اتركها فارغة لتشغيل المجموعة كلها")
    parser.add_argument("--delay", type=float, default=45.0, help="عدد الثواني بين الطلبات المتتالية لتقليل احتمال تجاوز حد الرموز؛ يمكن تغييره حسب حدود الحساب")
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--output", default=None, help="مسار ملف النتائج JSON")
    args = parser.parse_args()

    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        print("خطأ: لم يتم العثور على GROQ_API_KEY في متغيرات البيئة.")
        print("ضع المفتاح محلياً في PowerShell ثم أعد تشغيل الأمر؛ لا ترسله في المحادثة ولا تضعه داخل الملفات.")
        return 2

    data = load_json(ROOT / "benchmarks" / "arabic_cases.json")
    cases = data["cases"]
    if args.case_ids:
        wanted = set(args.case_ids)
        cases = [case for case in cases if case["id"] in wanted]
        missing = wanted - {case["id"] for case in cases}
        if missing:
            print(f"تحذير: معرفات الحالات غير الموجودة: {', '.join(sorted(missing))}")
    if not cases:
        print("لا توجد حالات اختبار للتشغيل.")
        return 2

    system_prompt = load_prompt()
    results: dict[str, Any] = {
        "benchmark_version": data["benchmark_version"],
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "models": {},
        "notes": [
            "المقارنة تستخدم الوصف العربي نفسه ومخطط JSON نفسه لجميع النماذج.",
            "الدرجة آلية أولية وتستخدم precision وrecall وF1 للجداول والعلاقات وقواعد العمل؛ يجب مراجعة الاستجابات يدوياً.",
            "تستخدم المقارنة الآن نفس بناء الطلب وإعدادات كل نموذج المستخدمة في التطبيق.",
            "لا تحفظ مفاتيح API في هذا الملف.",
        ],
    }

    total = len(args.models) * len(cases)
    completed = 0
    for model in args.models:
        model_results = []
        print(f"\n=== النموذج: {model} ===")
        for case_index, case in enumerate(cases):
            completed += 1
            print(f"[{completed}/{total}] {case['id']} ...", flush=True)
            response = call_groq(api_key, model, system_prompt, case["description"], args.timeout)
            analysis, validation_errors, meta = extract_analysis(response)
            score = score_case(analysis or {}, case["expected"], schema_valid=analysis is not None and not validation_errors)
            item = {
                "case_id": case["id"],
                "category": case["category"],
                "api_ok": response.get("ok", False),
                "http_status": response.get("http_status"),
                "elapsed_seconds": response.get("elapsed_seconds"),
                "usage": meta.get("usage", {}),
                "finish_reason": meta.get("finish_reason"),
                "response_id": meta.get("response_id"),
                "validation_errors": validation_errors,
                "score": score,
                "analysis": analysis,
                "api_error": response.get("error_body") or response.get("error"),
            }
            model_results.append(item)
            if response.get("ok") and analysis is not None:
                print(f"    الدرجة: {score['score']}/100 | schema: {'صالح' if not validation_errors else 'غير صالح'}")
            else:
                print(f"    فشل الطلب: HTTP {response.get('http_status')} {response.get('error_type', '')}")
            if case_index < len(cases) - 1 and args.delay > 0:
                time.sleep(args.delay)
        api_successes = [item for item in model_results if item["api_ok"]]
        successful_scores = [item["score"]["score"] for item in api_successes]
        valid_schema_items = [item for item in api_successes if item["score"]["schema_valid"]]
        results["models"][model] = {
            "average_score": round(sum(successful_scores) / len(successful_scores), 2) if successful_scores else None,
            "api_successful_requests": len(api_successes),
            "schema_valid_requests": len(valid_schema_items),
            "schema_valid_rate": round(len(valid_schema_items) / len(model_results), 3) if model_results else 0.0,
            "total_cases": len(model_results),
            "cases": model_results,
        }

    output_path = Path(args.output) if args.output else ROOT / "benchmarks" / "results" / f"groq_benchmark_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    if not output_path.is_absolute():
        output_path = ROOT / output_path
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nتم حفظ النتائج في: {output_path}")
    print("ملاحظة: لم يتم تغيير محرك التوليد الحالي أو واجهة التطبيق.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
