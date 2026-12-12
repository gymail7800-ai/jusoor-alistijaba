"""Unmounted append-only correction and appeal intake contract.

Only encrypted correction evidence is accepted. The repository adapter must
append an event and enforce atomic idempotency; this router does not mount itself.
"""
from __future__ import annotations

from enum import Enum
from typing import Protocol

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .registration_api import EncryptedRegistrationEnvelope, AbuseGuard


class AppealKind(str, Enum):
    correction = "correction"
    eligibility_review = "eligibility_review"
    duplicate_record = "duplicate_record"
    access_or_privacy = "access_or_privacy"


class AppealSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    idempotency_key: str = Field(min_length=16, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    # JSON clients submit enum values as strings; keep strict validation for
    # the surrounding payload while allowing this bounded enum conversion.
    kind: AppealKind = Field(strict=False)
    encrypted_details: EncryptedRegistrationEnvelope


class AppealReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    appeal_ref: str
    status: str


class AppealRepository(Protocol):
    def append_appeal_event(self, *, registration_ref: str, idempotency_key: str,
                            kind: str, encrypted_details: dict) -> str: ...


def create_appeal_router(*, repository: AppealRepository, abuse_guard: AbuseGuard) -> APIRouter:
    """Build an unmounted router; adapters must enforce ownership and idempotency."""
    router = APIRouter(prefix="/v1/remote-registrations", tags=["registration-corrections-appeals"])

    @router.post("/{registration_ref}/appeals", response_model=AppealReceipt, status_code=202)
    def submit_appeal(registration_ref: str, payload: AppealSubmission, request: Request):
        if not registration_ref or len(registration_ref) > 120 or not all(
            ch.isalnum() or ch in "_-" for ch in registration_ref
        ):
            raise HTTPException(status_code=404, detail="registration_resource_not_found")
        client_host = request.client.host if request.client else "unknown"
        try:
            allowed = abuse_guard.allow(client_host)
        except Exception:
            raise HTTPException(status_code=503, detail="appeal_temporarily_unavailable")
        if not allowed:
            raise HTTPException(status_code=429, detail="appeal_rate_limited")
        try:
            appeal_ref = repository.append_appeal_event(
                registration_ref=registration_ref,
                idempotency_key=payload.idempotency_key,
                kind=payload.kind.value,
                encrypted_details=payload.encrypted_details.model_dump(),
            )
        except LookupError:
            raise HTTPException(status_code=404, detail="registration_resource_not_found")
        except Exception:
            raise HTTPException(status_code=503, detail="appeal_temporarily_unavailable")
        if not isinstance(appeal_ref, str) or not appeal_ref.startswith("APL-") or len(appeal_ref) > 120:
            raise HTTPException(status_code=503, detail="appeal_temporarily_unavailable")
        return AppealReceipt(appeal_ref=appeal_ref, status="received")

    return router
