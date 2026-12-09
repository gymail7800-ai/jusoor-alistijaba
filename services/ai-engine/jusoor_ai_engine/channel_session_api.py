"""Authenticated, unmounted API for revoking a user's channel session."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from .channel_sessions import SessionError


class SessionRevokeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    session_ref: str
    status: Literal["revoked"]


def create_channel_session_router(*, token_verifier, session_repository) -> APIRouter:
    """Create an unmounted router; repository must use the session-only DB role."""
    router = APIRouter(
        prefix="/internal/channel-sessions",
        tags=["internal-channel-sessions"],
    )

    @router.delete("/{session_ref}", response_model=SessionRevokeResponse)
    def revoke_session(
        session_ref: str,
        organization_ref: str = Query(min_length=3, max_length=120),
        authorization: str | None = Header(default=None),
    ) -> SessionRevokeResponse:
        scheme, separator, token = (authorization or "").partition(" ")
        if not separator or scheme.lower() != "bearer" or not token or token.strip() != token:
            raise HTTPException(status_code=401, detail="invalid_bearer_token")
        try:
            claims = token_verifier.verify(token)
        except Exception:
            claims = None
        subject_ref = getattr(claims, "subject_ref", None)
        if not isinstance(subject_ref, str) or not subject_ref:
            raise HTTPException(status_code=401, detail="invalid_bearer_token")
        try:
            result = session_repository.revoke(
                session_ref=session_ref,
                requester_ref=subject_ref,
                organization_ref=organization_ref,
            )
        except SessionError:
            # Avoid disclosing whether another user's session exists.
            raise HTTPException(status_code=404, detail="channel_session_not_found")
        except Exception:
            raise HTTPException(status_code=503, detail="session_service_unavailable")
        return SessionRevokeResponse(
            session_ref=result.session_ref, status="revoked"
        )

    return router
