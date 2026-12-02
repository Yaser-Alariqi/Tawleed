"""RelationalForge local HTTP API and static web application."""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from ai.ai_service import AIProviderError
from application.contracts import (
    AIProviderValidationInput,
    ExportInput,
    GenerationInput,
    WorkspaceApprovalInput,
    WorkspaceInput,
)
from presentation.api.schemas import (
    AIProvidersResponse,
    AIValidationResponse,
    APIHealthResponse,
    GenerationResponse,
    TemplatesResponse,
    WorkspaceApprovalResponse,
    WorkspacePrepareResponse,
)
from application.services.export_service import build_export_files, make_bundle
from application.transport import to_transport_data
from application.services.generation_service import generate_data
from application.services.workspace_service import approve_workspace, prepare_workspace
from core.verification_status import overall_verification_status
from infrastructure.ai.provider_gateway import AIProviderGateway

logger = logging.getLogger("relationalforge.api")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
WEB_ROOT = PROJECT_ROOT / "web"

app = FastAPI(
    title="RelationalForge API",
    description="Local-first API for relational synthetic test-data generation and verification.",
    version="2.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

_ALLOWED_ORIGINS = [
    "http://127.0.0.1:8765",
    "http://localhost:8765",
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, AIProviderError):
        return HTTPException(status_code=502, detail=str(exc))
    if isinstance(exc, (ValueError, TypeError)):
        return HTTPException(status_code=422, detail=str(exc))
    logger.exception("Unhandled API operation failure", exc_info=exc)
    return HTTPException(status_code=500, detail="حدث خطأ داخلي أثناء تنفيذ العملية. راجع سجل التشغيل المحلي.")


@app.get("/api/v1/health", response_model=APIHealthResponse)
def health() -> dict[str, Any]:
    return {"status": "ok", "service": "RelationalForge", "version": app.version}


@app.get("/api/v1/ai/providers", response_model=AIProvidersResponse)
def ai_providers() -> dict[str, Any]:
    return {"providers": AIProviderGateway().providers()}


@app.post("/api/v1/ai/validate", response_model=AIValidationResponse)
def validate_ai_provider(payload: AIProviderValidationInput) -> dict[str, Any]:
    if not (payload.api_key or "").strip():
        raise HTTPException(status_code=422, detail="أدخل مفتاح API لاختبار الاتصال.")
    try:
        data = AIProviderGateway().validate(payload.api_key or "", payload.provider, payload.model)
        # Provider adapter returns only service diagnostics; never return secrets.
        return {"status": "ok", "provider": payload.provider, "details": data}
    except Exception as exc:
        raise _http_error(exc) from exc


@app.get("/api/v1/templates", response_model=TemplatesResponse)
def templates() -> dict[str, Any]:
    from models.schemas import TEMPLATES
    return {
        "templates": {
            key: {
                "label": item["label"],
                "description": item["description"],
                "sql": item["sql"],
                "business_rules": item.get("business_rules", {}),
            }
            for key, item in TEMPLATES.items()
        }
    }


@app.post("/api/v1/workspace/prepare", response_model=WorkspacePrepareResponse)
def workspace_prepare(payload: WorkspaceInput) -> dict[str, Any]:
    try:
        return prepare_workspace(
            description=payload.description,
            clarifications=payload.clarifications,
            ddl=payload.ddl,
            provider=payload.provider,
            model=payload.model,
            api_key=payload.api_key,
        )
    except Exception as exc:
        raise _http_error(exc) from exc


@app.post("/api/v1/workspace/approve", response_model=WorkspaceApprovalResponse)
def workspace_approve(payload: WorkspaceApprovalInput) -> dict[str, Any]:
    try:
        return approve_workspace(
            analysis_data=payload.analysis,
            ddl=payload.ddl,
            generation_rules=payload.generation_rules,
        )
    except Exception as exc:
        raise _http_error(exc) from exc


@app.post("/api/v1/generate", response_model=GenerationResponse)
def generate(payload: GenerationInput) -> dict[str, Any]:
    try:
        compilation = payload.compilation or {}
        unsupported = compilation.get("unsupported_rules", [])
        ai_declared_rules = (payload.ai_analysis or {}).get("business_rules", [])
        declared_rules_available = bool(payload.business_rules or ai_declared_rules or
                                        compilation.get("applied_rules") or unsupported)
        outcome = generate_data(
            ddl=payload.ddl,
            records_per_table=payload.records_per_table,
            edge_case_mode=payload.edge_case_mode,
            seed=payload.seed,
            use_seed=payload.use_seed,
            business_rules=payload.business_rules,
            use_business_rules=payload.use_business_rules,
            business_rules_available=declared_rules_available,
        )
        overall = overall_verification_status(
            outcome.validation.status,
            outcome.business_rule_issues,
            unsupported,
            business_rules_available=outcome.business_rules_available,
            business_rules_enabled=outcome.business_rules_enabled,
        )
        result = outcome.result
        return {
            "generation_result": to_transport_data(result),
            "validation": to_transport_data(outcome.validation),
            "business_rule_issues": outcome.business_rule_issues,
            "business_rules_available": outcome.business_rules_available,
            "business_rules_enabled": outcome.business_rules_enabled,
            "ai_analysis": payload.ai_analysis,
            "ai_metadata": payload.ai_metadata,
            "compilation": compilation,
            "overall_status": overall,
            "metrics": {
                "tables": len(result.parsed_schema.tables),
                "columns": sum(len(table.columns) for table in result.parsed_schema.tables.values()),
                "relationships": sum(len(table.foreign_keys) for table in result.parsed_schema.tables.values()),
                "valid_records": result.total_valid_records,
                "valid_edge_records": result.total_valid_edge_records,
                "invalid_tests": result.total_invalid_records,
                "tested_records": outcome.validation.total_records_tested,
                "expected_failures": outcome.validation.expected_failures,
                "unexpected_failures": outcome.validation.unexpected_failures,
                "unverified_failures": outcome.validation.unverified_failures,
            },
        }
    except Exception as exc:
        raise _http_error(exc) from exc


@app.post(
    "/api/v1/exports/bundle",
    response_class=Response,
    responses={
        200: {
            "description": "ZIP archive containing schema, generated data and validation reports.",
            "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
def export_bundle(payload: ExportInput) -> Response:
    try:
        files = build_export_files(
            generation_result=payload.generation_result,
            validation=payload.validation,
            business_rule_issues=payload.business_rule_issues,
            ai_analysis=payload.ai_analysis,
            ai_metadata=payload.ai_metadata,
            compilation=payload.compilation,
            business_rules_available=payload.business_rules_available,
            business_rules_enabled=payload.business_rules_enabled,
        )
        return Response(
            content=make_bundle(files),
            media_type="application/zip",
            headers={"Content-Disposition": 'attachment; filename="relationalforge-export.zip"'},
        )
    except Exception as exc:
        raise _http_error(exc) from exc


if WEB_ROOT.is_dir():
    app.mount("/", StaticFiles(directory=str(WEB_ROOT), html=True), name="web")
