"""Tenant-scoped, read-only execution status repository."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable
from uuid import UUID


@dataclass(frozen=True)
class ExecutionStatusRecord:
    execution_ref: str
    status: str


class PostgresExecutionStatusRepository:
    """Reads only the caller-owned status row through a dedicated reader role."""

    def __init__(self, connection_factory: Callable[[], Any]) -> None:
        if not callable(connection_factory):
            raise TypeError("connection_factory must be callable")
        self._connection_factory = connection_factory

    def get_for_requester(
        self, *, execution_ref: str, organization_ref: str, requester_ref: str,
    ) -> ExecutionStatusRecord | None:
        try:
            execution_id = str(UUID(execution_ref))
            organization_id = str(UUID(organization_ref))
            requester_id = str(UUID(requester_ref))
        except (ValueError, TypeError, AttributeError):
            return None
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT id, status
                       FROM public.gateway_execution_outbox
                       WHERE id = %s AND organization_id = %s
                         AND requester_user_id = %s""",
                    (execution_id, organization_id, requester_id),
                )
                row = cur.fetchone()
                if row is None:
                    return None
                return ExecutionStatusRecord(
                    execution_ref=str(row[0]), status=row[1]
                )
