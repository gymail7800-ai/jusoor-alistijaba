"""Least-privilege enqueue adapter for synthetic internal AI tasks."""
from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

_TASK_TYPE = "jusoor.agent.dispatch"
_TASK_KEY = re.compile(r"^[A-Za-z0-9._:-]{8,180}$")
_ACTION = re.compile(r"^[a-z][a-z0-9_.-]{1,79}$")
_DEPARTMENTS = frozenset({"OPS-01", "UX-02", "DATA-03", "REV-04", "FIELD-05", "QA-06"})
_PAYLOAD_KEYS = frozenset({"data_classification", "record_ref", "department", "action"})


@dataclass(frozen=True)
class EnqueuedAITask:
    task_id: UUID
    status: str
    created: bool


class PostgresAITaskQueueProducer:
    """Enqueue with an idempotency key; never accepts beneficiary PII."""

    def __init__(self, connection_factory: Callable[[], Any]) -> None:
        if not callable(connection_factory):
            raise TypeError("connection_factory must be callable")
        self._connection_factory = connection_factory

    @staticmethod
    def validate_task(task_type: str, idempotency_key: str, payload: Mapping[str, Any]) -> None:
        if task_type != _TASK_TYPE:
            raise ValueError("unsupported task type")
        if not isinstance(idempotency_key, str) or not _TASK_KEY.fullmatch(idempotency_key):
            raise ValueError("invalid idempotency key")
        if not isinstance(payload, Mapping) or set(payload) != _PAYLOAD_KEYS:
            raise ValueError("payload must contain only the approved synthetic dispatch fields")
        if payload.get("data_classification") != "synthetic":
            raise ValueError("only synthetic queue payloads are enabled in this phase")
        record_ref = payload.get("record_ref")
        if not isinstance(record_ref, str) or not re.fullmatch(r"SYN-[A-Za-z0-9-]{3,80}", record_ref):
            raise ValueError("record_ref must be a synthetic SYN- reference")
        department = payload.get("department")
        if not isinstance(department, str) or department not in _DEPARTMENTS:
            raise ValueError("unknown department")
        action = payload.get("action")
        if not isinstance(action, str) or not _ACTION.fullmatch(action):
            raise ValueError("invalid action code")
        if len(json.dumps(dict(payload), separators=(",", ":"), ensure_ascii=True).encode("utf-8")) > 32768:
            raise ValueError("payload is too large")

    def enqueue(
        self, task_type: str, idempotency_key: str, payload: Mapping[str, Any],
        *, max_attempts: int = 5,
    ) -> EnqueuedAITask:
        self.validate_task(task_type, idempotency_key, payload)
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 20:
            raise ValueError("max_attempts must be between 1 and 20")
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO public.jusoor_ai_tasks
                         (task_type,idempotency_key,payload,max_attempts)
                       VALUES (%s,%s,%s::jsonb,%s)
                       ON CONFLICT (idempotency_key) DO NOTHING
                       RETURNING id,status""",
                    (task_type, idempotency_key, json.dumps(dict(payload)), max_attempts),
                )
                row = cur.fetchone()
                created = row is not None
                if row is None:
                    cur.execute(
                        "SELECT id,status FROM public.jusoor_ai_tasks WHERE idempotency_key=%s",
                        (idempotency_key,),
                    )
                    row = cur.fetchone()
                if row is None:
                    raise RuntimeError("idempotent queue insert could not be resolved")
                task_id, status = row
                if created:
                    cur.execute(
                        """INSERT INTO public.jusoor_ai_task_events
                             (task_id,event_type,attempt_number)
                           VALUES (%s,'enqueued',0)""",
                        (task_id,),
                    )
                return EnqueuedAITask(task_id=task_id, status=status, created=created)
