from dataclasses import replace

import pytest

from jusoor_ai_engine.execution_outbox import (
    ExecutionHandlerResult,
    ExecutionJob,
)
from jusoor_ai_engine.idempotent_effect_adapter import build_idempotent_handler


def job(key="approval:synthetic-approval-01"):
    return ExecutionJob(
        execution_ref="synthetic-execution-01",
        approval_ref="synthetic-approval-01",
        organization_ref="synthetic-org-01",
        requester_ref="synthetic-user-01",
        action="submit_for_verification",
        record_ref="synthetic-case-01",
        intent_digest="a" * 64,
        idempotency_key=key,
        lease_token="synthetic-lease-01",
        attempt_count=1,
    )


class FakeIdempotentAdapter:
    def __init__(self):
        self.keys = {}
        self.calls = []

    def execute_once(self, *, idempotency_key, job):
        self.calls.append((idempotency_key, job.execution_ref))
        if idempotency_key not in self.keys:
            self.keys[idempotency_key] = ExecutionHandlerResult(
                succeeded=True, result_ref="synthetic-effect-01"
            )
        return self.keys[idempotency_key]


def test_adapter_receives_stable_key_and_returns_same_effect_on_retry():
    adapter = FakeIdempotentAdapter()
    handler = build_idempotent_handler(adapter)
    first = handler(job())
    retry = handler(replace(job(), attempt_count=2, lease_token="new-lease"))
    assert first == retry
    assert first.result_ref == "synthetic-effect-01"
    assert [call[0] for call in adapter.calls] == [
        "approval:synthetic-approval-01",
        "approval:synthetic-approval-01",
    ]


def test_adapter_without_execute_once_is_rejected():
    with pytest.raises(TypeError, match="execute_once"):
        build_idempotent_handler(object())


def test_missing_idempotency_key_fails_before_downstream_call():
    adapter = FakeIdempotentAdapter()
    handler = build_idempotent_handler(adapter)
    with pytest.raises(ValueError, match="idempotency key"):
        handler(replace(job(), idempotency_key=""))
    assert adapter.calls == []


def test_invalid_downstream_result_fails_closed():
    class BadAdapter:
        def execute_once(self, *, idempotency_key, job):
            return {"succeeded": True}

    with pytest.raises(TypeError, match="invalid result"):
        build_idempotent_handler(BadAdapter())(job())
