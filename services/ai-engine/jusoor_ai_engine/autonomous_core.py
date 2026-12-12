"""Autonomous operating core for Jusoor (synthetic SYN-* data only, offline)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any, Callable, Mapping, Sequence


DEPARTMENTS: tuple[str, ...] = (
    "OPS-01",
    "DATA-03",
    "FIELD-05",
    "UX-02",
    "REV-04",
    "QA-06",
)

HUMAN_VETO_ACTIONS: frozenset[str] = frozenset(
    {
        "final_eligibility_decision",
        "final_rejection_decision",
        "fraud_suspicion_escalation",
        "financial_disbursement",
    }
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_synthetic_id(record_id: str) -> None:
    if not record_id.startswith("SYN-"):
        raise ValueError(f"Only synthetic SYN-... identifiers are permitted, got {record_id!r}")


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
    """Distributes tasks across the six Jusoor departments and tracks progress."""

    def __init__(self, departments: Sequence[str] = DEPARTMENTS) -> None:
        self.departments: tuple[str, ...] = tuple(departments)
        self._tasks: dict[str, DepartmentTask] = {}

    def dispatch_task(
        self,
        task_id: str,
        department: str,
        action: str,
        record_id: str,
        payload: Mapping[str, Any] | None = None,
    ) -> DepartmentTask:
        _require_synthetic_id(record_id)
        if department not in self.departments:
            raise ValueError(f"Unknown department: {department!r}")
        task = DepartmentTask(
            task_id=task_id,
            department=department,
            action=action,
            record_id=record_id,
            payload=dict(payload or {}),
            status="dispatched",
        )
        self._tasks[task_id] = task
        return task

    def update_status(self, task_id: str, status: str) -> DepartmentTask:
        if task_id not in self._tasks:
            raise KeyError(f"Task {task_id!r} not found")
        current = self._tasks[task_id]
        updated = DepartmentTask(
            task_id=current.task_id,
            department=current.department,
            action=current.action,
            record_id=current.record_id,
            payload=current.payload,
            status=status,
            assigned_at=current.assigned_at,
        )
        self._tasks[task_id] = updated
        return updated

    def track_all(self) -> dict[str, list[DepartmentTask]]:
        board: dict[str, list[DepartmentTask]] = {dept: [] for dept in self.departments}
        for task in self._tasks.values():
            board[task.department].append(task)
        return board


class AiStaffExecutor:
    """Executes operational staff workflows on synthetic SYN-* records only."""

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
            "record_id": record_id,
            "completeness": completeness,
            "duplicate_check": duplicate,
            "needs_classification": needs,
            "external_calls": 0,
            "cost_usd": 0.0,
        }

    def check_completeness(self, record: Mapping[str, Any]) -> dict[str, Any]:
        missing = [field for field in self.REQUIRED_FIELDS if not record.get(field)]
        return {"complete": len(missing) == 0, "missing_fields": missing}

    def detect_duplicate(self, record: Mapping[str, Any]) -> dict[str, Any]:
        record_id = str(record.get("record_id", ""))
        _require_synthetic_id(record_id)
        signature = f"{record.get('region', '')}|{record.get('contact_hash', '')}|{record.get('household_size', '')}"
        reasons: list[str] = []
        matched_id = self._seen_signatures.get(signature)
        if matched_id and matched_id != record_id:
            reasons.append(f"matching_synthetic_signature_with:{matched_id}")
        else:
            self._seen_signatures[signature] = record_id
        if record.get("duplicate_hint"):
            reasons.append(str(record["duplicate_hint"]))
        return {
            "is_suspected_duplicate": len(reasons) > 0,
            "suspicion_reasons": reasons,
        }

    def classify_needs(self, record: Mapping[str, Any]) -> dict[str, Any]:
        category = str(record.get("need_category", "general")).lower()
        priority = "high" if int(record.get("vulnerability_score", 0)) >= 70 else "standard"
        return {"category": category, "priority": priority}

    def draft_approved_communication(self, record_id: str, template_key: str) -> dict[str, Any]:
        _require_synthetic_id(record_id)
        return {
            "record_id": record_id,
            "template_key": template_key,
            "draft_status": "awaiting_human_approval",
            "message": f"[SYNTHETIC-DRAFT:{template_key}] Update prepared for {record_id}.",
        }

    def prepare_donor_report(self, records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        total = len(records)
        categories: dict[str, int] = {}
        for rec in records:
            _require_synthetic_id(str(rec.get("record_id", "")))
            cat = str(rec.get("need_category", "general")).lower()
            categories[cat] = categories.get(cat, 0) + 1
        return {
            "report_scope": "synthetic_only",
            "total_cases": total,
            "by_category": categories,
            "pii_included": False,
        }

    def analyze_budget_proposal(
        self,
        available_budget: float,
        requests: Sequence[Mapping[str, Any]],
    ) -> dict[str, Any]:
        proposals: list[dict[str, Any]] = []
        remaining = float(available_budget)
        for req in requests:
            record_id = str(req.get("record_id", ""))
            _require_synthetic_id(record_id)
            amount = float(req.get("requested_amount", 0.0))
            allocated = min(amount, remaining) if remaining > 0 else 0.0
            remaining = round(remaining - allocated, 2)
            proposals.append(
                {
                    "record_id": record_id,
                    "requested": amount,
                    "proposed_allocation": round(allocated, 2),
                    "requires_human_veto": True,
                }
            )
        return {"proposals": proposals, "remaining_budget": remaining, "auto_disbursed": False}


@dataclass(frozen=True)
class DecisionResult:
    rule_id: str
    outcome: str
    reasons: tuple[str, ...]
    requires_human_veto: bool
    autonomous_execution_allowed: bool


class ExplainableDecisionEngine:
    """Applies documented rules and enforces human veto on high-risk decisions."""

    def evaluate(
        self,
        action: str,
        record: Mapping[str, Any],
        authorized_for_disbursement: bool = False,
    ) -> DecisionResult:
        record_id = str(record.get("record_id", ""))
        _require_synthetic_id(record_id)

        if action in HUMAN_VETO_ACTIONS:
            if action == "financial_disbursement" and not authorized_for_disbursement:
                return DecisionResult(
                    rule_id="RULE-FIN-001",
                    outcome="blocked_pending_human_veto",
                    reasons=("unauthorized_financial_disbursement_blocked",),
                    requires_human_veto=True,
                    autonomous_execution_allowed=False,
                )
            return DecisionResult(
                rule_id=f"RULE-VETO-{action.upper()}",
                outcome="pending_human_veto",
                reasons=(f"action_requires_human_veto:{action}",),
                requires_human_veto=True,
                autonomous_execution_allowed=False,
            )

        if record.get("fraud_signals"):
            return DecisionResult(
                rule_id="RULE-FRD-001",
                outcome="pending_human_veto",
                reasons=("fraud_suspicion_detected",),
                requires_human_veto=True,
                autonomous_execution_allowed=False,
            )

        return DecisionResult(
            rule_id="RULE-OPS-001",
            outcome="recommended",
            reasons=("synthetic_intake_checks_passed",),
            requires_human_veto=True,
            autonomous_execution_allowed=False,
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
    """Detects errors, bias, and policy violations with an immutable audit log."""

    def __init__(self) -> None:
        self._log: list[AuditEntry] = []

    def inspect_operation(
        self,
        operation: str,
        payload: Mapping[str, Any],
        authorized: bool = False,
    ) -> list[str]:
        violations: list[str] = []
        record_id = str(payload.get("record_id", ""))
        if not record_id.startswith("SYN-"):
            violations.append("data_fabrication_or_non_synthetic_id")
        if operation == "financial_disbursement" and not authorized:
            violations.append("unauthorized_disbursement_attempt")
        if payload.get("demographic_bias_flag"):
            violations.append("potential_bias_detected")
        if payload.get("error"):
            violations.append(f"operational_error:{payload['error']}")

        severity = "critical" if violations else "info"
        self._append_audit(
            event_type=operation,
            severity=severity,
            details=";".join(violations) if violations else "compliant",
        )
        return violations

    def _append_audit(self, event_type: str, severity: str, details: str) -> AuditEntry:
        prev_hash = self._log[-1].entry_hash if self._log else "GENESIS"
        seq = len(self._log) + 1
        ts = _utc_now()
        raw = f"{seq}|{ts}|{event_type}|{severity}|{details}|{prev_hash}"
        entry_hash = sha256(raw.encode("utf-8")).hexdigest()
        entry = AuditEntry(
            sequence=seq,
            timestamp=ts,
            event_type=event_type,
            severity=severity,
            details=details,
            previous_hash=prev_hash,
            entry_hash=entry_hash,
        )
        self._log.append(entry)
        return entry

    @property
    def audit_log(self) -> tuple[AuditEntry, ...]:
        return tuple(self._log)


class ContinuityGuard:
    """Handles failures, bounded retries, and automatic circuit breaking."""

    def __init__(self, max_retries: int = 2, failure_threshold: int = 3) -> None:
        self.max_retries = max_retries
        self.failure_threshold = failure_threshold
        self.failure_count = 0
        self.circuit_breaker_open = False

    def execute_safely(
        self,
        fn: Callable[[], Any],
        is_safe: bool = True,
    ) -> dict[str, Any]:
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
                return {
                    "status": "ok",
                    "circuit_breaker": False,
                    "attempts": attempts,
                    "result": result,
                }
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                self.failure_count += 1
                if self.failure_count >= self.failure_threshold:
                    self.trip_circuit_breaker(last_error)
                    return {
                        "status": "halted",
                        "circuit_breaker": True,
                        "attempts": attempts,
                        "error": last_error,
                    }

        return {
            "status": "failed",
            "circuit_breaker": self.circuit_breaker_open,
            "attempts": attempts,
            "error": last_error,
        }

    def trip_circuit_breaker(self, reason: str) -> None:
        self.circuit_breaker_open = True
        self.last_trip_reason = reason
