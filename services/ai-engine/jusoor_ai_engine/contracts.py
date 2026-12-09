from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

AgentRole = Literal["operations", "data", "response", "oversight", "reporting", "multi_agent"]


class TaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: AgentRole
    objective: str = Field(min_length=5, max_length=2000)
    context: dict[str, str] = Field(default_factory=dict, max_length=20)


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
