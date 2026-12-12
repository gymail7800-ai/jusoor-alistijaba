"""Autonomous triage cycle runner and Arabic Telegram summary builder (SYN-* dry-run by default)."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Mapping, Sequence

from jusoor_ai_engine.autonomous_core import (
    AiCeoCoordinator,
    AiStaffExecutor,
    ContinuityGuard,
    ExplainableDecisionEngine,
    GovernanceMonitor,
    _require_synthetic_id,
)

PII_FIELD_NAMES: frozenset[str] = frozenset(
    {
        "name",
        "full_name",
        "phone",
        "phone_number",
        "mobile",
        "email",
        "address",
        "national_id",
        "id_number",
    }
)

DEFAULT_SYNTHETIC_RECORDS: tuple[dict[str, Any], ...] = (
    {
        "record_id": "SYN-1001",
        "household_size": 5,
        "region": "marib-north",
        "need_category": "food",
        "vulnerability_score": 85,
        "contact_hash": "syn-hash-alpha-01",
    },
    {
        "record_id": "SYN-1002",
        "household_size": 3,
        "region": "",
        "need_category": "medical",
        "vulnerability_score": 65,
        "contact_hash": "syn-hash-beta-02",
    },
    {
        "record_id": "SYN-1003",
        "household_size": 5,
        "region": "marib-north",
        "need_category": "shelter",
        "vulnerability_score": 75,
        "contact_hash": "syn-hash-alpha-01",
        "duplicate_hint": "shared_household_signature_pattern",
    },
    {
        "record_id": "SYN-1004",
        "household_size": 4,
        "region": "marib-south",
        "need_category": "cash",
        "vulnerability_score": 90,
        "contact_hash": "syn-hash-gamma-04",
        "fraud_signals": ["rapid_repeat_claim"],
    },
)


def _strip_pii(record: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy of the synthetic record with any PII keys removed."""
    return {k: v for k, v in record.items() if str(k).lower() not in PII_FIELD_NAMES}


def _is_dispatch_enabled() -> bool:
    return os.getenv("ENABLE_TELEGRAM_DISPATCH", "false").strip().lower() == "true"


def format_telegram_summary_ar(summary: Mapping[str, Any]) -> str:
    """Format an Arabic Telegram summary containing zero PII and only SYN-* references."""
    lines: list[str] = [
        "📊 ملخص دورة الفرز التلقائي (بيانات اصطناعية SYN)",
        f"• إجمالي الحالات المفحوصة: {summary['total_cases']}",
        f"• حالات النقص في البيانات: {len(summary['incomplete_cases'])}",
    ]

    for item in summary["incomplete_cases"]:
        missing_txt = ", ".join(item["missing_fields"])
        lines.append(f"  - {item['record_id']}: حقول ناقصة ({missing_txt})")

    lines.append(f"• اشتباهات التكرار: {len(summary['suspected_duplicates'])}")
    for dup in summary["suspected_duplicates"]:
        reasons_txt = ", ".join(dup["reasons"])
        lines.append(f"  - {dup['record_id']}: {reasons_txt}")

    lines.append(
        f"• حالات تتطلب الموافقة البشرية (requires_human_veto=True): {len(summary['human_veto_cases'])}"
    )
    for veto in summary["human_veto_cases"]:
        lines.append(
            f"  - {veto['record_id']} | القاعدة: {veto['rule_id']} | الحالة: {veto['outcome']} | requires_human_veto=True"
        )

    breaker_label = "مفتوح (متوقف)" if summary.get("circuit_breaker_open") else "مغلق (سليم)"
    lines.append(f"• حالة قاطع الدائرة (ContinuityGuard): {breaker_label}")
    lines.append(f"• سجلات التدقيق (GovernanceMonitor): {summary.get('audit_log_count', 0)}")
    lines.append("🔒 تنبيه: هذه الرسالة خالية تماماً من أي بيانات شخصية (PII).")
    return "\n".join(lines)


def dispatch_telegram_message(
    message: str,
    *,
    bot_token: str | None = None,
    chat_id: str | None = None,
) -> dict[str, Any]:
    """Send Telegram message only when ENABLE_TELEGRAM_DISPATCH=true and credentials are set."""
    if not _is_dispatch_enabled():
        return {
            "dispatched": False,
            "mode": "dry_run",
            "reason": "ENABLE_TELEGRAM_DISPATCH is not true",
        }

    token = (bot_token if bot_token is not None else os.getenv("TELEGRAM_BOT_TOKEN", "")).strip()
    target_chat = (chat_id if chat_id is not None else os.getenv("TELEGRAM_CHAT_ID", "")).strip()
    if not token or not target_chat:
        return {
            "dispatched": False,
            "mode": "dry_run",
            "reason": "missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID",
        }

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": target_chat, "text": message}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            status_code = getattr(resp, "status", 200)
            return {
                "dispatched": 200 <= status_code < 300,
                "mode": "telegram",
                "status_code": status_code,
            }
    except urllib.error.URLError as exc:
        return {
            "dispatched": False,
            "mode": "telegram_error",
            "reason": str(exc.reason),
        }


def run_autonomous_triage(
    records: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run one autonomous triage cycle across all 5 systems in autonomous_core.py."""
    source_records = DEFAULT_SYNTHETIC_RECORDS if records is None else records

    coordinator = AiCeoCoordinator()
    executor = AiStaffExecutor()
    decision_engine = ExplainableDecisionEngine()
    governance = GovernanceMonitor()
    guard = ContinuityGuard()

    incomplete_cases: list[dict[str, Any]] = []
    suspected_duplicates: list[dict[str, Any]] = []
    human_veto_cases: list[dict[str, Any]] = []
    case_results: list[dict[str, Any]] = []

    for raw_record in source_records:
        sanitized = _strip_pii(raw_record)
        record_id = str(sanitized.get("record_id", ""))
        _require_synthetic_id(record_id)

        task = coordinator.dispatch_task(
            task_id=f"TASK-{record_id}",
            department="OPS-01",
            action="triage_intake",
            record_id=record_id,
            payload={"need_category": sanitized.get("need_category", "general")},
        )

        guarded = guard.execute_safely(lambda rec=sanitized: executor.intake_registration(rec))
        if guarded.get("status") != "ok":
            governance.inspect_operation(
                "triage_intake_error",
                {"record_id": record_id, "error": guarded.get("error", "guard_halted")},
            )
            coordinator.update_status(task.task_id, "halted")
            continue

        intake_result = guarded["result"]
        completeness = intake_result["completeness"]
        duplicate_check = intake_result["duplicate_check"]

        if not completeness["complete"]:
            incomplete_cases.append(
                {
                    "record_id": record_id,
                    "missing_fields": list(completeness["missing_fields"]),
                }
            )

        if duplicate_check["is_suspected_duplicate"]:
            suspected_duplicates.append(
                {
                    "record_id": record_id,
                    "reasons": list(duplicate_check["suspicion_reasons"]),
                }
            )

        action_name = (
            "fraud_suspicion_escalation"
            if sanitized.get("fraud_signals")
            else "final_eligibility_decision"
        )
        decision = decision_engine.evaluate(action=action_name, record=sanitized)

        if decision.requires_human_veto:
            human_veto_cases.append(
                {
                    "record_id": record_id,
                    "rule_id": decision.rule_id,
                    "outcome": decision.outcome,
                    "reasons": list(decision.reasons),
                    "requires_human_veto": True,
                    "autonomous_execution_allowed": decision.autonomous_execution_allowed,
                }
            )

        violations = governance.inspect_operation(
            "triage_intake",
            {"record_id": record_id},
        )
        coordinator.update_status(task.task_id, "completed_pending_veto")

        case_results.append(
            {
                "record_id": record_id,
                "intake": intake_result,
                "decision": {
                    "rule_id": decision.rule_id,
                    "outcome": decision.outcome,
                    "reasons": list(decision.reasons),
                    "requires_human_veto": decision.requires_human_veto,
                    "autonomous_execution_allowed": decision.autonomous_execution_allowed,
                },
                "governance_violations": violations,
            }
        )

    board = coordinator.track_all()
    summary: dict[str, Any] = {
        "total_cases": len(source_records),
        "incomplete_cases": incomplete_cases,
        "suspected_duplicates": suspected_duplicates,
        "human_veto_cases": human_veto_cases,
        "department_board": {dept: len(tasks) for dept, tasks in board.items()},
        "audit_log_count": len(governance.audit_log),
        "circuit_breaker_open": guard.circuit_breaker_open,
    }

    telegram_message = format_telegram_summary_ar(summary)
    dispatch_result = dispatch_telegram_message(telegram_message)

    return {
        "mode": dispatch_result["mode"],
        "pii_included": False,
        "external_calls": 1 if dispatch_result.get("dispatched") else 0,
        "summary": summary,
        "telegram_message": telegram_message,
        "dispatch_result": dispatch_result,
        "case_results": case_results,
    }


def main() -> int:
    result = run_autonomous_triage()
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    print("\n--- Telegram Message (Dry-Run Preview) ---")
    print(result["telegram_message"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
