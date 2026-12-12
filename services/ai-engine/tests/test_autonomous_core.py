"""Tests for the five synthetic-only autonomous core modules."""
from __future__ import annotations

import pytest

from jusoor_ai_engine.autonomous_core import (
    DEPARTMENTS,
    AiCeoCoordinator,
    AiStaffExecutor,
    ContinuityGuard,
    ExplainableDecisionEngine,
    GovernanceMonitor,
)


def test_ai_ceo_coordinator_distributes_tasks_across_six_departments() -> None:
    coordinator = AiCeoCoordinator()
    assert len(coordinator.departments) == 6
    assert coordinator.departments == DEPARTMENTS

    for idx, dept in enumerate(DEPARTMENTS, start=1):
        task = coordinator.dispatch_task(
            task_id=f"TASK-{idx:03d}",
            department=dept,
            action="process_synthetic_case",
            record_id=f"SYN-CASE-{idx:03d}",
            payload={"priority": "standard"},
        )
        assert task.department == dept
        assert task.status == "dispatched"

    updated = coordinator.update_status("TASK-001", "completed")
    assert updated.status == "completed"

    board = coordinator.track_all()
    assert set(board.keys()) == set(DEPARTMENTS)
    for dept in DEPARTMENTS:
        assert len(board[dept]) == 1

    with pytest.raises(ValueError, match="SYN-"):
        coordinator.dispatch_task("TASK-BAD", "OPS-01", "intake", "REAL-001")

    with pytest.raises(ValueError, match="Unknown department"):
        coordinator.dispatch_task("TASK-BAD2", "UNKNOWN-99", "intake", "SYN-009")


def test_ai_staff_executor_routine_workflows_with_synthetic_data() -> None:
    executor = AiStaffExecutor()

    incomplete = executor.check_completeness({"record_id": "SYN-100", "region": "SYN-NORTH"})
    assert incomplete["complete"] is False
    assert set(incomplete["missing_fields"]) == {"household_size", "need_category"}

    record_a = {
        "record_id": "SYN-101",
        "household_size": 4,
        "region": "SYN-NORTH",
        "need_category": "shelter",
        "contact_hash": "hash-abc",
        "vulnerability_score": 85,
    }
    intake_a = executor.intake_registration(record_a)
    assert intake_a["completeness"]["complete"] is True
    assert intake_a["duplicate_check"]["is_suspected_duplicate"] is False
    assert intake_a["duplicate_check"]["suspicion_reasons"] == []
    assert intake_a["needs_classification"] == {"category": "shelter", "priority": "high"}
    assert intake_a["external_calls"] == 0
    assert intake_a["cost_usd"] == 0.0

    record_b = {
        "record_id": "SYN-102",
        "household_size": 4,
        "region": "SYN-NORTH",
        "need_category": "food",
        "contact_hash": "hash-abc",
        "vulnerability_score": 40,
        "duplicate_hint": "similar_household_pattern",
    }
    dup = executor.detect_duplicate(record_b)
    assert dup["is_suspected_duplicate"] is True
    assert "matching_synthetic_signature_with:SYN-101" in dup["suspicion_reasons"]
    assert "similar_household_pattern" in dup["suspicion_reasons"]
    assert executor.classify_needs(record_b) == {"category": "food", "priority": "standard"}

    draft = executor.draft_approved_communication("SYN-101", "CORRECTION_REQUEST")
    assert draft["draft_status"] == "awaiting_human_approval"
    assert "SYN-101" in draft["message"]

    report = executor.prepare_donor_report([record_a, record_b])
    assert report["report_scope"] == "synthetic_only"
    assert report["total_cases"] == 2
    assert report["by_category"] == {"shelter": 1, "food": 1}
    assert report["pii_included"] is False

    budget = executor.analyze_budget_proposal(
        available_budget=500.0,
        requests=[
            {"record_id": "SYN-101", "requested_amount": 350.0},
            {"record_id": "SYN-102", "requested_amount": 250.0},
        ],
    )
    assert budget["auto_disbursed"] is False
    assert budget["remaining_budget"] == 0.0
    assert budget["proposals"][0]["proposed_allocation"] == 350.0
    assert budget["proposals"][1]["proposed_allocation"] == 150.0
    assert all(p["requires_human_veto"] is True for p in budget["proposals"])


def test_explainable_decision_engine_enforces_human_veto() -> None:
    engine = ExplainableDecisionEngine()
    base_record = {"record_id": "SYN-201"}

    for action in (
        "final_eligibility_decision",
        "final_rejection_decision",
        "fraud_suspicion_escalation",
    ):
        res = engine.evaluate(action, base_record)
        assert res.requires_human_veto is True
        assert res.autonomous_execution_allowed is False
        assert res.outcome == "pending_human_veto"
        assert res.rule_id.startswith("RULE-VETO-")
        assert len(res.reasons) >= 1

    unauth_fin = engine.evaluate("financial_disbursement", base_record, authorized_for_disbursement=False)
    assert unauth_fin.rule_id == "RULE-FIN-001"
    assert unauth_fin.outcome == "blocked_pending_human_veto"
    assert unauth_fin.requires_human_veto is True
    assert unauth_fin.autonomous_execution_allowed is False
    assert "unauthorized_financial_disbursement_blocked" in unauth_fin.reasons

    fraud_signal = engine.evaluate("intake_review", {"record_id": "SYN-202", "fraud_signals": ["mismatch"]})
    assert fraud_signal.rule_id == "RULE-FRD-001"
    assert fraud_signal.requires_human_veto is True
    assert fraud_signal.autonomous_execution_allowed is False
    assert "fraud_suspicion_detected" in fraud_signal.reasons


def test_governance_monitor_detects_violations_and_builds_audit_chain() -> None:
    monitor = GovernanceMonitor()

    ok_violations = monitor.inspect_operation("intake_check", {"record_id": "SYN-301"})
    assert ok_violations == []

    bad_violations = monitor.inspect_operation(
        "financial_disbursement",
        {"record_id": "REAL-999", "demographic_bias_flag": True, "error": "schema_mismatch"},
        authorized=False,
    )
    assert "data_fabrication_or_non_synthetic_id" in bad_violations
    assert "unauthorized_disbursement_attempt" in bad_violations
    assert "potential_bias_detected" in bad_violations
    assert "operational_error:schema_mismatch" in bad_violations

    log = monitor.audit_log
    assert len(log) == 2
    assert log[0].previous_hash == "GENESIS"
    assert log[0].severity == "info"
    assert log[1].previous_hash == log[0].entry_hash
    assert log[1].severity == "critical"


def test_continuity_guard_retries_and_circuit_breaker() -> None:
    guard = ContinuityGuard(max_retries=2, failure_threshold=3)

    attempts = {"count": 0}

    def flaky_ok() -> str:
        attempts["count"] += 1
        if attempts["count"] < 2:
            raise RuntimeError("transient_error")
        return "recovered"

    recovered = guard.execute_safely(flaky_ok)
    assert recovered["status"] == "ok"
    assert recovered["attempts"] == 2
    assert recovered["circuit_breaker"] is False
    assert recovered["result"] == "recovered"

    def always_fail() -> None:
        raise RuntimeError("persistent_error")

    halted = guard.execute_safely(always_fail)
    assert halted["status"] == "halted"
    assert halted["circuit_breaker"] is True
    assert guard.circuit_breaker_open is True

    blocked_next = guard.execute_safely(lambda: "should_not_run")
    assert blocked_next["status"] == "halted"
    assert blocked_next["attempts"] == 0
    assert blocked_next["circuit_breaker"] is True

    unsafe_guard = ContinuityGuard()
    unsafe_res = unsafe_guard.execute_safely(lambda: "unsafe", is_safe=False)
    assert unsafe_res == {"status": "halted", "circuit_breaker": True, "attempts": 0}
    assert unsafe_guard.circuit_breaker_open is True
