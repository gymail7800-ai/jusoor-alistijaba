import pytest

from jusoor_ai_engine.postgres_ai_task_queue_connection import make_queue_connection_factory


def test_connection_factory_requires_dsn_and_fixed_role():
    with pytest.raises(ValueError):
        make_queue_connection_factory("", role="jusoor_ai_task_worker")
    with pytest.raises(ValueError):
        make_queue_connection_factory("postgresql://localhost/test", role="postgres")


def test_connection_factory_sets_fixed_role_and_ssl(monkeypatch):
    class FakeConnection:
        def __init__(self):
            self.calls = []
            self.closed = False

        def execute(self, sql):
            self.calls.append(sql)
            if sql == "SELECT current_user":
                return self
            return self

        def fetchone(self):
            return ("jusoor_ai_task_worker",)

        def close(self):
            self.closed = True

    fake = FakeConnection()
    calls = {}

    def fake_connect(dsn, **kwargs):
        calls["dsn"] = dsn
        calls.update(kwargs)
        return fake

    import psycopg
    monkeypatch.setattr(psycopg, "connect", fake_connect)
    factory = make_queue_connection_factory(
        "postgresql://synthetic.invalid/test", role="jusoor_ai_task_worker"
    )
    assert factory() is fake
    assert fake.calls == ["SET LOCAL ROLE jusoor_ai_task_worker", "SELECT current_user"]
    assert calls["sslmode"] == "require"
    assert calls["connect_timeout"] == 8
