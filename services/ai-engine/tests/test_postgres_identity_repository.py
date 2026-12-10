from contextlib import contextmanager

from jusoor_ai_engine.postgres_identity_repository import PostgresIdentityRepository


class FakeCursor:
    def __init__(self, rows=None, row=None):
        self.rows = rows or []
        self.row = row
        self.query = None
        self.params = None
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def execute(self, query, params):
        self.query = query
        self.params = params
    def fetchall(self):
        return self.rows
    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def cursor(self):
        return self.fake_cursor


def factory_for(cursor):
    calls = []
    def factory():
        calls.append(True)
        return FakeConnection(cursor)
    factory.calls = calls
    return factory


def test_membership_repository_maps_active_and_inactive_rows():
    cursor = FakeCursor(rows=[
        ("00000000-0000-4000-8000-000000000001",
         "10000000-0000-4000-8000-000000000001",
         "field_agent", "active"),
        ("00000000-0000-4000-8000-000000000001",
         "10000000-0000-4000-8000-000000000002",
         "reviewer", "suspended"),
    ])
    factory = factory_for(cursor)
    repo = PostgresIdentityRepository(factory)

    result = repo.list_for_subject("00000000-0000-4000-8000-000000000001")

    assert len(result) == 2
    assert result[0].active is True
    assert result[1].active is False
    assert result[1].organization_ref.endswith("0002")
    assert cursor.params == ("00000000-0000-4000-8000-000000000001",)
    assert "WHERE user_id = %s::uuid" in cursor.query
    assert factory.calls == [True]


def test_channel_binding_repository_returns_active_binding():
    cursor = FakeCursor(row=(
        "telegram", "bot-001", "a" * 64,
        "00000000-0000-4000-8000-000000000001", "active",
    ))
    repo = PostgresIdentityRepository(factory_for(cursor))

    result = repo.find_binding("telegram", "bot-001", "a" * 64)

    assert result is not None
    assert result.subject_ref.endswith("0001")
    assert result.active is True
    assert cursor.params == ("telegram", "bot-001", "a" * 64)
    assert "WHERE platform = %s" in cursor.query


def test_missing_binding_returns_none():
    repo = PostgresIdentityRepository(factory_for(FakeCursor(row=None)))
    assert repo.find_binding("telegram", "bot-001", "a" * 64) is None


def test_inactive_binding_is_not_marked_active():
    cursor = FakeCursor(row=(
        "telegram", "bot-001", "a" * 64,
        "00000000-0000-4000-8000-000000000001", "revoked",
    ))
    result = PostgresIdentityRepository(factory_for(cursor)).find_binding(
        "telegram", "bot-001", "a" * 64
    )
    assert result is not None
    assert result.active is False


def test_empty_identifiers_fail_closed_without_database_access():
    def forbidden_factory():
        raise AssertionError("database should not be touched")
    repo = PostgresIdentityRepository(forbidden_factory)

    assert repo.list_for_subject(" ") == []
    assert repo.find_binding("telegram", "", "a" * 64) is None


def test_identifiers_are_passed_as_parameters_not_interpolated():
    actor = "x' OR TRUE --"
    cursor = FakeCursor(row=None)
    repo = PostgresIdentityRepository(factory_for(cursor))

    repo.find_binding("telegram", "bot-001", actor)

    assert actor not in cursor.query
    assert cursor.params == ("telegram", "bot-001", actor)


def test_database_errors_propagate_to_fail_closed_resolver_boundary():
    class BrokenCursor(FakeCursor):
        def fetchall(self):
            raise RuntimeError("backend detail")
    repo = PostgresIdentityRepository(factory_for(BrokenCursor()))
    try:
        repo.list_for_subject("00000000-0000-4000-8000-000000000001")
    except RuntimeError as exc:
        assert str(exc) == "backend detail"
    else:
        raise AssertionError("expected repository failure")


def test_channel_binding_inventory_maps_metadata_and_supports_owner_filter():
    cursor = FakeCursor(rows=[
        ("00000000-0000-4000-8000-000000000001",
         "10000000-0000-4000-8000-000000000001",
         "20000000-0000-4000-8000-000000000001",
         "telegram", "bot-001", "a" * 64, "active",
         "20000000-0000-4000-8000-000000000002", None),
    ])
    repo = PostgresIdentityRepository(factory_for(cursor))

    result = repo.list_bindings_for_organization(
        "10000000-0000-4000-8000-000000000001",
        "20000000-0000-4000-8000-000000000001",
    )

    assert len(result) == 1
    assert result[0].binding_ref.endswith("0001")
    assert result[0].subject_ref.endswith("0001")
    assert result[0].actor_ref_hash == "a" * 64
    assert result[0].status == "active"
    assert cursor.params == (
        "20000000-0000-4000-8000-000000000001",
        "10000000-0000-4000-8000-000000000001",
    )
    assert "JOIN public.organization_memberships AS caller" in cursor.query
    assert "caller.status = 'active'" in cursor.query
    assert "caller.role = 'system_admin'" in cursor.query
    assert "ORDER BY b.created_at DESC" in cursor.query


def test_empty_binding_inventory_scope_fails_without_database_access():
    def forbidden_factory():
        raise AssertionError("database should not be touched")
    repo = PostgresIdentityRepository(forbidden_factory)

    assert repo.list_bindings_for_organization(" ", "user-1") == []
    assert repo.list_bindings_for_organization("org-1", " ") == []
