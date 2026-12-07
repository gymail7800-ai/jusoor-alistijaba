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
