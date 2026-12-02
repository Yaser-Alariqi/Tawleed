"""Version 1 HTTP response contracts for the public RelationalForge API."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from application.contracts import (
    AIProviderValidationInput,
    ExportInput,
    GenerationInput,
    WorkspaceApprovalInput,
    WorkspaceInput,
)


class APIHealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: Literal["RelationalForge"] = "RelationalForge"
    version: str


class APIMessage(BaseModel):
    status: str = "ok"
    message: str


class AIProviderInfo(BaseModel):
    name: str
    default_model: str
    models: dict[str, str]


class AIProvidersResponse(BaseModel):
    providers: dict[str, AIProviderInfo]


class AIValidationResponse(BaseModel):
    status: Literal["ok"]
    provider: Literal["groq", "gemini"]
    details: dict[str, Any] = Field(default_factory=dict)


class TemplateInfo(BaseModel):
    label: str
    description: str
    sql: str
    business_rules: dict[str, Any] = Field(default_factory=dict)


class TemplatesResponse(BaseModel):
    templates: dict[str, TemplateInfo]


class WorkspacePrepareResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    mode: Literal["combined", "ai", "sql"]
    analysis: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None
    schema_data: dict[str, Any] | None = Field(default=None, alias="schema")
    ddl: str = ""


class WorkspaceApprovalResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    ddl: str
    schema_data: dict[str, Any] = Field(alias="schema")
    generation_rules: dict[str, Any] = Field(default_factory=dict)
    compilation: dict[str, Any] | None = None
    analysis: dict[str, Any] | None = None


class GenerationMetrics(BaseModel):
    tables: int
    columns: int
    relationships: int
    valid_records: int
    valid_edge_records: int
    invalid_tests: int
    tested_records: int
    expected_failures: int
    unexpected_failures: int
    unverified_failures: int


class GenerationResponse(BaseModel):
    generation_result: dict[str, Any]
    validation: dict[str, Any]
    business_rule_issues: list[dict[str, Any]] = Field(default_factory=list)
    business_rules_available: bool
    business_rules_enabled: bool
    ai_analysis: dict[str, Any] | None = None
    ai_metadata: dict[str, Any] | None = None
    compilation: dict[str, Any] = Field(default_factory=dict)
    metrics: GenerationMetrics
    overall_status: Literal[
        "SUCCESS",
        "PARTIALLY_VERIFIED",
        "EXPECTED_FAILURE",
        "UNEXPECTED_FAILURE",
        "NOT_VERIFIED",
    ]


__all__ = [
    "AIProviderInfo",
    "AIProviderValidationInput",
    "AIProvidersResponse",
    "AIValidationResponse",
    "APIHealthResponse",
    "APIMessage",
    "ExportInput",
    "GenerationInput",
    "GenerationMetrics",
    "GenerationResponse",
    "TemplateInfo",
    "TemplatesResponse",
    "WorkspaceApprovalInput",
    "WorkspaceApprovalResponse",
    "WorkspaceInput",
    "WorkspacePrepareResponse",
]
