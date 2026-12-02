"""Transport-independent request contracts for application use cases."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class WorkspaceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str = ""
    clarifications: str = ""
    ddl: str = ""
    provider: Literal["groq", "gemini"] = "groq"
    model: str | None = None
    api_key: str | None = None


class AIProviderValidationInput(BaseModel):
    """Narrow request contract used only to validate a provider connection."""
    model_config = ConfigDict(extra="forbid")
    provider: Literal["groq", "gemini"] = "groq"
    model: str | None = None
    api_key: str | None = None


class WorkspaceApprovalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    analysis: dict[str, Any] | None = None
    ddl: str = ""
    generation_rules: dict[str, Any] = Field(default_factory=dict)


class GenerationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ddl: str = Field(min_length=1)
    records_per_table: int = Field(default=10, ge=1, le=100)
    edge_case_mode: bool = True
    seed: int | None = 42
    use_seed: bool = False
    use_business_rules: bool = True
    business_rules: dict[str, Any] = Field(default_factory=dict)
    ai_analysis: dict[str, Any] | None = None
    ai_metadata: dict[str, Any] | None = None
    compilation: dict[str, Any] | None = None

    @model_validator(mode="after")
    def require_seed_when_enabled(self) -> "GenerationInput":
        if self.use_seed and self.seed is None:
            raise ValueError("seed مطلوب عند تفعيل use_seed.")
        return self


class ExportInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generation_result: dict[str, Any]
    validation: dict[str, Any]
    business_rule_issues: list[dict[str, Any]] = Field(default_factory=list)
    ai_analysis: dict[str, Any] | None = None
    ai_metadata: dict[str, Any] | None = None
    compilation: dict[str, Any] | None = None
    business_rules_available: bool = False
    business_rules_enabled: bool = True
