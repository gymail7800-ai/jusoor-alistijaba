from fastapi import APIRouter
from fastapi.testclient import TestClient
import pytest

from jusoor_ai_engine.internal_api_app import create_internal_api_app


def test_composes_only_explicit_internal_routers_and_disables_schema_routes():
    internal = APIRouter(prefix="/internal/example")

    @internal.get("/status")
    def status():
        return {"status": "synthetic"}

    app = create_internal_api_app(routers=[internal])
    client = TestClient(app)

    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/internal/example/status").json() == {"status": "synthetic"}
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/docs").status_code == 404


def test_requires_explicit_nonempty_router_collection():
    with pytest.raises(ValueError):
        create_internal_api_app(routers=[])
    with pytest.raises(ValueError):
        create_internal_api_app(routers=())


def test_rejects_non_internal_routes_before_app_creation():
    public = APIRouter()

    @public.get("/public")
    def public_route():
        return {"ok": True}

    with pytest.raises(ValueError, match="under /internal/"):
        create_internal_api_app(routers=[public])


def test_rejects_mixed_internal_and_public_routes():
    mixed = APIRouter(prefix="/internal/example")

    @mixed.get("/safe")
    def safe():
        return {"ok": True}

    @mixed.get("/../public")
    def unsafe():
        return {"ok": False}

    with pytest.raises(ValueError, match="under /internal/"):
        create_internal_api_app(routers=[mixed])


def test_health_endpoint_is_liveness_only_and_has_no_dependency_claims():
    router = APIRouter(prefix="/internal/empty")

    @router.get("/ping")
    def ping():
        return {"ok": True}

    response = TestClient(create_internal_api_app(routers=[router])).get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert set(response.json()) == {"status"}
