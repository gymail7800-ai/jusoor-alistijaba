"""Fail-closed membership and channel-binding lifecycle service.

This is an application service over an injected repository contract. It contains
no database connection, HTTP route, secret loading, or production write adapter.
Repository implementations MUST make each state change and its metadata-only
audit event atomic in one transaction.
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone
from typing import Callable, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from .authorization_policy import Role, can_perform
from .identity_resolver import VerifiedIdentity

MembershipStatus = Literal["invited", "active", "suspended", "revoked"]
BindingStatus = Literal["pending", "active", "revoked"]
Platform = Literal["telegram", "web", "http_bot"]
LifecycleAction = Literal[
    "membership_invited",
    "membership_activated",
    "membership_suspended",
    "membership_revoked",
    "channel_binding_requested",
    "channel_binding_activated",
    "channel_binding_revoked",
]
ReasonCode = Literal[
    "access_review",
    "user_request",
    "role_change",
    "security_concern",
    "administrative_cleanup",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class MembershipLifecycleRecord(StrictModel):
    membership_ref: str = Field(min_length=3, max_length=120)
    organization_ref: str = Field(min_length=3, max_length=120)
    subject_ref: str = Field(min_length=3, max_length=120)
    role: Role
    status: MembershipStatus
    created_by: str = Field(min_length=3, max_length=120)
    approved_by: str | None = None
    approved_at: datetime | None = None


class ChannelBindingLifecycleRecord(StrictModel):
    binding_ref: str = Field(min_length=3, max_length=120)
    organization_ref: str = Field(min_length=3, max_length=120)
    subject_ref: str = Field(min_length=3, max_length=120)
    platform: Platform
    bot_ref: str = Field(min_length=3, max_length=120)
    actor_ref_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: BindingStatus
    activated_by: str | None = None
    activated_at: datetime | None = None


class LifecycleAuditEvent(StrictModel):
    event_ref: str = Field(min_length=3, max_length=120)
    action: LifecycleAction
    organization_ref: str = Field(min_length=3, max_length=120)
    actor_ref: str = Field(min_length=3, max_length=120)
    target_ref: str = Field(min_length=3, max_length=120)
    resource_ref: str = Field(min_length=3, max_length=120)
    occurred_at: datetime
    reason_code: ReasonCode | None = None


class ActorHasher(Protocol):
    def digest(self, platform: str, bot_ref: str, actor_ref: str) -> str: ...


class ChannelProofVerifier(Protocol):
    def verify(
        self, platform: str, bot_ref: str, actor_ref: str, proof_token: str
    ) -> bool: ...


class IdentityLifecycleRepository(Protocol):
    """Trusted server-side adapter; each mutation + audit event is one transaction."""

    def create_invited_membership(
        self, organization_ref: str, subject_ref: str, role: Role,
        created_by: str, event: LifecycleAuditEvent,
    ) -> MembershipLifecycleRecord: ...

    def get_membership(self, membership_ref: str) -> MembershipLifecycleRecord | None: ...

    def activate_membership(
        self, membership_ref: str, approved_by: str, approved_at: datetime,
        event: LifecycleAuditEvent,
    ) -> MembershipLifecycleRecord: ...

    def transition_membership(
        self, membership_ref: str, new_status: Literal["suspended", "revoked"],
        event: LifecycleAuditEvent,
    ) -> MembershipLifecycleRecord: ...

    def create_pending_binding(
        self, organization_ref: str, subject_ref: str, platform: Platform,
        bot_ref: str, actor_ref_hash: str, event: LifecycleAuditEvent,
    ) -> ChannelBindingLifecycleRecord: ...

    def get_binding(self, binding_ref: str) -> ChannelBindingLifecycleRecord | None: ...

    def activate_binding(
        self, binding_ref: str, activated_by: str, activated_at: datetime,
        event: LifecycleAuditEvent,
    ) -> ChannelBindingLifecycleRecord: ...

    def revoke_binding(
        self, binding_ref: str, event: LifecycleAuditEvent,
    ) -> ChannelBindingLifecycleRecord: ...


class LifecycleError(ValueError):
    """Safe domain error; never includes tokens, raw actor IDs, or backend details."""


class HmacActorHasher:
    """HMAC-SHA256 pseudonymization; the key must be injected from server secrets."""

    def __init__(self, secret: bytes) -> None:
        if not isinstance(secret, bytes) or len(secret) < 32:
            raise ValueError("actor hashing key must contain at least 32 bytes")
        self._secret = secret

    def digest(self, platform: str, bot_ref: str, actor_ref: str) -> str:
        if not all(isinstance(v, str) and v.strip() for v in (
            platform, bot_ref, actor_ref
        )):
            raise LifecycleError("invalid channel identity")
        canonical = f"{platform}:{bot_ref}:{actor_ref}".encode("utf-8")
        return hmac.new(self._secret, canonical, hashlib.sha256).hexdigest()


Clock = Callable[[], datetime]


class IdentityLifecycleService:
    def __init__(
        self,
        repository: IdentityLifecycleRepository,
        actor_hasher: ActorHasher,
        proof_verifier: ChannelProofVerifier,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._repository = repository
        self._actor_hasher = actor_hasher
        self._proof_verifier = proof_verifier
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def invite_member(
        self, actor: VerifiedIdentity, organization_ref: str,
        subject_ref: str, role: Role,
    ) -> MembershipLifecycleRecord:
        self._require_admin(actor, organization_ref)
        if subject_ref == actor.subject_ref:
            raise LifecycleError("self invitation is not allowed")
        if role == "system_admin":
            raise LifecycleError("system administrator assignment requires a separate bootstrap process")
        now = self._now()
        event = self._event(
            "membership_invited", organization_ref, actor.subject_ref,
            subject_ref, "pending-membership", now,
        )
        return self._repository.create_invited_membership(
            organization_ref, subject_ref, role, actor.subject_ref, event
        )

    def approve_membership(
        self, actor: VerifiedIdentity, membership_ref: str,
    ) -> MembershipLifecycleRecord:
        record = self._membership_for_admin(actor, membership_ref)
        if record.status != "invited":
            raise LifecycleError("only invited memberships can be activated")
        if record.subject_ref == actor.subject_ref:
            raise LifecycleError("self approval is not allowed")
        now = self._now()
        event = self._event(
            "membership_activated", record.organization_ref, actor.subject_ref,
            record.subject_ref, record.membership_ref, now,
        )
        return self._repository.activate_membership(
            record.membership_ref, actor.subject_ref, now, event
        )

    def suspend_membership(
        self, actor: VerifiedIdentity, membership_ref: str,
        reason_code: ReasonCode,
    ) -> MembershipLifecycleRecord:
        record = self._membership_for_admin(actor, membership_ref)
        if record.status != "active":
            raise LifecycleError("only active memberships can be suspended")
        if record.subject_ref == actor.subject_ref:
            raise LifecycleError("self suspension through administration is not allowed")
        event = self._event(
            "membership_suspended", record.organization_ref, actor.subject_ref,
            record.subject_ref, record.membership_ref, self._now(), reason_code,
        )
        return self._repository.transition_membership(
            record.membership_ref, "suspended", event
        )

    def revoke_membership(
        self, actor: VerifiedIdentity, membership_ref: str,
        reason_code: ReasonCode,
    ) -> MembershipLifecycleRecord:
        record = self._membership_for_admin(actor, membership_ref)
        if record.status == "revoked":
            raise LifecycleError("membership is already revoked")
        if record.subject_ref == actor.subject_ref:
            raise LifecycleError("self revocation through administration is not allowed")
        event = self._event(
            "membership_revoked", record.organization_ref, actor.subject_ref,
            record.subject_ref, record.membership_ref, self._now(), reason_code,
        )
        return self._repository.transition_membership(
            record.membership_ref, "revoked", event
        )

    def request_channel_binding(
        self, actor: VerifiedIdentity, platform: Platform,
        bot_ref: str, actor_ref: str,
    ) -> ChannelBindingLifecycleRecord:
        self._require_active_identity(actor)
        digest = self._actor_hasher.digest(platform, bot_ref, actor_ref)
        now = self._now()
        event = self._event(
            "channel_binding_requested", actor.organization_ref,
            actor.subject_ref, actor.subject_ref, "pending-channel-binding", now,
        )
        # Raw actor_ref is never passed to the repository or audit event.
        return self._repository.create_pending_binding(
            actor.organization_ref, actor.subject_ref, platform, bot_ref,
            digest, event,
        )

    def confirm_channel_binding(
        self, actor: VerifiedIdentity, binding_ref: str,
        actor_ref: str, proof_token: str,
    ) -> ChannelBindingLifecycleRecord:
        record = self._binding_for_actor_or_admin(actor, binding_ref)
        if record.status != "pending":
            raise LifecycleError("only pending channel bindings can be activated")
        digest = self._actor_hasher.digest(
            record.platform, record.bot_ref, actor_ref
        )
        if not hmac.compare_digest(digest, record.actor_ref_hash):
            raise LifecycleError("channel ownership proof failed")
        try:
            verified = self._proof_verifier.verify(
                record.platform, record.bot_ref, actor_ref, proof_token
            )
        except Exception:
            verified = False
        if verified is not True:
            raise LifecycleError("channel ownership proof failed")
        now = self._now()
        event = self._event(
            "channel_binding_activated", record.organization_ref,
            actor.subject_ref, record.subject_ref, record.binding_ref, now,
        )
        return self._repository.activate_binding(
            record.binding_ref, actor.subject_ref, now, event
        )

    def revoke_channel_binding(
        self, actor: VerifiedIdentity, binding_ref: str,
    ) -> ChannelBindingLifecycleRecord:
        record = self._binding_for_actor_or_admin(actor, binding_ref)
        if record.status == "revoked":
            raise LifecycleError("channel binding is already revoked")
        event = self._event(
            "channel_binding_revoked", record.organization_ref,
            actor.subject_ref, record.subject_ref, record.binding_ref, self._now(),
        )
        return self._repository.revoke_binding(record.binding_ref, event)

    def _require_active_identity(self, actor: VerifiedIdentity) -> None:
        if actor.membership_active is not True or actor.channel_binding_verified is not True:
            raise LifecycleError("verified active identity required")

    def _require_admin(self, actor: VerifiedIdentity, organization_ref: str) -> None:
        self._require_active_identity(actor)
        if actor.organization_ref != organization_ref:
            raise LifecycleError("organization scope mismatch")
        if not can_perform(actor.role, "manage_members"):
            raise LifecycleError("membership administration is not permitted")

    def _membership_for_admin(
        self, actor: VerifiedIdentity, membership_ref: str
    ) -> MembershipLifecycleRecord:
        self._require_active_identity(actor)
        record = self._repository.get_membership(membership_ref)
        if record is None:
            raise LifecycleError("membership not found")
        self._require_admin(actor, record.organization_ref)
        return record

    def _binding_for_actor_or_admin(
        self, actor: VerifiedIdentity, binding_ref: str
    ) -> ChannelBindingLifecycleRecord:
        self._require_active_identity(actor)
        record = self._repository.get_binding(binding_ref)
        if record is None:
            raise LifecycleError("channel binding not found")
        if actor.organization_ref != record.organization_ref:
            raise LifecycleError("organization scope mismatch")
        if actor.subject_ref != record.subject_ref and not can_perform(
            actor.role, "manage_members"
        ):
            raise LifecycleError("channel binding administration is not permitted")
        return record

    def _now(self) -> datetime:
        value = self._clock()
        if value.tzinfo is None or value.utcoffset() is None:
            raise LifecycleError("clock must return timezone-aware datetime")
        return value

    @staticmethod
    def _event(
        action: LifecycleAction, organization_ref: str, actor_ref: str,
        target_ref: str, resource_ref: str, occurred_at: datetime,
        reason_code: ReasonCode | None = None,
    ) -> LifecycleAuditEvent:
        return LifecycleAuditEvent(
            event_ref=f"evt-{uuid4().hex}",
            action=action,
            organization_ref=organization_ref,
            actor_ref=actor_ref,
            target_ref=target_ref,
            resource_ref=resource_ref,
            occurred_at=occurred_at,
            reason_code=reason_code,
        )
