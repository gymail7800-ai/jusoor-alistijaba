from fastapi import FastAPI, Header, HTTPException
from .config import Settings
from .contracts import TaskRequest, TaskResult
from .crew_runtime import run_mock, run_crewai

app = FastAPI(
    title="Jusoor AI Engine",
    version="0.1.0",
    description="Isolated, approval-gated multi-agent analysis service.",
)
settings = Settings.from_env()


@app.get("/health")
def health():
    return {
        "service": "jusoor-ai-engine",
        "enabled": settings.enabled,
        "mode": settings.mode,
        "live_execution_available": bool(settings.enabled and settings.mode == "crewai"),
    }


@app.post("/v1/tasks", response_model=TaskResult)
def create_task(request: TaskRequest, authorization: str | None = Header(default=None)):
    if not settings.api_token:
        raise HTTPException(status_code=503, detail="Task API is not configured with a private token")
    if authorization != f"Bearer {settings.api_token}":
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
