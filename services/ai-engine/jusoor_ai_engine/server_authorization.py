"""Fail-closed server authorization contracts for the humanitarian API.

JWT verification establishes identity only. Role and tenant membership must be
resolved from a trusted server-side directory/database, never from client input
or mutable JWT metadata. This module is not mounted on live routes.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Mapping, Protocol
from uuid import UUID

from .humanitarian_governance import Action, Role, allowed_actions


class IdentityVerifier(Protocol):
    """Trusted JWT verifier; returned claims must already be cryptographically verified."""

    def verify_bearer_token(self, token: str) -> Mapping[str, object]: ...


@dataclass(frozen=True, slots=True)
class Membership:
    """Active server-side membership record; role and tenant are not token claims."""

    tenant_id: str
    role: Role
    active: bool = True


class MembershipDirectory(Protocol):
    """Server-side directory backed by an authoritative membership store."""

    def get_active_membership(self, subject: str) -> Membership | None: ...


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
    directory: MembershipDirectory,
) -> Principal | None:
    """Verify token, then load active role/tenant membership from trusted storage."""
    if not isinstance(bearer_token, str) or not bearer_token.strip():
        return None
    try:
        claims = verifier.verify_bearer_token(bearer_token)
        if not isinstance(claims, Mapping):
            return None
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject.strip():
            return None
        # Supabase Auth subjects are UUIDs. Reject malformed identities before lookup.
        UUID(subject)
        membership = directory.get_active_membership(subject)
        if membership is None or not membership.active:
            return None
        if (
            not isinstance(membership.tenant_id, str)
            or not membership.tenant_id.strip()
            or not isinstance(membership.role, Role)
        ):
            return None
        return Principal(subject, membership.tenant_id, membership.role)
    except Exception:
        # Fail closed; never expose verifier/directory errors or credential contents.
        return None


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
