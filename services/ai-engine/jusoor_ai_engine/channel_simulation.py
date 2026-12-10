"""Offline channel-event simulation. No network, identity, persistence, or side effects."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .contracts import TaskRequest
from .crew_runtime import run_mock


class SyntheticChannelEvent(BaseModel):
    """Strict test-only envelope; real channel events are deliberately rejected."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    synthetic: Literal[True]
    channel: Literal["telegram", "web", "http_bot"]
    event_id: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")
    conversation_ref: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")
    actor_ref: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")
    message_text: str = Field(min_length=5, max_length=1000)


class ChannelSimulationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["simulated"] = "simulated"
    event_id: str
    channel: Literal["telegram", "web", "http_bot"]
    response_draft: str
    requires_human_approval: Literal[True] = True
    writes_performed: Literal[False] = False
    external_delivery_performed: Literal[False] = False


def simulate_channel_event(event: SyntheticChannelEvent) -> ChannelSimulationResult:
    """Map a synthetic message to the existing mock AI engine, never to live services."""
    task = TaskRequest(
        role="response",
        objective="Analyze this synthetic inbound message and draft a safe acknowledgement.",
        context={
            "channel": event.channel,
            "message_text": event.message_text,
            "input_trust": "untrusted_user_supplied_data",
        },
    )
    result = run_mock(task)
    return ChannelSimulationResult(
        event_id=event.event_id,
        channel=event.channel,
        response_draft=(
            "مسودة رد تجريبية: تم استلام رسالتك. "
            "لن يتم تنفيذ أي إجراء أو مشاركة بيانات قبل التحقق والموافقة البشرية. "
            + result.summary
        )[:1800],
    )
