"""Fail-closed server authorization contracts for a future humanitarian API.

This module is intentionally not mounted on routes and does not parse JWTs.
A production IdentityVerifier adapter must validate signature, issuer, audience,
expiry/not-before, token type, and revocation before returning claims.
Never construct a Principal from request-body, query, or browser role/tenant data.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Mapping, Protocol

from .humanitarian_governance import Action, Role, allowed_actions


class IdentityVerifier(Protocol):
    """Trusted adapter contract; returned claims must already be fully verified."""

    def verify_bearer_token(self, token: str) -> Mapping[str, object]:
        """Verify signature, issuer, audience, exp/nbf, token type and revocation."""


@dataclass(frozen=True, slots=True)
class Principal:
    subject: str
    tenant_id: str
    role: Role


class DenialCode(str, Enum):
    INVALID_PRINCIPAL = "invalid_principal"
    UNKNOWN_ACTION = "unknown_action"
    MISSING_RESOURCE_SCOPE = "missing_resource_scope"
    TENANT_MISMATCH = "tenant_mismatch"
    ACTION_NOT_PERMITTED = "action_not_permitted"


@dataclass(frozen=True, slots=True)
class AuthorizationDecision:
    allowed: bool
    code: str


def resolve_principal(
    bearer_token: str | None,
    verifier: IdentityVerifier,
) -> Principal | None:
    """Resolve identity only from trusted verifier output; fail closed."""
    if not isinstance(bearer_token, str) or not bearer_token.strip():
        return None
    try:
        claims = verifier.verify_bearer_token(bearer_token)
    except Exception:
        # Do not leak verifier details or token contents to callers/logs.
        return None
    if not isinstance(claims, Mapping):
        return None

    subject = claims.get("sub")
    tenant_id = claims.get("tenant_id")
    raw_role = claims.get("role")
    if not all(
        isinstance(value, str) and value.strip()
        for value in (subject, tenant_id, raw_role)
    ):
        return None
    try:
        role = Role(raw_role)
    except ValueError:
        return None
    return Principal(subject=subject, tenant_id=tenant_id, role=role)


def authorize_case_action(
    principal: Principal | None,
    *,
    action: Action,
    resource_tenant_id: str | None,
) -> AuthorizationDecision:
    """Enforce role permission and object-level tenant scope; deny by default."""
    if principal is None:
        return AuthorizationDecision(False, DenialCode.INVALID_PRINCIPAL.value)
    if not isinstance(action, Action):
        return AuthorizationDecision(False, DenialCode.UNKNOWN_ACTION.value)
    if not isinstance(resource_tenant_id, str) or not resource_tenant_id.strip():
        return AuthorizationDecision(False, DenialCode.MISSING_RESOURCE_SCOPE.value)
    if principal.tenant_id != resource_tenant_id:
        return AuthorizationDecision(False, DenialCode.TENANT_MISMATCH.value)
    if action not in allowed_actions(principal.role):
        return AuthorizationDecision(False, DenialCode.ACTION_NOT_PERMITTED.value)
    return AuthorizationDecision(True, "allowed")
