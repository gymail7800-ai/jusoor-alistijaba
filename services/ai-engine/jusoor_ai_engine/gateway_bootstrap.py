"""Fail-closed composition root for authenticated gateway execution.

The deployment host supplies a runtime factory that obtains database connections,
HMAC keys, channel verifiers, and dispatch adapters from its private secret manager.
No secret is loaded from source control and no default dispatcher is provided.
"""
from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from typing import Any, Callable

from fastapi import FastAPI

from .channel_sessions import HmacUpstreamSessionHasher
from .gateway_execution import GatewayExecutionService
from .gateway_execution_api import create_gateway_execution_router
from .identity_lifecycle import HmacActorHasher
from .supabase_auth_middleware import (
    SupabaseWebChannelAdapterMiddleware,
    TokenVerifier,
    TrustedIdentityMiddleware,
    TrustedIdentityResolver,
)


@dataclass(frozen=True, slots=True)
class GatewayRuntimeDependencies:
    """All dependencies required to mount the real, approval-gated gateway."""

    verifier: TokenVerifier
    resolver: TrustedIdentityResolver
    actor_hasher: HmacActorHasher
    session_hasher: HmacUpstreamSessionHasher
    bot_ref: str
    execution_service: GatewayExecutionService


def _require_callable(value: Any, method: str, label: str) -> None:
    if not callable(getattr(value, method, None)):
        raise TypeError(f"{label} must implement {method}()")


def validate_gateway_runtime(runtime: GatewayRuntimeDependencies) -> None:
    if not isinstance(runtime, GatewayRuntimeDependencies):
        raise TypeError("runtime factory must return GatewayRuntimeDependencies")
    _require_callable(runtime.verifier, "verify", "JWT verifier")
    _require_callable(runtime.resolver, "resolve", "identity resolver")
    _require_callable(runtime.actor_hasher, "digest", "actor HMAC hasher")
    _require_callable(runtime.session_hasher, "digest", "session HMAC hasher")
    _require_callable(runtime.execution_service, "execute", "gateway execution service")
    if not isinstance(runtime.bot_ref, str) or not 3 <= len(runtime.bot_ref) <= 120:
        raise ValueError("runtime web bot reference is invalid")


def load_gateway_runtime(factory_path: str, settings: Any) -> GatewayRuntimeDependencies:
    """Load only an explicitly configured, trusted deployment-owned factory.

    factory_path uses module.path:callable. It is executable deployment code,
    not a secret; operators must control who can change this setting.
    """
    if not isinstance(factory_path, str) or factory_path.count(":") != 1:
        raise ValueError("gateway runtime factory must use module.path:callable")
    module_name, attribute = factory_path.split(":", 1)
    if not module_name or not attribute or not all(
        part.isidentifier() for part in module_name.split(".")
    ) or not attribute.isidentifier():
        raise ValueError("gateway runtime factory path is invalid")
    module = import_module(module_name)
    factory: Callable[[Any], GatewayRuntimeDependencies] = getattr(module, attribute, None)
    if not callable(factory):
        raise TypeError("configured gateway runtime factory is not callable")
    runtime = factory(settings)
    validate_gateway_runtime(runtime)
    return runtime


def mount_gateway_runtime(app: FastAPI, runtime: GatewayRuntimeDependencies) -> None:
    """Mount identity/session middleware and the internal execution endpoint.

    Starlette inserts each newly added middleware at the front. Add the identity
    resolver first, then the web adapter so the adapter is outermost and creates
    the verified channel context before the resolver consumes it.
    """
    validate_gateway_runtime(runtime)
    app.add_middleware(
        TrustedIdentityMiddleware,
        verifier=runtime.verifier,
        resolver=runtime.resolver,
    )
    app.add_middleware(
        SupabaseWebChannelAdapterMiddleware,
        verifier=runtime.verifier,
        actor_hasher=runtime.actor_hasher,
        session_hasher=runtime.session_hasher,
        bot_ref=runtime.bot_ref,
    )
    app.include_router(create_gateway_execution_router(runtime.execution_service))
