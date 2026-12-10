"""Provider-side reconciliation for ambiguous outbox outcomes.

This service never executes or retries an action. It asks an injected provider
adapter to look up the stable idempotency key and records only definitive
provider evidence. A missing/indeterminate lookup remains unknown.
"""
from __future__ import annotations

from typing import Protocol

from .execution_outbox import (
    ExecutionReconciliationResult,
    PostgresExecutionOutboxWorker,
)


class IdempotencyLookup(Protocol):
    def lookup_by_idempotency_key(
        self, *, idempotency_key: str
    ) -> ExecutionReconciliationResult: ...


def reconcile_execution(
    *, worker: PostgresExecutionOutboxWorker,
    provider: IdempotencyLookup,
    execution_ref: str,
    now,
) -> str:
    """Return reconciled, still_unknown, or not_found; never dispatch."""
    job = worker.load_unknown(execution_ref=execution_ref)
    if job is None:
        return "not_found"
    try:
        evidence = provider.lookup_by_idempotency_key(
            idempotency_key=job.idempotency_key
        )
    except Exception:
        return "still_unknown"
    if not isinstance(evidence, ExecutionReconciliationResult):
        return "still_unknown"
    if evidence.outcome not in {"confirmed_succeeded", "confirmed_failed"}:
        return "still_unknown"
    try:
        return (
            "reconciled"
            if worker.reconcile_unknown(job, now=now, result=evidence)
            else "still_unknown"
        )
    except Exception:
        return "still_unknown"
