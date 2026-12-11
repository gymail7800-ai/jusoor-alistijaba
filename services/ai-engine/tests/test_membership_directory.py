from contextlib import contextmanager
from uuid import UUID

from jusoor_ai_engine.humanitarian_governance import Role
from jusoor_ai_engine.membership_directory import ReadOnlyMembershipDirectory
from jusoor_ai_engine.server_authorization import Membership


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, params):
        self.calls.append((query, params))

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, rows):
        self.cursor_instance = FakeCursor(rows)
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return self.cursor_instance

    def close(self):
        self.closed = True


USER = "00000000-0000-4000-8000-000000000001"
TENANT = "00000000-0000-4000-8000-000000000002"


def test_directory_sets_transaction_local_subject_and_returns_active_membership():
    connection = FakeConnection([(TENANT, "reviewer", True)])
    directory = ReadOnlyMembershipDirectory(lambda: connection)

    result = directory.get_active_membership(USER)

    assert result == Membership(TENANT, Role.REVIEWER, active=True)
    assert connection.cursor_instance.calls[0][1] == (USER,)
    assert connection.cursor_instance.calls[1][1] == (USER,)
    assert "request.jwt.claim.sub" in connection.cursor_instance.calls[0][0]
    assert connection.closed is True


def test_directory_rejects_multiple_active_memberships_as_ambiguous():
    connection = FakeConnection([
        (TENANT, "reviewer", True),
        ("00000000-0000-4000-8000-000000000003", "case_worker", True),
    ])
    assert ReadOnlyMembershipDirectory(lambda: connection).get_active_membership(USER) is None


def test_directory_fails_closed_for_invalid_subject_role_or_database_failure():
    assert ReadOnlyMembershipDirectory(lambda: FakeConnection([])).get_active_membership("bad") is None
    assert ReadOnlyMembershipDirectory(
        lambda: FakeConnection([(TENANT, "super_admin", True)])
    ).get_active_membership(USER) is None

    def broken_connection():
        raise RuntimeError("database unavailable")

    assert ReadOnlyMembershipDirectory(broken_connection).get_active_membership(USER) is None


def test_directory_does_not_accept_inactive_rows():
    connection = FakeConnection([(TENANT, "reviewer", False)])
    assert ReadOnlyMembershipDirectory(lambda: connection).get_active_membership(USER) is None
