"""Metadata-only audit events for the Jusoor AI Engine.

Events are emitted to the application's standard logger so the runtime can route
them to its approved log sink. This module deliberately never accepts task text,
context, credentials, contact details, or provider responses.
"""
import json
import logging
from typing import Literal
from uuid import uuid4

logger = logging.getLogger("jusoor_ai_engine.audit")

AuditEvent = Literal[
    "task_completed",
    "task_failed",
    "integration_completed",
    "integration_failed",
]
AuditRole = Literal[
    "operations", "data", "response", "oversight", "reporting", "multi_agent"
]
AuditMode = Literal["mock", "crewai"]
AuditStatus = Literal["simulated", "completed", "blocked", "failed"]


def emit_audit_event(
    *,
    event: AuditEvent,
    role: AuditRole,
    mode: AuditMode,
    status: AuditStatus,
    approval_required: bool = True,
    writes_performed: bool = False,
) -> str:
    """Emit an allowlisted, content-free audit record and return its event ID."""
    event_id = str(uuid4())
    record = {
        "event_id": event_id,
        "event": event,
        "role": role,
        "mode": mode,
        "status": status,
        "approval_required": bool(approval_required),
        "writes_performed": bool(writes_performed),
    }
    logger.info("jusoor_audit %s", json.dumps(record, separators=(",", ":"), sort_keys=True))
    return event_id
