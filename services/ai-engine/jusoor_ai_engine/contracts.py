from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

AgentRole = Literal["executive", "ux", "data", "partnerships", "response", "quality", "operations", "oversight", "reporting", "multi_agent"]


class TaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: AgentRole
    objective: str = Field(min_length=5, max_length=2000)
    context: dict[str, str] = Field(default_factory=dict, max_length=20)

    @field_validator("context")
    @classmethod
    def validate_context_size(cls, value: dict[str, str]) -> dict[str, str]:
        if any(len(key) > 80 or len(item) > 2000 for key, item in value.items()):
            raise ValueError("context keys must be <=80 and values <=2000 characters")
        return value


class TaskResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["simulated", "completed", "blocked"]
    role: AgentRole
    summary: str
    requires_human_approval: bool = True
    writes_performed: bool = False


class IntegrationTriageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_reference: str = Field(min_length=3, max_length=120)
    source_channel: Literal["platform", "telegram", "web"] = "platform"
    telegram_chat_ref: str | None = Field(default=None, max_length=100)
    role: AgentRole = "response"
    objective: str = Field(min_length=5, max_length=2000)
    context: dict[str, str] = Field(default_factory=dict, max_length=20)

    @field_validator("context")
    @classmethod
    def validate_context_size(cls, value: dict[str, str]) -> dict[str, str]:
        if any(len(key) > 80 or len(item) > 2000 for key, item in value.items()):
            raise ValueError("context keys must be <=80 and values <=2000 characters")
        return value


class IntegrationTriageResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["simulated", "completed", "blocked"]
    dry_run: bool = True
    # Pattern redaction is incomplete; True is reserved for a future verified classifier/redactor.
    pii_redacted: bool = False
    case_reference: str
    source_channel: Literal["platform", "telegram", "web"]
    role: AgentRole
    engine_summary: str
    telegram_draft: dict[str, str | bool]
    platform_payload: dict[str, str | bool]
    requires_human_approval: bool = True
    writes_performed: bool = False
