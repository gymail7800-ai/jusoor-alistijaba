import hmac
from fastapi import FastAPI, Header, HTTPException
from .config import Settings
from .contracts import TaskRequest, TaskResult, IntegrationTriageRequest, IntegrationTriageResult
from .bridge import execute_triage_and_notify
from .crew_runtime import run_mock, run_crewai

app = FastAPI(
    title="Jusoor AI Engine",
    version="0.2.0",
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
        # No trusted data-classification adapter is mounted in this service yet.
        "live_execution_available": False,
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
        return execute_triage_and_notify(request, mode=settings.mode, settings=settings)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        # Do not expose provider internals, prompts, or raw request context.
        raise HTTPException(status_code=502, detail="Integration bridge execution failed") from exc
