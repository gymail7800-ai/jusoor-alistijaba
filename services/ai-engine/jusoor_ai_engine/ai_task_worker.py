"""Bounded worker orchestration; handlers are injected and side effects are absent."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from hashlib import sha256
import json
from typing import Any

from .autonomous_core import AiCeoCoordinator
from .postgres_ai_task_queue import ClaimedAITask, PostgresAITaskQueueRepository

TaskHandler = Callable[[ClaimedAITask], str]


class AITaskWorker:
    def __init__(
        self,
        repository: PostgresAITaskQueueRepository,
        handlers: Mapping[str, TaskHandler],
        *,
        worker_ref: str,
        lease_seconds: int = 60,
    ) -> None:
        if not handlers or any(not callable(handler) for handler in handlers.values()):
            raise ValueError("at least one explicit task handler is required")
        PostgresAITaskQueueRepository._validate_worker(worker_ref)
        PostgresAITaskQueueRepository._validate_lease(lease_seconds)
        self._repository = repository
        self._handlers = dict(handlers)
        self._worker_ref = worker_ref
        self._lease_seconds = lease_seconds

    def process_one(self) -> str:
        task = self._repository.claim_one(
            self._worker_ref, lease_seconds=self._lease_seconds
        )
        if task is None:
            return "empty"
        handler = self._handlers.get(task.task_type)
        if handler is None or task.payload.get("data_classification") != "synthetic":
            changed = self._repository.retry(
                task.task_id, task.lease_token, self._worker_ref, "invalid_task"
            )
            return "dead_letter" if changed == "dead_letter" else "blocked"
        try:
            result_ref = handler(task)
            if not isinstance(result_ref, str) or not result_ref or len(result_ref) > 180:
                raise ValueError("handler must return a bounded opaque result reference")
        except Exception:
            changed = self._repository.retry(
                task.task_id, task.lease_token, self._worker_ref, "worker_unavailable"
            )
            return "retry_scheduled" if changed == "retry_wait" else "dead_letter"
        completed = self._repository.complete(
            task.task_id, task.lease_token, self._worker_ref, result_ref=result_ref
        )
        return "completed" if completed else "lease_lost"


def synthetic_dispatch_handler(task: ClaimedAITask) -> str:
    """Exercise the six-department coordinator using synthetic references only."""
    payload = task.payload
    if payload.get("data_classification") != "synthetic":
        raise ValueError("synthetic data classification required")
    coordinator = AiCeoCoordinator()
    result = coordinator.dispatch_task(
        task_id=str(task.task_id),
        department=str(payload.get("department", "")),
        action=str(payload.get("action", "")),
        record_id=str(payload.get("record_ref", "")),
        payload={"data_classification": "synthetic"},
    )
    canonical = json.dumps(
        {
            "task_id": result.task_id,
            "department": result.department,
            "action": result.action,
            "record_id": result.record_id,
            "status": result.status,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return "sha256:" + sha256(canonical.encode("utf-8")).hexdigest()
