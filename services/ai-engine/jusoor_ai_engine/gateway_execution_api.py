"""Server-only API ingress for the Jusoor multi-gate execution service.

This router is intentionally unmounted. The host application must install trusted
middleware that verifies Supabase JWT + channel binding + active membership, calls
the durable channel-session repository, and sets request.state.authorized_channel_session.
No client-provided identity, role, tenant authority, record-access proof, or approval
flag is accepted by this API.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .channel_sessions import AuthorizedChannelSession
from .gateway_execution import ExecutionIntent, GatewayExecutionService


class GatewayExecutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    intent: ExecutionIntent
    message_text: str = Field(min_length=1, max_length=1000)


class GatewayExecutionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    executed: bool
    reason: str
    allowed: bool
    decision_reason: str
    requires_human_approval: bool
    execution_ref: str | None = None
    idempotency_key: str | None = None
    execution_status: str | None = None


def create_gateway_execution_router(
    service: GatewayExecutionService,
) -> APIRouter:
    """Build an unmounted router; only trusted server middleware can authorize it."""
    router = APIRouter(
        prefix="/internal/gateway",
        tags=["internal-gateway-execution"],
    )

    @router.post("/execute", response_model=GatewayExecutionResponse)
    def execute_intent(
        payload: GatewayExecutionRequest,
        request: Request,
    ) -> GatewayExecutionResponse:
        session = getattr(request.state, "authorized_channel_session", None)
        if not isinstance(session, AuthorizedChannelSession):
            raise HTTPException(status_code=403, detail="authorized_channel_session_required")

        now = datetime.now(timezone.utc)
        if now >= session.expires_at or now >= session.idle_expires_at:
            raise HTTPException(status_code=401, detail="channel_session_expired")

        try:
            result = service.execute(
                session=session,
                intent=payload.intent,
                message_text=payload.message_text,
            )
        except Exception:
            raise HTTPException(status_code=503, detail="gateway_execution_unavailable")

        decision = result.decision
        return GatewayExecutionResponse(
            executed=result.executed,
            reason=result.reason,
            allowed=decision.allowed,
            decision_reason=decision.reason,
            requires_human_approval=decision.requires_human_approval,
            execution_ref=result.execution_ref,
            idempotency_key=result.idempotency_key,
            execution_status=result.execution_status,
        )

    return router
