import logging
import re
from typing import Any

from .config import Settings
from .contracts import IntegrationTriageRequest, IntegrationTriageResult, TaskRequest
from .crew_runtime import run_crewai, run_mock

logger = logging.getLogger("jusoor_ai_engine.bridge")

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(
    r"(?<!\\w)(?:\\+\\d{1,3}[\\s.-]?|\\b00\\d{1,3}[\\s.-]?|\\b0\\d{1,3}[\\s.-]?)"
    r"(?:\\(?\\d{2,4}\\)?[\\s.-]?){1,3}\\d{3,4}(?!\\w)"
    r"|\\b\\d{3}[-.\\s]\\d{3}[-.\\s]\\d{3,4}\\b"
)
_ID_RE = re.compile(
    r"(?i)(?:\\b(?:id|national[_\\s-]*id|passport|nid|ssn)[\\s:#-]*[A-Za-z0-9-]{4,}\\b"
    r"|\\b\\d{6,16}\\b)"
)


def redact_pii(text: str) -> str:
    """Apply limited pattern redaction; this is not a data-classification guarantee."""
    if not text:
        return text
    sanitized = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    sanitized = _PHONE_RE.sub("[REDACTED_PHONE]", sanitized)
    sanitized = _ID_RE.sub("[REDACTED_ID]", sanitized)
    return sanitized


def redact_context(context: dict[str, str]) -> dict[str, str]:
    """Return a copy of context with known-pattern redaction applied."""
    return {redact_pii(str(k)): redact_pii(str(v)) for k, v in context.items()}


def build_safe_integration_payload(
    *,
    case_reference: str,
    source_channel: str,
    engine_summary: str,
    telegram_chat_ref: str | None = None,
    mode: str = "mock",
) -> dict[str, Any]:
    """Build review-only integration payloads; never sends or writes."""
    is_dry_run = mode == "mock"
    safe_case_ref = redact_pii(case_reference)
    safe_summary = redact_pii(engine_summary)
    safe_chat_ref = redact_pii(telegram_chat_ref) if telegram_chat_ref else "unassigned"

    telegram_draft: dict[str, str | bool] = {
        "channel": "telegram",
        "chat_ref": safe_chat_ref,
        "message_preview": f"[{safe_case_ref}] {safe_summary}",
        "dry_run": is_dry_run,
        "sent": False,
        "requires_human_approval": True,
    }
    platform_payload: dict[str, str | bool] = {
        "case_reference": safe_case_ref,
        "source_channel": source_channel,
        "triage_summary": safe_summary,
        "dry_run": is_dry_run,
        "requires_human_approval": True,
        "writes_performed": False,
    }
    return {
        "dry_run": is_dry_run,
        "telegram_draft": telegram_draft,
        "platform_payload": platform_payload,
        "requires_human_approval": True,
        "writes_performed": False,
    }


def execute_triage_and_notify(
    req: IntegrationTriageRequest,
    *,
    mode: str = "mock",
    settings: Settings,
) -> IntegrationTriageResult:
    """Run mock triage or fail closed until a trusted classifier is integrated."""
    clean_case_ref = redact_pii(req.case_reference)
    clean_objective = redact_pii(req.objective)
    clean_context = redact_context(req.context)

    # Avoid logging case references or request content, even after regex redaction.
    logger.info("Running integration triage bridge mode=%s channel=%s", mode, req.source_channel)

    task_req = TaskRequest(
        role=req.role,
        objective=clean_objective,
        context=clean_context,
    )

    if mode == "mock":
        engine_result = run_mock(task_req)
    else:
        # No trusted classification resolver is wired into this route yet.
        # run_crewai therefore rejects the request before importing CrewAI/LLM.
        engine_result = run_crewai(task_req, settings)

    safe_summary = redact_pii(engine_result.summary)
    package = build_safe_integration_payload(
        case_reference=clean_case_ref,
        source_channel=req.source_channel,
        engine_summary=safe_summary,
        telegram_chat_ref=req.telegram_chat_ref,
        mode=mode,
    )
    return IntegrationTriageResult(
        status=engine_result.status,
        dry_run=bool(package["dry_run"]),
        pii_redacted=False,
        case_reference=clean_case_ref,
        source_channel=req.source_channel,
        role=req.role,
        engine_summary=safe_summary,
        telegram_draft=package["telegram_draft"],
        platform_payload=package["platform_payload"],
        requires_human_approval=True,
        writes_performed=False,
    )
