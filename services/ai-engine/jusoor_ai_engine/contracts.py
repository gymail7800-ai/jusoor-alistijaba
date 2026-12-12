from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

AgentRole = Literal["executive", "ux", "data", "partnerships", "response", "quality", "operations", "oversight", "reporting", "multi_agent"]
QueueDepartment = Literal["OPS-01", "UX-02", "DATA-03", "REV-04", "FIELD-05", "QA-06"]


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


class QueueTaskPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    data_classification: Literal["synthetic"]
    record_ref: str = Field(pattern=r"^SYN-[A-Za-z0-9-]{3,80}$")
    department: QueueDepartment
    action: str = Field(min_length=2, max_length=80, pattern=r"^[a-z][a-z0-9_.-]+$")


class QueueEnqueueRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_type: Literal["jusoor.agent.dispatch"]
    idempotency_key: str = Field(min_length=8, max_length=180, pattern=r"^[A-Za-z0-9._:-]{8,180}$")
    payload: QueueTaskPayload
    max_attempts: int = Field(default=5, ge=1, le=20)


class QueueEnqueueResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: UUID
    status: str
    created: bool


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
    pii_redacted: bool = True
    case_reference: str
    source_channel: Literal["platform", "telegram", "web"]
    role: AgentRole
    engine_summary: str
    telegram_draft: dict[str, str | bool]
    platform_payload: dict[str, str | bool]
    requires_human_approval: bool = True
    writes_performed: bool = False
