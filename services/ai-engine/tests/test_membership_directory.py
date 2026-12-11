from jusoor_ai_engine.humanitarian_governance import Role
from jusoor_ai_engine.membership_directory import ReadOnlyMembershipDirectory
from jusoor_ai_engine.server_authorization import Membership


class FakeCursor:
    def __init__(self, rows, *, fail_on_execute=None):
        self.rows = rows
        self.calls = []
        self.fail_on_execute = fail_on_execute

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, params):
        self.calls.append((query, params))
        if self.fail_on_execute == len(self.calls):
            raise RuntimeError("synthetic query failure")

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, rows, *, fail_on_execute=None):
        self.cursor_instance = FakeCursor(rows, fail_on_execute=fail_on_execute)
        self.closed = False
        self.committed = False
        self.rolled_back = False
        self.transaction_exit_exception = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.transaction_exit_exception = exc_type
        if exc_type is None:
            self.committed = True
        else:
            self.rolled_back = True
        return False

    def cursor(self):
        return self.cursor_instance

    def close(self):
        self.closed = True


USER = "00000000-0000-4000-8000-000000000001"
ORG = "00000000-0000-4000-8000-000000000002"
OTHER_ORG = "00000000-0000-4000-8000-000000000003"


def test_directory_uses_existing_organization_memberships_and_transaction_subject():
    connection = FakeConnection([(ORG, "reviewer", "active")])
    directory = ReadOnlyMembershipDirectory(lambda: connection)

    result = directory.get_active_membership(USER)

    assert result == Membership(ORG, Role.REVIEWER, active=True)
    subject_query, subject_params = connection.cursor_instance.calls[0]
    membership_query, membership_params = connection.cursor_instance.calls[1]
    assert "request.jwt.claim.sub" in subject_query
    assert subject_params == (USER,)
    assert "public.organization_memberships" in membership_query
    assert "organization_id" in membership_query
    assert "status = 'active'" in membership_query
    assert "jusoor_memberships" not in membership_query
    assert membership_params == (USER,)
    assert connection.committed is True
    assert connection.rolled_back is False
    assert connection.closed is True


def test_directory_rolls_back_and_closes_connection_when_query_fails():
    connection = FakeConnection(
        [(ORG, "reviewer", "active")],
        fail_on_execute=2,
    )

    result = ReadOnlyMembershipDirectory(lambda: connection).get_active_membership(USER)

    assert result is None
    assert len(connection.cursor_instance.calls) == 2
    assert connection.committed is False
    assert connection.rolled_back is True
    assert connection.closed is True


def test_database_roles_are_mapped_explicitly_to_least_privilege_api_roles():
    cases = [
        ("field_agent", Role.CASE_WORKER),
        ("reviewer", Role.REVIEWER),
        ("independent_auditor", Role.AUDITOR),
    ]
    for database_role, api_role in cases:
        connection = FakeConnection([(ORG, database_role, "active")])
        result = ReadOnlyMembershipDirectory(lambda: connection).get_active_membership(USER)
        assert result == Membership(ORG, api_role, active=True)
        assert connection.committed is True
        assert connection.closed is True


def test_system_admin_and_unmapped_roles_are_rejected_without_elevation():
    for database_role in ("system_admin", "donor", "procurement_officer",
                          "delivery_officer", "super_admin", "unknown"):
        connection = FakeConnection([(ORG, database_role, "active")])
        assert ReadOnlyMembershipDirectory(
            lambda: connection
        ).get_active_membership(USER) is None
        assert connection.committed is True
        assert connection.closed is True


def test_directory_rejects_multiple_active_organizations_as_ambiguous():
    connection = FakeConnection([
        (ORG, "reviewer", "active"),
        (OTHER_ORG, "field_agent", "active"),
    ])
    assert ReadOnlyMembershipDirectory(lambda: connection).get_active_membership(USER) is None
    assert connection.committed is True
    assert connection.closed is True


def test_directory_rejects_missing_or_invalid_subject_and_database_failure():
    assert ReadOnlyMembershipDirectory(lambda: FakeConnection([])).get_active_membership("bad") is None

    def broken_connection():
        raise RuntimeError("database unavailable")

    assert ReadOnlyMembershipDirectory(broken_connection).get_active_membership(USER) is None


def test_directory_does_not_accept_non_active_rows():
    connection = FakeConnection([(ORG, "reviewer", "suspended")])
    assert ReadOnlyMembershipDirectory(lambda: connection).get_active_membership(USER) is None
    assert connection.committed is True
    assert connection.closed is True


def test_directory_rejects_malformed_organization_uuid():
    connection = FakeConnection([("not-a-uuid", "reviewer", "active")])
    assert ReadOnlyMembershipDirectory(lambda: connection).get_active_membership(USER) is None
    assert connection.committed is True
    assert connection.closed is True
