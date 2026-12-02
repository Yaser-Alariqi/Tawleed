"""Use cases for preparing and approving a source workspace."""
from __future__ import annotations

from typing import Any

from ai.analysis_models import SystemAnalysis
from ai.schema_compiler import compile_analysis, validate_generation_rules_compatible
from domain.errors import DomainOperationError
from infrastructure.ai.provider_gateway import AIProviderGateway
from application.services.schema_service import parse_ddl


def prepare_workspace(*, description: str = "", clarifications: str = "", ddl: str = "",
                      provider: str = "groq", model: str | None = None,
                      api_key: str | None = None, gateway: AIProviderGateway | None = None) -> dict[str, Any]:
    description = (description or "").strip()
    ddl = (ddl or "").strip()
    if not description and not ddl:
        raise DomainOperationError("أدخل وصف النظام أو مخطط SQL، ويمكنك تقديم الاثنين معاً.")

    result: dict[str, Any] = {
        "mode": "combined" if description and ddl else "ai" if description else "sql",
        "analysis": None,
        "metadata": None,
        "schema": None,
        "ddl": ddl,
    }
    if description:
        if not (api_key or "").strip():
            raise DomainOperationError("مفتاح API مطلوب لتحليل الوصف العربي. لا يلزم للمسار المعتمد على SQL فقط.")
        full_text = description
        if (clarifications or "").strip():
            full_text += "\n\nتوضيحات المستخدم:\n" + clarifications.strip()
        gateway = gateway or AIProviderGateway()
        analysis, metadata = gateway.analyze(full_text, api_key or "", provider, model)
        result["analysis"] = analysis.model_dump(mode="json")
        result["metadata"] = _safe_metadata(metadata, provider)
    if ddl:
        schema = parse_ddl(ddl)
        result["schema"] = schema.model_dump(mode="json")
    return result


def approve_workspace(*, analysis_data: dict[str, Any] | None = None, ddl: str = "",
                      generation_rules: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate the reviewed AI contract, compile if present, and parse final DDL."""
    compilation_data: dict[str, Any] | None = None
    rules: dict[str, Any] = dict(generation_rules or {})
    effective_ddl = (ddl or "").strip()
    analysis: SystemAnalysis | None = None
    if analysis_data is not None:
        analysis = SystemAnalysis.model_validate(analysis_data)
        compilation = compile_analysis(analysis)
        compilation_data = {
            "applied_rules": list(compilation.applied_rules),
            "unsupported_rules": list(compilation.unsupported_rules),
            "warnings": list(compilation.warnings),
        }
        rules = compilation.generation_rules
        if not effective_ddl:
            effective_ddl = compilation.sql
        else:
            schema_for_validation = parse_ddl(effective_ddl)
            compatibility_errors = validate_generation_rules_compatible(schema_for_validation, rules)
            if compatibility_errors:
                raise DomainOperationError(
                    "المخطط المقدم لا يتوافق مع قواعد العمل المستخرجة: " + "؛ ".join(compatibility_errors)
                )
    schema = parse_ddl(effective_ddl)
    if analysis is None and rules:
        compatibility_errors = validate_generation_rules_compatible(schema, rules)
        if compatibility_errors:
            raise DomainOperationError("قواعد القالب لا تتوافق مع SQL الحالي: " + "؛ ".join(compatibility_errors))
    return {
        "ddl": effective_ddl,
        "schema": schema.model_dump(mode="json"),
        "generation_rules": rules,
        "compilation": compilation_data,
        "analysis": analysis.model_dump(mode="json") if analysis else None,
    }


def _safe_metadata(metadata: Any, provider: str) -> dict[str, Any]:
    """Whitelist diagnostic metadata; never propagate API keys or raw headers."""
    source = dict(metadata or {})
    allowed = ("provider", "model", "request_id", "response_id", "finish_reason", "usage", "duration_ms")
    safe = {key: source[key] for key in allowed if key in source}
    safe.setdefault("provider", provider)
    return safe
