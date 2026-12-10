"""Explicit, fail-closed composition of the Jusoor private server runtime.

This module never reads environment variables, loads secrets, opens connections,
starts a server, or mounts routes automatically. The host must inject one
role-bound connection factory per database capability, private HMAC keys, and
trusted channel/provider adapters. Every database connection is checked with
current_user before it reaches a repository.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from .approval_workflow import HumanApprovalService
from .execution_authorization import PostgresExecutionAuthorizationGuard
from .execution_outbox import PostgresExecutionOutboxWorker
from .execution_status_repository import PostgresExecutionStatusRepository
from .gateway_identity_runtime import GatewayIdentityRuntime
from .identity_lifecycle import HmacActorHasher, IdentityLifecycleService
from .postgres_approval_repository import HmacApprovalDigest, PostgresApprovalRepository
from .postgres_identity_lifecycle_repository import PostgresIdentityLifecycleRepository
from .postgres_identity_repository import PostgresIdentityRepository
from .supabase_jwt import SupabaseJWTVerifier
from .supabase_jwks_provider import SupabaseJWKSProvider


ROLE_BY_FACTORY = {
    "identity_reader": "jusoor_identity_reader",
    "identity_writer": "jusoor_identity_writer",
    "approval_service": "jusoor_approval_service",
    "execution_authorizer": "jusoor_execution_authorizer",
    "execution_worker": "jusoor_execution_worker",
    "execution_reader": "jusoor_execution_reader",
}


class RoleBoundConnectionFactory:
    """Reject a connection unless PostgreSQL confirms its effective role."""

    def __init__(self, factory: Callable[[], Any], expected_role: str) -> None:
        if not callable(factory):
            raise TypeError("database connection factory must be callable")
        if expected_role not in ROLE_BY_FACTORY.values():
            raise ValueError("unsupported database role")
        self._factory = factory
        self.expected_role = expected_role

    def __call__(self) -> Any:
        connection = self._factory()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_user")
                row = cursor.fetchone()
            if not row or row[0] != self.expected_role:
                raise RuntimeError("database connection role mismatch")
            return connection
        except Exception:
            close = getattr(connection, "close", None)
            if callable(close):
                close()
            raise


@dataclass(frozen=True)
class JusoorServerRuntime:
    """Constructed services; no listener or router is started by this object."""

    identity: GatewayIdentityRuntime
    memberships: PostgresIdentityRepository
    lifecycle: IdentityLifecycleService
    approvals: HumanApprovalService
    execution_authorizer: PostgresExecutionAuthorizationGuard
    execution_worker: PostgresExecutionOutboxWorker
    execution_status: PostgresExecutionStatusRepository
    token_verifier: SupabaseJWTVerifier

    def process_one_authorized(
        self, handler, *, now: datetime, lease_seconds: int = 60,
    ) -> str:
        """Process one outbox item with the runtime's mandatory fresh guard.

        The caller cannot replace or omit the authorization callback through
        this convenience method. The handler must still enforce provider-side
        idempotency at the external effect boundary.
        """
        return self.execution_worker.process_one(
            handler,
            authorize=self.execution_authorizer,
            now=now,
            lease_seconds=lease_seconds,
        )

    def create_internal_api_app(self):
        """Explicit opt-in: construct the private approval/status ASGI app.

        Returning the app does not start a listener or expose it publicly. The
        deployment host remains responsible for private ingress and mounting.
        """
        from .internal_api_app import create_jusoor_internal_api_app

        return create_jusoor_internal_api_app(
            token_verifier=self.token_verifier,
            memberships=self.memberships,
            approval_service=self.approvals,
            status_repository=self.execution_status,
        )


def build_jusoor_server_runtime(
    *,
    issuer: str,
    fetch_jwks: Callable[[str], Mapping[str, Any]],
    connection_factories: Mapping[str, Callable[[], Any]],
    actor_hash_secret: bytes,
    approval_digest_secret: bytes,
    channel_proof_verifier: Any,
    record_access: Callable[[Any], bool],
    clock: Callable[[], datetime] | None = None,
    audience: str = "authenticated",
    jwks_cache_ttl_seconds: int = 600,
) -> JusoorServerRuntime:
    """Assemble server components without connecting, starting, or mounting.

    Required factories are separate capabilities and must return connections
    whose effective PostgreSQL current_user is the matching NOLOGIN role.
    The connector itself is responsible for secure transport, credential
    retrieval, and any approved SET ROLE operation.
    """
    parsed = urlsplit(issuer) if isinstance(issuer, str) else None
    if (
        parsed is None
        or parsed.scheme != "https"
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path.rstrip("/") != "/auth/v1"
    ):
        raise ValueError("issuer must be an HTTPS Supabase Auth issuer")
    if not callable(fetch_jwks):
        raise TypeError("a hardened JWKS fetcher must be injected")
    if not isinstance(connection_factories, Mapping) or set(connection_factories) != set(ROLE_BY_FACTORY):
        raise ValueError("all six distinct database capability factories are required")
    factories = list(connection_factories.values())
    if any(not callable(factory) for factory in factories):
        raise TypeError("every database capability factory must be callable")
    if len({id(factory) for factory in factories}) != len(factories):
        raise ValueError("database capability factories must be distinct")
    if not callable(getattr(channel_proof_verifier, "verify", None)):
        raise TypeError("a trusted channel proof verifier is required")
    if not callable(record_access):
        raise TypeError("a trusted record-access authorization callback is required")
    if clock is not None and not callable(clock):
        raise TypeError("clock must be callable")
    if not 30 <= jwks_cache_ttl_seconds <= 600:
        raise ValueError("JWKS cache TTL must be between 30 and 600 seconds")

    bound = {
        key: RoleBoundConnectionFactory(connection_factories[key], role)
        for key, role in ROLE_BY_FACTORY.items()
    }
    now = clock or (lambda: datetime.now(timezone.utc))
    actor_hasher = HmacActorHasher(actor_hash_secret)
    token_verifier = SupabaseJWTVerifier(
        jwks_provider=SupabaseJWKSProvider(
            issuer=issuer,
            fetch_json=fetch_jwks,
            ttl_seconds=jwks_cache_ttl_seconds,
        ),
        issuer=issuer,
        audience=audience,
    )

    memberships = PostgresIdentityRepository(bound["identity_reader"])
    identity = GatewayIdentityRuntime(
        token_verifier=token_verifier,
        memberships=memberships,
        bindings=memberships,
        actor_hasher=actor_hasher,
    )
    lifecycle = IdentityLifecycleService(
        PostgresIdentityLifecycleRepository(bound["identity_writer"]),
        actor_hasher,
        channel_proof_verifier,
        clock=now,
    )
    approvals = HumanApprovalService(
        PostgresApprovalRepository(bound["approval_service"]),
        HmacApprovalDigest(approval_digest_secret),
        clock=now,
    )
    execution_authorizer = PostgresExecutionAuthorizationGuard(
        bound["execution_authorizer"],
        record_access=record_access,
    )
    execution_worker = PostgresExecutionOutboxWorker(bound["execution_worker"])
    execution_status = PostgresExecutionStatusRepository(bound["execution_reader"])

    return JusoorServerRuntime(
        identity=identity,
        memberships=memberships,
        lifecycle=lifecycle,
        approvals=approvals,
        execution_authorizer=execution_authorizer,
        execution_worker=execution_worker,
        execution_status=execution_status,
        token_verifier=token_verifier,
    )
