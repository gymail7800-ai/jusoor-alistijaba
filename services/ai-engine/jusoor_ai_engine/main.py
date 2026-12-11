import hmac

from fastapi import FastAPI, Header, HTTPException

from .bridge import execute_triage_and_notify
from .config import Settings
from .contracts import (
    IntegrationTriageRequest,
    IntegrationTriageResult,
    TaskRequest,
    TaskResult,
)
from .crew_runtime import run_crewai, run_mock
from .digital_company import CompanyPlanRequest, CompanyPlanResult, build_company_plan
from .humanitarian_demo import get_demo_case, get_demo_overview
from .gateway_bootstrap import (
    GatewayRuntimeDependencies,
    load_gateway_runtime,
    mount_gateway_runtime,
)


settings = Settings.from_env()


def create_app(
    app_settings: Settings | None = None,
    *,
    gateway_runtime: GatewayRuntimeDependencies | None = None,
) -> FastAPI:
    """Build the AI Engine API and optionally mount trusted gateway ingress.

    The gateway is disabled by default. When enabled, the deployment must supply
    an explicit runtime factory or a fully constructed dependency bundle.
    """
    configured = app_settings or settings
    application = FastAPI(
        title="Jusoor AI Engine",
        version="0.3.0",
        description="Approval-gated AI analysis and trusted gateway ingress.",
    )

    @application.get("/")
    @application.get("/health")
    def health():
        return {
            "service": "jusoor-ai-engine",
            "enabled": configured.enabled,
            "mode": configured.mode,
            "live_execution_available": False,
            "gateway_execution_configured": bool(
                getattr(application.state, "gateway_execution_configured", False)
            ),
        }

    @application.post("/v1/company/plan", response_model=CompanyPlanResult)
    def plan_digital_company(
        request: CompanyPlanRequest,
        authorization: str | None = Header(default=None),
    ):
        """Create a deterministic advisory plan; never executes department tasks."""
        if not configured.api_token:
            raise HTTPException(
                status_code=503,
                detail="Task API is not configured with a private token",
            )
        expected = f"Bearer {configured.api_token}"
        if not authorization or not hmac.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="Unauthorized")
        if not configured.enabled:
            raise HTTPException(status_code=423, detail="AI engine is disabled")
        if configured.mode != "mock":
            raise HTTPException(
                status_code=409,
                detail="Digital company planner is restricted to deterministic mock mode",
            )
        return build_company_plan(request)

    @application.get("/v1/humanitarian/demo/overview")
    def humanitarian_demo_overview(
        authorization: str | None = Header(default=None),
    ):
        """Read-only dashboard backed exclusively by fictional in-memory fixtures."""
        if not configured.api_token:
            raise HTTPException(status_code=503, detail="Task API is not configured with a private token")
        expected = f"Bearer {configured.api_token}"
        if not authorization or not hmac.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="Unauthorized")
        if not configured.enabled:
            raise HTTPException(status_code=423, detail="AI engine is disabled")
        if configured.mode != "mock":
            raise HTTPException(status_code=409, detail="Humanitarian demo is restricted to deterministic mock mode")
        return get_demo_overview()

    @application.get("/v1/humanitarian/demo/cases/{case_id}")
    def humanitarian_demo_case(
        case_id: str,
        authorization: str | None = Header(default=None),
    ):
        """Look up one of the fixed synthetic cases; no user-submitted case data."""
        if not configured.api_token:
            raise HTTPException(status_code=503, detail="Task API is not configured with a private token")
        expected = f"Bearer {configured.api_token}"
        if not authorization or not hmac.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="Unauthorized")
        if not configured.enabled:
            raise HTTPException(status_code=423, detail="AI engine is disabled")
        if configured.mode != "mock":
            raise HTTPException(status_code=409, detail="Humanitarian demo is restricted to deterministic mock mode")
        result = get_demo_case(case_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Synthetic demo case not found")
        return result

    @application.post("/v1/tasks", response_model=TaskResult)
    def create_task(
        request: TaskRequest,
        authorization: str | None = Header(default=None),
    ):
        if not configured.api_token:
            raise HTTPException(
                status_code=503,
                detail="Task API is not configured with a private token",
            )
        expected = f"Bearer {configured.api_token}"
        if not authorization or not hmac.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="Unauthorized")
        if not configured.enabled:
            raise HTTPException(status_code=423, detail="AI engine is disabled")
        try:
            if configured.mode == "mock":
                return run_mock(request)
            return run_crewai(request, configured)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=502, detail="Agent execution failed"
            ) from exc

    @application.post(
        "/v1/integrate/triage-and-notify",
        response_model=IntegrationTriageResult,
    )
    def integrate_triage_and_notify(
        request: IntegrationTriageRequest,
        authorization: str | None = Header(default=None),
    ):
        if not configured.api_token:
            raise HTTPException(
                status_code=503,
                detail="Task API is not configured with a private token",
            )
        expected = f"Bearer {configured.api_token}"
        if not authorization or not hmac.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="Unauthorized")
        if not configured.enabled:
            raise HTTPException(status_code=423, detail="AI engine is disabled")
        try:
            return execute_triage_and_notify(request, mode=configured.mode)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=502, detail="Integration bridge execution failed"
            ) from exc

    if configured.gateway_enabled:
        runtime = gateway_runtime
        if runtime is None:
            runtime = load_gateway_runtime(
                configured.gateway_runtime_factory,
                configured,
            )
        mount_gateway_runtime(application, runtime)
        application.state.gateway_execution_configured = True
    else:
        if gateway_runtime is not None:
            raise ValueError(
                "gateway_runtime cannot be supplied while gateway_enabled is false"
            )
        application.state.gateway_execution_configured = False

    return application


app = create_app(settings)
