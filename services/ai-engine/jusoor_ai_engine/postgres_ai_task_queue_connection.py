"""Server-only PostgreSQL connection factories for the internal AI queue.

The DSN is supplied by the runtime secret manager. Only fixed, reviewed
NOLOGIN roles may be assumed; role names are never caller-controlled.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

_ALLOWED_ROLES = frozenset({"jusoor_ai_task_producer", "jusoor_ai_task_worker"})


def make_queue_connection_factory(
    dsn: str, *, role: str, application_name: str = "jusoor-ai-queue"
) -> Callable[[], Any]:
    if role not in _ALLOWED_ROLES:
        raise ValueError("unsupported queue database role")
    if not isinstance(dsn, str) or not dsn.strip():
        raise ValueError("queue database DSN is required")
    if not isinstance(application_name, str) or not application_name.replace("-", "").isalnum():
        raise ValueError("invalid application name")

    def connect() -> Any:
        import psycopg

        conn = psycopg.connect(
            dsn,
            sslmode="require",
            connect_timeout=8,
            application_name=application_name,
        )
        try:
            # SET LOCAL is transaction-scoped and safe with transaction poolers.
            conn.execute(f"SET LOCAL ROLE {role}")
            actual_role = conn.execute("SELECT current_user").fetchone()[0]
            if actual_role != role:
                raise RuntimeError("database did not assume the requested least-privilege role")
            return conn
        except Exception:
            conn.close()
            raise

    return connect
