"""Offline autonomous operating primitives for synthetic Jusoor test records."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
import math
from typing import Any, Callable, Mapping, Sequence


DEPARTMENTS: tuple[str, ...] = ("OPS-01", "DATA-03", "FIELD-05", "UX-02", "REV-04", "QA-06")
TASK_STATUSES = frozenset({"queued", "dispatched","in_progress",  "running", "completed_pending_veto", "completed", "failed", "blocked", "halted"})
TASK_TRANSITIONS = {
    "queued": frozenset({"dispatched", "in_progress", "completed_pending_veto", "blocked"}),
    "dispatched": frozenset({"in_progress", "running", "completed_pending_veto", "failed", "blocked", "halted"}),
    "in_progress": frozenset({"completed_pending_veto", "completed", "failed", "blocked", "halted"}),
    "running": frozenset({"completed_pending_veto", "completed", "failed", "blocked", "halted"}),
    "completed_pending_veto": frozenset(),
    "completed": frozenset(),
    "failed": frozenset({"queued", "blocked"}),
    "blocked": frozenset({"queued"}),
    "halted": frozenset(),
}
HUMAN_VETO_ACTIONS: frozenset[str] = frozenset({
    "final_eligibility_decision", "final_rejection_decision",
    "fraud_suspicion_escalation", "financial_disbursement",
})


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_synthetic_id(record_id: str) -> None:
    if not record_id.startswith("SYN-"):
        raise ValueError(f"Only synthetic SYN-... identifiers are permitted, got {record_id!r}")


def _finite_nonnegative(value: Any, field_name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a finite non-negative number") from exc
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{field_name} must be a finite non-negative number")
    return number


@dataclass(frozen=True)
class DepartmentTask:
    task_id: str
    department: str
    action: str
    record_id: str
    payload: Mapping[str, Any]
    status: str = "queued"
    assigned_at: str = field(default_factory=_utc_now)


class AiCeoCoordinator:
    """In-memory task coordinator; production persistence must use a durable queue."""
    def __init__(self, departments: Sequence[str] = DEPARTMENTS) -> None:
        if not departments or len(set(departments)) != len(departments):
            raise ValueError("Departments must be a non-empty unique sequence")
        self.departments = tuple(departments)
        self._tasks: dict[str, DepartmentTask] = {}

    def dispatch_task(
        self, task_id: str, department: str, action: str, record_id: str,
        payload: Mapping[str, Any] | None = None,
    ) -> DepartmentTask:
        _require_synthetic_id(record_id)
        if not task_id.strip() or not action.strip():
            raise ValueError("task_id and action are required")
        if department not in self.departments:
            raise ValueError(f"Unknown department: {department!r}")
        safe_payload = dict(payload or {})
        existing = self._tasks.get(task_id)
        if existing:
            same_intent = (
                existing.department == department and existing.action == action
                and existing.record_id == record_id and dict(existing.payload) == safe_payload
            )
            if same_intent:
                return existing
            raise ValueError(f"Task idempotency conflict for task_id={task_id!r}")
        task = DepartmentTask(
            task_id=task_id, department=department, action=action,
            record_id=record_id, payload=safe_payload, status="dispatched",
        )
        self._tasks[task_id] = task
        return task

    def update_status(self, task_id: str, status: str) -> DepartmentTask:
        if task_id not in self._tasks:
            raise KeyError(f"Task {task_id!r} not found")
        if status not in TASK_STATUSES:
            raise ValueError(f"Unknown task status: {status!r}")
        current = self._tasks[task_id]
        if status == current.status:
            return current
        if status not in TASK_TRANSITIONS[current.status]:
            raise ValueError(f"Invalid task transition: {current.status} -> {status}")
        updated = DepartmentTask(
            task_id=current.task_id, department=current.department, action=current.action,
            record_id=current.record_id, payload=current.payload, status=status,
            assigned_at=current.assigned_at,
        )
        self._tasks[task_id] = updated
        return updated

    def track_all(self) -> dict[str, list[DepartmentTask]]:
        board = {dept: [] for dept in self.departments}
        for task in self._tasks.values():
            board[task.department].append(task)
        return board


class AiStaffExecutor:
    """Synthetic-only intake checks. Similarity signals never decide eligibility."""
    REQUIRED_FIELDS: tuple[str, ...] = ("record_id", "household_size", "region", "need_category")

    def __init__(self) -> None:
        self._seen_signatures: dict[str, str] = {}

    def intake_registration(self, record: Mapping[str, Any]) -> dict[str, Any]:
        record_id = str(record.get("record_id", ""))
        _require_synthetic_id(record_id)
        completeness = self.check_completeness(record)
        duplicate = self.detect_duplicate(record)
        needs = self.classify_needs(record)
        return {
            "record_id": record_id, "completeness": completeness,
            "duplicate_check": duplicate, "needs_classification": needs,
            "external_calls": 0, "cost_usd": 0.0,
        }

    def check_completeness(self, record: Mapping[str, Any]) -> dict[str, Any]:
        missing = [name for name in self.REQUIRED_FIELDS if record.get(name) in (None, "", [])]
        return {"complete": not missing, "missing_fields": missing}

    def detect_duplicate(self, record: Mapping[str, Any]) -> dict[str, Any]:
        record_id = str(record.get("record_id", ""))
        _require_synthetic_id(record_id)
        region = str(record.get("region", "")).strip().casefold()
        contact_hash = str(record.get("contact_hash", "")).strip()
        household_size = record.get("household_size")
        reasons: list[str] = []
        # Missing any signal makes comparison inconclusive, not a duplicate.
        if not region or not contact_hash or household_size in (None, ""):
            return {
                "is_suspected_duplicate": bool(record.get("duplicate_hint")),
                "comparison_status": "inconclusive_missing_signals",
                "suspicion_reasons": [str(record["duplicate_hint"])] if record.get("duplicate_hint") else [],
            }
        signature = f"{region}|{contact_hash}|{household_size}"
        matched_id = self._seen_signatures.get(signature)
        if matched_id and matched_id != record_id:
            reasons.append(f"matching_synthetic_signature_with:{matched_id}")
        else:
            self._seen_signatures[signature] = record_id
        if record.get("duplicate_hint"):
            reasons.append(str(record["duplicate_hint"]))
        return {
            "is_suspected_duplicate": bool(reasons),
            "comparison_status": "compared",
            "suspicion_reasons": reasons,
        }

    def classify_needs(self, record: Mapping[str, Any]) -> dict[str, Any]:
        category = str(record.get("need_category", "general")).strip().lower() or "general"
        raw_score = record.get("vulnerability_score", 0)
        flags: list[str] = []
        try:
            score = float(raw_score)
            if not math.isfinite(score) or not 0 <= score <= 100:
                raise ValueError
        except (TypeError, ValueError):
            score = 0.0
            flags.append("invalid_vulnerability_score_requires_review")
        priority = "high" if score >= 70 else "standard"
        return {"category": category, "priority": priority, "data_quality_flags": flags}

    def draft_approved_communication(self, record_id: str, template_key: str) -> dict[str, Any]:
        _require_synthetic_id(record_id)
        return {
            "record_id": record_id, "template_key": template_key,
            "draft_status": "awaiting_human_approval",
            "message": f"[SYNTHETIC-DRAFT:{template_key}] Update prepared for {record_id}.",
        }

    def prepare_donor_report(self, records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        categories: dict[str, int] = {}
        for rec in records:
            _require_synthetic_id(str(rec.get("record_id", "")))
            cat = str(rec.get("need_category", "general")).lower()
            categories[cat] = categories.get(cat, 0) + 1
        return {
            "report_scope": "synthetic_only", "total_cases": len(records),
            "by_category": categories, "pii_included": False,
        }

    def analyze_budget_proposal(
        self, available_budget: float, requests: Sequence[Mapping[str, Any]],
    ) -> dict[str, Any]:
        remaining = _finite_nonnegative(available_budget, "available_budget")
        proposals: list[dict[str, Any]] = []
        for req in requests:
            record_id = str(req.get("record_id", ""))
            _require_synthetic_id(record_id)
            amount = _finite_nonnegative(req.get("requested_amount", 0.0), "requested_amount")
            allocated = min(amount, remaining)
            remaining = round(remaining - allocated, 2)
            proposals.append({
                "record_id": record_id, "requested": amount,
                "proposed_allocation": round(allocated, 2), "requires_human_veto": True,
            })
        return {"proposals": proposals, "remaining_budget": remaining, "auto_disbursed": False}


@dataclass(frozen=True)
class DecisionResult:
    rule_id: str
    outcome: str
    reasons: tuple[str, ...]
    requires_human_veto: bool
    autonomous_execution_allowed: bool


class ExplainableDecisionEngine:
    """Documented recommendations with human veto for consequential actions."""
    def evaluate(
        self, action: str, record: Mapping[str, Any],
        authorized_for_disbursement: bool = False,
    ) -> DecisionResult:
        _require_synthetic_id(str(record.get("record_id", "")))
        if action in HUMAN_VETO_ACTIONS:
            if action == "financial_disbursement" and not authorized_for_disbursement:
                return DecisionResult(
                    "RULE-FIN-001", "blocked_pending_human_veto",
                    ("unauthorized_financial_disbursement_blocked",), True, False,
                )
            return DecisionResult(
                f"RULE-VETO-{action.upper()}", "pending_human_veto",
                (f"action_requires_human_veto:{action}",), True, False,
            )
        if record.get("fraud_signals"):
            return DecisionResult(
                "RULE-FRD-001", "pending_human_veto",
                ("fraud_suspicion_detected",), True, False,
            )
        return DecisionResult(
            "RULE-OPS-001", "recommended",
            ("synthetic_intake_checks_passed",), True, False,
        )


@dataclass(frozen=True)
class AuditEntry:
    sequence: int
    timestamp: str
    event_type: str
    severity: str
    details: str
    previous_hash: str
    entry_hash: str


class GovernanceMonitor:
    """Process-local hash-chained audit prototype; not durable storage."""
    def __init__(self) -> None:
        self._log: list[AuditEntry] = []

    def inspect_operation(
        self, operation: str, payload: Mapping[str, Any], authorized: bool = False,
    ) -> list[str]:
        violations: list[str] = []
        if not str(payload.get("record_id", "")).startswith("SYN-"):
            violations.append("data_fabrication_or_non_synthetic_id")
        if operation == "financial_disbursement" and not authorized:
            violations.append("unauthorized_disbursement_attempt")
        if payload.get("demographic_bias_flag"):
            violations.append("potential_bias_detected")
        if payload.get("error"):
            violations.append(f"operational_error:{payload['error']}")
        self._append_audit(
            operation, "critical" if violations else "info",
            ";".join(violations) if violations else "compliant",
        )
        return violations

    def _append_audit(self, event_type: str, severity: str, details: str) -> AuditEntry:
        previous = self._log[-1].entry_hash if self._log else "GENESIS"
        sequence = len(self._log) + 1
        timestamp = _utc_now()
        raw = f"{sequence}|{timestamp}|{event_type}|{severity}|{details}|{previous}"
        entry_hash = sha256(raw.encode("utf-8")).hexdigest()
        entry = AuditEntry(sequence, timestamp, event_type, severity, details, previous, entry_hash)
        self._log.append(entry)
        return entry

    def verify_chain(self) -> bool:
        previous = "GENESIS"
        for expected_sequence, entry in enumerate(self._log, start=1):
            raw = (
                f"{entry.sequence}|{entry.timestamp}|{entry.event_type}|{entry.severity}|"
                f"{entry.details}|{entry.previous_hash}"
            )
            if entry.sequence != expected_sequence or entry.previous_hash != previous:
                return False
            if sha256(raw.encode("utf-8")).hexdigest() != entry.entry_hash:
                return False
            previous = entry.entry_hash
        return True

    @property
    def audit_log(self) -> tuple[AuditEntry, ...]:
        return tuple(self._log)


class ContinuityGuard:
    """Bounded retries and a fail-closed circuit breaker."""
    def __init__(self, max_retries: int = 2, failure_threshold: int = 3) -> None:
        if max_retries < 0 or failure_threshold < 1:
            raise ValueError("max_retries must be >= 0 and failure_threshold must be >= 1")
        self.max_retries = max_retries
        self.failure_threshold = failure_threshold
        self.failure_count = 0
        self.circuit_breaker_open = False
        self.last_trip_reason: str | None = None

    def execute_safely(self, fn: Callable[[], Any], is_safe: bool = True) -> dict[str, Any]:
        if not is_safe:
            self.trip_circuit_breaker("unsafe_operation_detected")
            return {"status": "halted", "circuit_breaker": True, "attempts": 0}
        if self.circuit_breaker_open:
            return {"status": "halted", "circuit_breaker": True, "attempts": 0}
        attempts = 0
        last_error: str | None = None
        while attempts <= self.max_retries:
            attempts += 1
            try:
                result = fn()
                self.failure_count = 0
                return {"status": "ok", "circuit_breaker": False, "attempts": attempts, "result": result}
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                self.failure_count += 1
                if self.failure_count >= self.failure_threshold:
                    self.trip_circuit_breaker(last_error)
                    return {
                        "status": "halted", "circuit_breaker": True,
                        "attempts": attempts, "error": last_error,
                    }
        return {
            "status": "failed", "circuit_breaker": self.circuit_breaker_open,
            "attempts": attempts, "error": last_error,
        }

    def trip_circuit_breaker(self, reason: str) -> None:
        self.circuit_breaker_open = True
        self.last_trip_reason = reason
