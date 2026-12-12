import hmac

from fastapi import FastAPI, Header, HTTPException

from .bridge import execute_triage_and_notify
from .config import Settings
from .contracts import (
    IntegrationTriageRequest,
    IntegrationTriageResult,
    TaskRequest,
    TaskResult,
    QueueEnqueueRequest,
    QueueEnqueueResult,
)
from .crew_runtime import run_crewai, run_mock
from .postgres_ai_task_queue_connection import make_queue_connection_factory
from .postgres_ai_task_queue_producer import PostgresAITaskQueueProducer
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
            "queue_ingress_enabled": configured.queue_ingress_enabled,
            "gateway_execution_configured": bool(
                getattr(application.state, "gateway_execution_configured", False)
            ),
        }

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

    @application.post("/v1/internal/ai-tasks", response_model=QueueEnqueueResult, status_code=202)
    def enqueue_internal_ai_task(
        request: QueueEnqueueRequest,
        authorization: str | None = Header(default=None),
    ):
        if (
            not configured.queue_ingress_enabled
            or not configured.queue_ingress_token
            or not configured.queue_producer_dsn
        ):
            raise HTTPException(status_code=503, detail="Internal queue ingress is not configured")
        expected = f"Bearer {configured.queue_ingress_token}"
        if not authorization or not hmac.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="Unauthorized")
        try:
            factory = make_queue_connection_factory(
                configured.queue_producer_dsn,
                role="jusoor_ai_task_producer",
                application_name="jusoor-ai-api",
            )
            producer = PostgresAITaskQueueProducer(factory)
            result = producer.enqueue(
                request.task_type, request.idempotency_key,
                request.payload.model_dump(), max_attempts=request.max_attempts,
            )
            return QueueEnqueueResult(task_id=result.task_id, status=result.status, created=result.created)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Queue task contract rejected") from exc
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Internal queue is unavailable") from exc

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
