"""Strict adapter boundary for downstream effects.

A production adapter must enforce idempotency_key in the same system and
transaction that creates the external effect. This wrapper only enforces the
Jusoor-side contract; it cannot prove a remote provider honors the key.
"""
from __future__ import annotations

from typing import Protocol

from .execution_outbox import ExecutionHandlerResult, ExecutionJob


class IdempotentEffectAdapter(Protocol):
    """Downstream port that deduplicates effects by a stable caller key."""

    def execute_once(
        self, *, idempotency_key: str, job: ExecutionJob
    ) -> ExecutionHandlerResult: ...


def build_idempotent_handler(adapter: IdempotentEffectAdapter):
    """Adapt a downstream port to the outbox worker without unsafe fallback."""
    execute_once = getattr(adapter, "execute_once", None)
    if not callable(execute_once):
        raise TypeError("downstream adapter must implement execute_once")

    def handle(job: ExecutionJob) -> ExecutionHandlerResult:
        if not isinstance(job, ExecutionJob):
            raise TypeError("job must be a trusted ExecutionJob")
        if not isinstance(job.idempotency_key, str) or not job.idempotency_key.strip():
            raise ValueError("a stable idempotency key is required")
        result = execute_once(
            idempotency_key=job.idempotency_key,
            job=job,
        )
        if not isinstance(result, ExecutionHandlerResult):
            raise TypeError("downstream adapter returned an invalid result")
        return result

    return handle
