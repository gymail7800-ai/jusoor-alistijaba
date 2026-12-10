from datetime import datetime, timezone

from jusoor_ai_engine.execution_outbox import (
    ExecutionJob,
    ExecutionReconciliationResult,
    PostgresExecutionOutboxWorker,
)
from jusoor_ai_engine.execution_reconciliation import reconcile_execution


NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)


class FakeWorker:
    def __init__(self, job):
        self.job = job
        self.calls = []

    def load_unknown(self, *, execution_ref):
        self.calls.append(("load", execution_ref))
        return self.job

    def reconcile_unknown(self, job, *, now, result):
        self.calls.append(("reconcile", job.idempotency_key, result.outcome))
        return True


class FakeProvider:
    def __init__(self, result):
        self.result = result
        self.keys = []

    def lookup_by_idempotency_key(self, *, idempotency_key):
        self.keys.append(idempotency_key)
        return self.result


def sample_job():
    return ExecutionJob(
        execution_ref="synthetic-execution-01",
        approval_ref="synthetic-approval-01",
        organization_ref="synthetic-org-01",
        requester_ref="synthetic-user-01",
        action="submit_for_verification",
        record_ref="synthetic-case-01",
        intent_digest="a" * 64,
        idempotency_key="approval:synthetic-approval-01",
        lease_token="reconciliation",
        attempt_count=1,
    )


def test_definitive_provider_success_is_recorded_by_stable_key():
    worker = FakeWorker(sample_job())
    provider = FakeProvider(ExecutionReconciliationResult(
        outcome="confirmed_succeeded", result_ref="provider-effect-01"
    ))
    assert reconcile_execution(
        worker=worker, provider=provider,
        execution_ref="synthetic-execution-01", now=NOW,
    ) == "reconciled"
    assert provider.keys == ["approval:synthetic-approval-01"]
    assert worker.calls[-1] == (
        "reconcile", "approval:synthetic-approval-01", "confirmed_succeeded"
    )


def test_provider_not_found_does_not_authorize_redispatch():
    worker = FakeWorker(sample_job())
    provider = FakeProvider(ExecutionReconciliationResult(outcome="not_found"))
    assert reconcile_execution(
        worker=worker, provider=provider,
        execution_ref="synthetic-execution-01", now=NOW,
    ) == "still_unknown"
    assert len(worker.calls) == 1


def test_provider_error_or_invalid_evidence_fails_closed():
    class BrokenProvider:
        def lookup_by_idempotency_key(self, *, idempotency_key):
            raise RuntimeError("private provider error")

    worker = FakeWorker(sample_job())
    assert reconcile_execution(
        worker=worker, provider=BrokenProvider(),
        execution_ref="synthetic-execution-01", now=NOW,
    ) == "still_unknown"
    assert len(worker.calls) == 1


def test_missing_execution_does_not_query_provider():
    worker = FakeWorker(None)
    provider = FakeProvider(ExecutionReconciliationResult(outcome="not_found"))
    assert reconcile_execution(
        worker=worker, provider=provider,
        execution_ref="missing", now=NOW,
    ) == "not_found"
    assert provider.keys == []



def test_reconciliation_rejects_invalid_provider_result_reference_before_db():
    worker = PostgresExecutionOutboxWorker(lambda: None)
    job = sample_job()
    try:
        worker.reconcile_unknown(
            job, now=NOW,
            result=ExecutionReconciliationResult(
                outcome="confirmed_succeeded", result_ref="x" * 161
            ),
        )
    except ValueError as exc:
        assert "result_ref" in str(exc)
    else:
        raise AssertionError("oversized provider result_ref must be rejected")


def test_reconciliation_rejects_non_string_failure_code_before_db():
    worker = PostgresExecutionOutboxWorker(lambda: None)
    job = sample_job()
    try:
        worker.reconcile_unknown(
            job, now=NOW,
            result=ExecutionReconciliationResult(
                outcome="confirmed_failed", error_code=123
            ),
        )
    except ValueError as exc:
        assert "error_code" in str(exc)
    else:
        raise AssertionError("non-string provider error_code must be rejected")
