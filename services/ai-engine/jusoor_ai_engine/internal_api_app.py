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
