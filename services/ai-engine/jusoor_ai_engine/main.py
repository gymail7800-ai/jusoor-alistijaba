import hmac
from fastapi import FastAPI, Header, HTTPException
from .config import Settings
from .contracts import TaskRequest, TaskResult, IntegrationTriageRequest, IntegrationTriageResult
from .bridge import execute_triage_and_notify, redact_context, redact_pii
from .crew_runtime import run_mock, run_crewai
from .audit import emit_audit_event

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
        "live_execution_available": bool(
            settings.enabled and settings.mode == "crewai"
            and settings.llm_model and settings.llm_api_key
        ),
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
        # Apply PII minimization before any model provider can receive user input.
        safe_request = request.model_copy(update={
            "objective": redact_pii(request.objective),
            "context": redact_context(request.context),
        })
        if settings.mode == "mock":
            result = run_mock(safe_request)
        else:
            result = run_crewai(safe_request, settings)
        emit_audit_event(
            event="task_completed",
            role=request.role,
            mode=settings.mode,
            status=result.status,
            approval_required=result.requires_human_approval,
            writes_performed=result.writes_performed,
        )
        return result
    except RuntimeError as exc:
        emit_audit_event(
            event="task_failed", role=request.role, mode=settings.mode, status="failed"
        )
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        emit_audit_event(
            event="task_failed", role=request.role, mode=settings.mode, status="failed"
        )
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
        result = execute_triage_and_notify(request, settings=settings)
        emit_audit_event(
            event="integration_completed",
            role=request.role,
            mode=settings.mode,
            status=result.status,
            approval_required=result.requires_human_approval,
            writes_performed=result.writes_performed,
        )
        return result
    except RuntimeError as exc:
        emit_audit_event(
            event="integration_failed", role=request.role, mode=settings.mode, status="failed"
        )
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        emit_audit_event(
            event="integration_failed", role=request.role, mode=settings.mode, status="failed"
        )
        raise HTTPException(status_code=502, detail="Integration bridge execution failed") from exc
