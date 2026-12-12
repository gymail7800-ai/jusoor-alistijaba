"""Opt-in development worker entrypoint. Disabled unless explicitly enabled."""
from __future__ import annotations

import logging
import os
import time
from uuid import uuid4

from .ai_task_worker import AITaskWorker, synthetic_dispatch_handler
from .postgres_ai_task_queue import PostgresAITaskQueueRepository
from .postgres_ai_task_queue_connection import make_queue_connection_factory

_LOG = logging.getLogger("jusoor.ai.queue")


def build_worker() -> AITaskWorker:
    if os.getenv("AI_QUEUE_WORKER_ENABLED", "false").strip().lower() != "true":
        raise RuntimeError("AI queue worker is disabled")
    dsn = os.getenv("JUSOOR_AI_QUEUE_WORKER_DSN", "").strip()
    if not dsn:
        raise RuntimeError("dedicated worker DSN is not configured")
    worker_ref = os.getenv("JUSOOR_AI_QUEUE_WORKER_REF", "").strip() or f"worker-{uuid4().hex[:16]}"
    connection_factory = make_queue_connection_factory(
        dsn, role="jusoor_ai_task_worker", application_name="jusoor-ai-worker"
    )
    repository = PostgresAITaskQueueRepository(connection_factory)
    return AITaskWorker(
        repository,
        {"jusoor.agent.dispatch": synthetic_dispatch_handler},
        worker_ref=worker_ref,
        lease_seconds=60,
    )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Jusoor internal AI task worker")
    parser.add_argument("--once", action="store_true", help="process at most one task")
    parser.add_argument("--poll-seconds", type=float, default=3.0)
    args = parser.parse_args()
    if not 0.5 <= args.poll_seconds <= 60:
        raise SystemExit("--poll-seconds must be between 0.5 and 60")
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    worker = build_worker()
    while True:
        outcome = "error"
        try:
            outcome = worker.process_one()
            _LOG.info("queue worker outcome=%s", outcome)
        except KeyboardInterrupt:
            _LOG.info("queue worker stopped")
            return
        except Exception:
            # Never log exception text: DB errors may contain connection metadata.
            _LOG.error("queue worker cycle failed")
            if args.once:
                raise SystemExit(1)
        if args.once:
            return
        if outcome in {"empty", "error"}:
            time.sleep(args.poll_seconds)


if __name__ == "__main__":
    main()
