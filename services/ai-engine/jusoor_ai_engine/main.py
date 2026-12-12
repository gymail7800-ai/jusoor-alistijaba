import hmac

from fastapi import FastAPI, Header, HTTPException

from .bridge import execute_triage_and_notify
from .config import Settings
from .contracts import (
    IntegrationTriageRequest,
    IntegrationTriageResult,
    QueueEnqueueRequest,
    QueueEnqueueResult,
    TaskRequest,
    TaskResult,
)
from .crew_runtime import run_crewai, run_mock
from .postgres_ai_task_queue_connection import make_queue_connection_factory
from .postgres_ai_task_queue_producer import PostgresAITaskQueueProducer

app = FastAPI(
    title="Jusoor AI Engine",
    version="0.3.0",
    description="Isolated, approval-gated multi-agent analysis service.",
)
settings = Settings.from_env()


@app.get("/health")
def health():
    # Do not reveal whether live credentials or tokens are configured.
    return {
        "service": "jusoor-ai-engine",
        "enabled": settings.enabled,
        "mode": settings.mode,
        "live_execution_available": False,
        "queue_ingress_enabled": settings.queue_ingress_enabled,
    }


@app.post("/v1/tasks", response_model=TaskResult)
def create_task(request: TaskRequest, authorization: str | None = Header(default=None)):
    if not settings.api_token:
        raise HTTPException(status_code=503, detail="Task API is not configured with a private token")
    expected = f"Bearer {settings.api_token}"
    if not authorization or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")
    if not settings.enabled:
        raise HTTPException(status_code=423, detail="AI engine is disabled")
    try:
        if settings.mode == "mock":
            return run_mock(request)
        return run_crewai(request, settings)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        # Do not expose provider internals, prompts, or secrets to callers.
        raise HTTPException(status_code=502, detail="Agent execution failed") from exc


@app.post("/v1/internal/ai-tasks", response_model=QueueEnqueueResult, status_code=202)
def enqueue_internal_ai_task(
    request: QueueEnqueueRequest,
    authorization: str | None = Header(default=None),
):
    if (
        not settings.queue_ingress_enabled
        or not settings.queue_ingress_token
        or not settings.queue_producer_dsn
    ):
        raise HTTPException(status_code=503, detail="Internal queue ingress is not configured")
    expected = f"Bearer {settings.queue_ingress_token}"
    if not authorization or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        factory = make_queue_connection_factory(
            settings.queue_producer_dsn,
            role="jusoor_ai_task_producer",
            application_name="jusoor-ai-api",
        )
        producer = PostgresAITaskQueueProducer(factory)
        result = producer.enqueue(
            request.task_type,
            request.idempotency_key,
            request.payload.model_dump(),
            max_attempts=request.max_attempts,
        )
        return QueueEnqueueResult(
            task_id=result.task_id,
            status=result.status,
            created=result.created,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Queue task contract rejected") from exc
    except Exception as exc:
        # Never expose DSNs, SQL, connection metadata, or payloads.
        raise HTTPException(status_code=503, detail="Internal queue is unavailable") from exc


@app.post("/v1/integrate/triage-and-notify", response_model=IntegrationTriageResult)
def integrate_triage_and_notify(
    request: IntegrationTriageRequest,
    authorization: str | None = Header(default=None),
):
    if not settings.api_token:
        raise HTTPException(status_code=503, detail="Task API is not configured with a private token")
    expected = f"Bearer {settings.api_token}"
    if not authorization or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")
    if not settings.enabled:
        raise HTTPException(status_code=423, detail="AI engine is disabled")
    try:
        return execute_triage_and_notify(request, mode=settings.mode)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Integration bridge execution failed") from exc
