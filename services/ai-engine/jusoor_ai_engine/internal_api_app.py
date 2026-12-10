"""Explicit composition root for the isolated Jusoor internal API.

This module does not load settings, secrets, database connections, or network
clients. The host must construct trusted routers with server-side adapters and
mount the resulting app only behind private ingress and deployment controls.
"""
from __future__ import annotations

from collections.abc import Sequence

from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute


def create_internal_api_app(*, routers: Sequence[APIRouter]) -> FastAPI:
    """Compose explicitly supplied internal routers; never creates dependencies.

    Every route must be under /internal/. This prevents accidentally mounting a
    supplied public or root router through this internal-only application.
    """
    if not isinstance(routers, (list, tuple)) or not routers:
        raise ValueError("at least one explicitly configured internal router is required")

    for router in routers:
        if not isinstance(router, APIRouter):
            raise TypeError("all routers must be FastAPI APIRouter instances")
        if not router.routes:
            raise ValueError("empty routers are not accepted")
        for route in router.routes:
            if not isinstance(route, APIRoute):
                raise ValueError("mounted sub-applications and non-API routes are not accepted")
            segments = route.path.split("/")
            if (
                not route.path.startswith("/internal/")
                or any(segment in {".", ".."} for segment in segments)
            ):
                raise ValueError("all mounted routes must be safely contained under /internal/")

    app = FastAPI(
        title="Jusoor Internal API",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        # Liveness only; does not imply database, provider, or dependency health.
        return {"status": "ok"}

    for router in routers:
        app.include_router(router)

    return app


def create_jusoor_internal_api_app(
    *,
    token_verifier,
    memberships,
    approval_service,
    status_repository,
) -> FastAPI:
    """Compose approval and requester-scoped status APIs from trusted adapters.

    All dependencies are mandatory and supplied by the private host process.
    This factory deliberately does not create database connections, load keys,
    mount channel ingress, or configure public network exposure.
    """
    required = {
        "token_verifier.verify": getattr(token_verifier, "verify", None),
        "memberships.list_for_subject": getattr(memberships, "list_for_subject", None),
        "approval_service.request": getattr(approval_service, "request", None),
        "approval_service.approve": getattr(approval_service, "approve", None),
        "approval_service.reject": getattr(approval_service, "reject", None),
        "status_repository.get_for_requester": getattr(
            status_repository, "get_for_requester", None
        ),
    }
    missing = [name for name, method in required.items() if not callable(method)]
    if missing:
        raise ValueError("required trusted adapters are missing or invalid")

    from .approval_api import create_approval_router
    from .execution_status_api import create_execution_status_router

    return create_internal_api_app(
        routers=[
            create_approval_router(
                token_verifier=token_verifier,
                memberships=memberships,
                approval_service=approval_service,
            ),
            create_execution_status_router(
                token_verifier=token_verifier,
                memberships=memberships,
                status_repository=status_repository,
            ),
        ]
    )
