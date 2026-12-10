"""Authenticated, unmounted API for requester-owned execution status."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Path
from pydantic import BaseModel, ConfigDict

from .approval_api import _active_actor, _bearer_token, _verified_subject


class ExecutionStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    execution_ref: str
    status: Literal["queued", "processing", "succeeded", "failed", "unknown"]


def create_execution_status_router(
    *, token_verifier, memberships, status_repository,
) -> APIRouter:
    """Build a router; the host must mount it behind trusted server middleware."""
    router = APIRouter(prefix="/internal/executions", tags=["internal-execution-status"])

    @router.get("/{execution_ref}", response_model=ExecutionStatusResponse)
    def get_execution_status(
        execution_ref: str = Path(min_length=36, max_length=36),
        organization_ref: str = "",
        authorization: str | None = Header(default=None),
    ) -> ExecutionStatusResponse:
        subject_ref = _verified_subject(_bearer_token(authorization), token_verifier)
        if not organization_ref or len(organization_ref) > 120:
            raise HTTPException(status_code=404, detail="execution_resource_not_found")
        _active_actor(
            subject_ref=subject_ref,
            organization_ref=organization_ref,
            memberships=memberships,
        )
        try:
            item = status_repository.get_for_requester(
                execution_ref=execution_ref,
                organization_ref=organization_ref,
                requester_ref=subject_ref,
            )
        except Exception:
            raise HTTPException(status_code=503, detail="execution_status_unavailable")
        if item is None:
            raise HTTPException(status_code=404, detail="execution_resource_not_found")
        return ExecutionStatusResponse(
            execution_ref=item.execution_ref,
            status=item.status,
        )

    return router
