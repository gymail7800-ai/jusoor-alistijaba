"""Tests for synthetic-only autonomous operating primitives."""
from __future__ import annotations

import pytest

from jusoor_ai_engine.autonomous_core import (
    DEPARTMENTS, AiCeoCoordinator, AiStaffExecutor, ContinuityGuard,
    ExplainableDecisionEngine, GovernanceMonitor,
)


def test_ai_ceo_coordinator_distributes_and_tracks_tasks() -> None:
    coordinator = AiCeoCoordinator()
    assert len(coordinator.departments) == 6
    assert coordinator.departments == DEPARTMENTS
    for idx, dept in enumerate(DEPARTMENTS, start=1):
        task = coordinator.dispatch_task(
            task_id=f"TASK-{idx:03d}", department=dept,
            action="process_synthetic_case", record_id=f"SYN-CASE-{idx:03d}",
            payload={"priority": "standard"},
        )
        assert task.department == dept
        assert task.status == "dispatched"
    coordinator.update_status("TASK-001", "running")
    updated = coordinator.update_status("TASK-001", "completed")
    assert updated.status == "completed"
    assert coordinator.update_status("TASK-001", "completed") == updated
    board = coordinator.track_all()
    assert set(board) == set(DEPARTMENTS)
    assert all(len(board[dept]) == 1 for dept in DEPARTMENTS)
    with pytest.raises(ValueError, match="SYN-"):
        coordinator.dispatch_task("TASK-BAD", "OPS-01", "intake", "REAL-001")
    with pytest.raises(ValueError, match="Unknown department"):
        coordinator.dispatch_task("TASK-BAD2", "UNKNOWN-99", "intake", "SYN-009")


def test_task_idempotency_and_state_machine_fail_closed() -> None:
    coordinator = AiCeoCoordinator()
    first = coordinator.dispatch_task("TASK-1", "OPS-01", "intake", "SYN-1", {"v": 1})
    replay = coordinator.dispatch_task("TASK-1", "OPS-01", "intake", "SYN-1", {"v": 1})
    assert replay == first
    with pytest.raises(ValueError, match="idempotency conflict"):
        coordinator.dispatch_task("TASK-1", "OPS-01", "different", "SYN-1", {"v": 1})
    with pytest.raises(ValueError, match="Invalid task transition"):
        coordinator.update_status("TASK-1", "completed")
    coordinator.update_status("TASK-1", "running")
    coordinator.update_status("TASK-1", "completed")
    with pytest.raises(ValueError, match="Invalid task transition"):
        coordinator.update_status("TASK-1", "running")
    with pytest.raises(ValueError, match="Unknown task status"):
        coordinator.update_status("TASK-1", "mystery")


def test_ai_staff_executor_intake_and_reports_use_synthetic_records() -> None:
    executor = AiStaffExecutor()
    incomplete = executor.check_completeness({"record_id": "SYN-100", "region": "SYN-NORTH"})
    assert incomplete["complete"] is False
    assert set(incomplete["missing_fields"]) == {"household_size", "need_category"}
    record_a = {
        "record_id": "SYN-101", "household_size": 4, "region": "SYN-NORTH",
        "need_category": "shelter", "contact_hash": "hash-abc", "vulnerability_score": 85,
    }
    intake_a = executor.intake_registration(record_a)
    assert intake_a["completeness"]["complete"] is True
    assert intake_a["duplicate_check"]["is_suspected_duplicate"] is False
    assert intake_a["needs_classification"]["priority"] == "high"
    assert intake_a["external_calls"] == 0 and intake_a["cost_usd"] == 0.0
    record_b = {
        "record_id": "SYN-102", "household_size": 4, "region": "SYN-NORTH",
        "need_category": "food", "contact_hash": "hash-abc",
        "vulnerability_score": 40, "duplicate_hint": "similar_household_pattern",
    }
    dup = executor.detect_duplicate(record_b)
    assert dup["is_suspected_duplicate"] is True
    assert "matching_synthetic_signature_with:SYN-101" in dup["suspicion_reasons"]
    assert "similar_household_pattern" in dup["suspicion_reasons"]
    assert executor.classify_needs(record_b)["priority"] == "standard"
    draft = executor.draft_approved_communication("SYN-101", "CORRECTION_REQUEST")
    assert draft["draft_status"] == "awaiting_human_approval"
    assert "SYN-101" in draft["message"]
    report = executor.prepare_donor_report([record_a, record_b])
    assert report == {
        "report_scope": "synthetic_only", "total_cases": 2,
        "by_category": {"shelter": 1, "food": 1}, "pii_included": False,
    }


def test_duplicate_detection_does_not_flag_missing_signals_as_a_match() -> None:
    executor = AiStaffExecutor()
    first = executor.detect_duplicate({"record_id": "SYN-1"})
    second = executor.detect_duplicate({"record_id": "SYN-2"})
    assert first["comparison_status"] == "inconclusive_missing_signals"
    assert second["comparison_status"] == "inconclusive_missing_signals"
    assert second["is_suspected_duplicate"] is False


def test_invalid_vulnerability_scores_are_flagged_for_review() -> None:
    executor = AiStaffExecutor()
    result = executor.classify_needs({"need_category": "water", "vulnerability_score": "unknown"})
    assert result["priority"] == "standard"
    assert result["data_quality_flags"] == ["invalid_vulnerability_score_requires_review"]
    out_of_range = executor.classify_needs({"vulnerability_score": 150})
    assert out_of_range["data_quality_flags"]


def test_budget_proposals_are_bounded_and_never_disbursed() -> None:
    executor = AiStaffExecutor()
    budget = executor.analyze_budget_proposal(
        500.0,
        [{"record_id": "SYN-101", "requested_amount": 350.0},
         {"record_id": "SYN-102", "requested_amount": 250.0}],
    )
    assert budget["auto_disbursed"] is False
    assert budget["remaining_budget"] == 0.0
    assert budget["proposals"][0]["proposed_allocation"] == 350.0
    assert budget["proposals"][1]["proposed_allocation"] == 150.0
    assert all(item["requires_human_veto"] for item in budget["proposals"])
    with pytest.raises(ValueError, match="finite non-negative"):
        executor.analyze_budget_proposal(-1, [])
    with pytest.raises(ValueError, match="finite non-negative"):
        executor.analyze_budget_proposal(10, [{"record_id": "SYN-1", "requested_amount": float("nan")}])


def test_explainable_decision_engine_enforces_human_veto() -> None:
    engine = ExplainableDecisionEngine()
    base_record = {"record_id": "SYN-201"}
    for action in ("final_eligibility_decision", "final_rejection_decision", "fraud_suspicion_escalation"):
        result = engine.evaluate(action, base_record)
        assert result.requires_human_veto is True
        assert result.autonomous_execution_allowed is False
        assert result.outcome == "pending_human_veto"
        assert result.rule_id.startswith("RULE-VETO-")
    unauthorized = engine.evaluate("financial_disbursement", base_record)
    assert unauthorized.rule_id == "RULE-FIN-001"
    assert unauthorized.outcome == "blocked_pending_human_veto"
    assert unauthorized.autonomous_execution_allowed is False
    fraud = engine.evaluate("intake_review", {"record_id": "SYN-202", "fraud_signals": ["mismatch"]})
    assert fraud.rule_id == "RULE-FRD-001"
    assert fraud.requires_human_veto is True
    assert fraud.autonomous_execution_allowed is False


def test_governance_monitor_detects_violations_and_verifies_hash_chain() -> None:
    monitor = GovernanceMonitor()
    assert monitor.inspect_operation("intake_check", {"record_id": "SYN-301"}) == []
    violations = monitor.inspect_operation(
        "financial_disbursement",
        {"record_id": "REAL-999", "demographic_bias_flag": True, "error": "schema_mismatch"},
        authorized=False,
    )
    assert "data_fabrication_or_non_synthetic_id" in violations
    assert "unauthorized_disbursement_attempt" in violations
    assert "potential_bias_detected" in violations
    assert "operational_error:schema_mismatch" in violations
    log = monitor.audit_log
    assert len(log) == 2
    assert log[0].previous_hash == "GENESIS"
    assert log[1].previous_hash == log[0].entry_hash
    assert log[1].severity == "critical"
    assert monitor.verify_chain() is True


def test_continuity_guard_retries_and_circuit_breaker() -> None:
    guard = ContinuityGuard(max_retries=2, failure_threshold=3)
    attempts = {"count": 0}
    def flaky_ok() -> str:
        attempts["count"] += 1
        if attempts["count"] < 2:
            raise RuntimeError("transient_error")
        return "recovered"
    recovered = guard.execute_safely(flaky_ok)
    assert recovered["status"] == "ok" and recovered["attempts"] == 2
    assert recovered["result"] == "recovered"
    def always_fail() -> None:
        raise RuntimeError("persistent_error")
    halted = guard.execute_safely(always_fail)
    assert halted["status"] == "halted"
    assert halted["circuit_breaker"] is True
    assert guard.circuit_breaker_open is True
    blocked = guard.execute_safely(lambda: "must_not_run")
    assert blocked["status"] == "halted" and blocked["attempts"] == 0
    unsafe = ContinuityGuard().execute_safely(lambda: "unsafe", is_safe=False)
    assert unsafe == {"status": "halted", "circuit_breaker": True, "attempts": 0}


def test_continuity_guard_rejects_unsafe_retry_configuration() -> None:
    with pytest.raises(ValueError):
        ContinuityGuard(max_retries=-1)
    with pytest.raises(ValueError):
        ContinuityGuard(failure_threshold=0)


def test_coordinator_supports_review_gated_and_halted_terminal_states() -> None:
    coordinator = AiCeoCoordinator()
    pending = coordinator.dispatch_task(
        "TASK-PENDING", "OPS-01", "triage_intake", "SYN-PENDING"
    )
    review = coordinator.update_status(pending.task_id, "completed_pending_veto")
    assert review.status == "completed_pending_veto"
    with pytest.raises(ValueError, match="Invalid task transition"):
        coordinator.update_status(pending.task_id, "completed")

    halted = coordinator.dispatch_task(
        "TASK-HALTED", "OPS-01", "triage_intake", "SYN-HALTED"
    )
    stopped = coordinator.update_status(halted.task_id, "halted")
    assert stopped.status == "halted"
    with pytest.raises(ValueError, match="Invalid task transition"):
        coordinator.update_status(halted.task_id, "running")
