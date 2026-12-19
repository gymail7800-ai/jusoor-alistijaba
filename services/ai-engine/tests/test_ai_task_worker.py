from uuid import uuid4

from jusoor_ai_engine.ai_task_worker import AITaskWorker
from jusoor_ai_engine.postgres_ai_task_queue import ClaimedAITask


class FakeRepository:
    def __init__(self, task):
        self.task = task
        self.completed = []
        self.retried = []
        self.dead_lettered = []

    def dead_letter(self, task_id, lease_token, worker_ref, error_code):
        self.dead_lettered.append((task_id, lease_token, worker_ref, error_code))
        return True

    def claim_one(self, worker_ref, *, lease_seconds):
        return self.task

    def complete(self, task_id, lease_token, worker_ref, *, result_ref=None):
        self.completed.append((task_id, lease_token, worker_ref, result_ref))
        return True

    def retry(self, task_id, lease_token, worker_ref, error_code):
        self.retried.append((task_id, lease_token, worker_ref, error_code))
        return "retry_wait"


def task(payload=None, task_type="jusoor.agent.dispatch"):
    return ClaimedAITask(
        task_id=uuid4(),
        task_type=task_type,
        payload=payload or {
            "data_classification": "synthetic",
            "record_ref": "SYN-QUEUE-001",
            "department": "OPS-01",
            "action": "review_registration",
        },
        attempt_count=1,
        lease_token=uuid4(),
        worker_ref="test-worker",
    )


def test_worker_completes_explicit_synthetic_handler():
    repo = FakeRepository(task())
    worker = AITaskWorker(
        repo, {"jusoor.agent.dispatch": lambda claimed: "sha256:synthetic-result"},
        worker_ref="test-worker",
    )
    assert worker.process_one() == "completed"
    assert repo.completed[0][3] == "sha256:synthetic-result"


def test_worker_blocks_unknown_or_non_synthetic_tasks():
    repo = FakeRepository(task({"data_classification": "real"}))
    worker = AITaskWorker(
        repo, {"jusoor.agent.dispatch": lambda claimed: "sha256:synthetic-result"},
        worker_ref="test-worker",
    )
    assert worker.process_one() == "dead_letter"
    assert repo.dead_lettered[0][3] == "invalid_task"


def test_worker_retries_failed_handler_without_logging_details():
    repo = FakeRepository(task())
    def fail(_task):
        raise RuntimeError("private synthetic error")
    worker = AITaskWorker(repo, {"jusoor.agent.dispatch": fail}, worker_ref="test-worker")
    assert worker.process_one() == "retry_scheduled"
    assert repo.retried[0][3] == "worker_unavailable"
