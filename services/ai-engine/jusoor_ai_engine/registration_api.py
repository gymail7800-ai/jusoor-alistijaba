"""Unmounted, encrypted-envelope-only remote registration intake.

This router is deliberately not mounted by the public application. A host must
inject a trusted repository and abuse guard before exposing it. Plaintext
beneficiary fields are never accepted by this boundary.
"""
from __future__ import annotations

import base64
import binascii
import re
from typing import Protocol

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator


class EncryptedRegistrationEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    schema_version: int = Field(ge=1, le=10)
    algorithm: str = Field(pattern=r"^A256GCM$")
    key_id: str = Field(min_length=3, max_length=120, pattern=r"^[A-Za-z0-9._:-]+$")
    nonce_b64: str = Field(min_length=16, max_length=64)
    ciphertext_b64: str = Field(min_length=32, max_length=131072)

    @field_validator("nonce_b64")
    @classmethod
    def validate_nonce(cls, value: str) -> str:
        raw = _decode_base64(value, maximum=32)
        if len(raw) != 12:
            raise ValueError("invalid_nonce")
        return value

    @field_validator("ciphertext_b64")
    @classmethod
    def validate_ciphertext(cls, value: str) -> str:
        raw = _decode_base64(value, maximum=98304)
        # AES-GCM output includes a 16-byte authentication tag.
        if len(raw) < 17:
            raise ValueError("invalid_ciphertext")
        return value


class RemoteRegistrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    idempotency_key: str = Field(min_length=16, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    envelope: EncryptedRegistrationEnvelope


class RemoteRegistrationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    registration_ref: str
    status: str


class RegistrationRepository(Protocol):
    def create_or_get_encrypted(self, *, idempotency_key: str,
                                envelope: dict) -> str: ...


class AbuseGuard(Protocol):
    def allow(self, client_key: str) -> bool: ...


def _decode_base64(value: str, *, maximum: int) -> bytes:
    try:
        decoded = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("invalid_base64")
    if len(decoded) > maximum:
        raise ValueError("encoded_value_too_large")
    return decoded


def create_remote_registration_router(
    *, repository: RegistrationRepository, abuse_guard: AbuseGuard
) -> APIRouter:
    """Build an unmounted router with server-owned persistence and throttling."""
    router = APIRouter(prefix="/v1/remote-registrations", tags=["remote-registration"])

    @router.post("", response_model=RemoteRegistrationResponse, status_code=202)
    def submit(payload: RemoteRegistrationRequest, request: Request):
        client_host = request.client.host if request.client else "unknown"
        try:
            allowed = abuse_guard.allow(client_host)
        except Exception:
            raise HTTPException(status_code=503, detail="registration_temporarily_unavailable")
        if not allowed:
            raise HTTPException(status_code=429, detail="registration_rate_limited")

        try:
            registration_ref = repository.create_or_get_encrypted(
                idempotency_key=payload.idempotency_key,
                envelope=payload.envelope.model_dump(),
            )
        except Exception:
            # Never return database, key-management, or payload details.
            raise HTTPException(status_code=503, detail="registration_temporarily_unavailable")

        if not isinstance(registration_ref, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{8,120}", registration_ref
        ):
            raise HTTPException(status_code=503, detail="registration_temporarily_unavailable")
        return RemoteRegistrationResponse(
            registration_ref=registration_ref, status="received"
        )

    return router
