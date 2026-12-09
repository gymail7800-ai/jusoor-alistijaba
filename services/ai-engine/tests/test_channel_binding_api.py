from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from jusoor_ai_engine.channel_binding_api import create_channel_binding_router


NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


class Verifier:
    def verify(self, token):
        if token not in {"member-jwt", "admin-jwt", "other-jwt", "inactive-jwt"}:
            return None
        subject = {
            "member-jwt": "user-1",
            "admin-jwt": "admin-1",
            "other-jwt": "user-2",
            "inactive-jwt": "user-inactive",
        }[token]
        return SimpleNamespace(subject_ref=subject)


class Memberships:
    def __init__(self):
        self.records = [
            SimpleNamespace(subject_ref="user-1", organization_ref="org-1",
                            role="field_agent", active=True),
            SimpleNamespace(subject_ref="admin-1", organization_ref="org-1",
                            role="system_admin", active=True),
            SimpleNamespace(subject_ref="user-2", organization_ref="org-1",
                            role="field_agent", active=True),
            SimpleNamespace(subject_ref="user-inactive", organization_ref="org-1",
                            role="field_agent", active=False),
        ]

    def list_for_subject(self, subject_ref):
        return [item for item in self.records if item.subject_ref == subject_ref]


def binding(ref="binding-1", owner="user-1", status="active"):
    return SimpleNamespace(
        binding_ref=ref, organization_ref="org-1", subject_ref=owner,
        platform="telegram", bot_ref="bot-main",
        actor_ref_hash="a" * 64, status=status, activated_at=NOW,
    )


class BindingReader:
    def __init__(self, records):
        self.records = records

    def list_bindings_for_organization(self, organization_ref, requester_ref):
        if requester_ref == "admin-1":
            return [
                item for item in self.records
                if item.organization_ref == organization_ref
            ]
        return [
            item for item in self.records
            if item.organization_ref == organization_ref
            and item.subject_ref == requester_ref
        ]


class LifecycleWriter:
    def __init__(self, records):
        self.records = {item.binding_ref: item for item in records}
        self.revocations = []

    def get_binding(self, binding_ref):
        return self.records.get(binding_ref)

    def revoke_binding(self, binding_ref, event):
        item = self.records[binding_ref]
        self.revocations.append(event)
        result = binding(
            ref=item.binding_ref, owner=item.subject_ref, status="revoked"
        )
        result.organization_ref = item.organization_ref
        self.records[binding_ref] = result
        return result


def client(records=None):
    records = records or [binding(), binding("binding-2", "user-2")]
    writer = LifecycleWriter(records)
    app = FastAPI()
    app.include_router(create_channel_binding_router(
        token_verifier=Verifier(),
        memberships=Memberships(),
        binding_reader=BindingReader(records),
        lifecycle_writer=writer,
    ))
    return TestClient(app), writer


def auth(token="member-jwt"):
    return {"Authorization": f"Bearer {token}"}


def test_member_lists_only_own_bindings_and_response_hides_actor_hash():
    app, _ = client()
    response = app.get(
        "/internal/channel-bindings?organization_ref=org-1", headers=auth()
    )
    assert response.status_code == 200
    body = response.json()
    assert [item["binding_ref"] for item in body["items"]] == ["binding-1"]
    assert body["items"][0]["is_mine"] is True
    assert "actor_ref_hash" not in response.text
    assert "user-1" not in response.text


def test_org_admin_can_list_all_bindings_without_exposing_subject_refs():
    app, _ = client()
    response = app.get(
        "/internal/channel-bindings?organization_ref=org-1",
        headers=auth("admin-jwt"),
    )
    assert response.status_code == 200
    assert {item["binding_ref"] for item in response.json()["items"]} == {
        "binding-1", "binding-2"
    }
    assert "actor_ref_hash" not in response.text
    assert "user-2" not in response.text


def test_inactive_membership_cannot_list_bindings():
    app, _ = client()
    response = app.get(
        "/internal/channel-bindings?organization_ref=org-1",
        headers=auth("inactive-jwt"),
    )
    assert response.status_code == 403


def test_owner_can_revoke_own_binding_and_audit_reason_is_user_request():
    app, writer = client()
    response = app.delete("/internal/channel-bindings/binding-1", headers=auth())
    assert response.status_code == 200
    assert response.json() == {
        "binding_ref": "binding-1", "status": "revoked"
    }
    assert len(writer.revocations) == 1
    event = writer.revocations[0]
    assert event.action == "channel_binding_revoked"
    assert event.actor_ref == "user-1" and event.target_ref == "user-1"
    assert event.reason_code == "user_request"


def test_org_admin_can_revoke_another_members_binding():
    app, writer = client()
    response = app.delete(
        "/internal/channel-bindings/binding-2", headers=auth("admin-jwt")
    )
    assert response.status_code == 200
    assert writer.revocations[0].actor_ref == "admin-1"
    assert writer.revocations[0].target_ref == "user-2"
    assert writer.revocations[0].reason_code == "administrative_cleanup"


def test_other_member_cannot_revoke_binding_and_resource_is_not_disclosed():
    app, writer = client()
    response = app.delete(
        "/internal/channel-bindings/binding-2", headers=auth()
    )
    assert response.status_code == 404
    assert writer.revocations == []


def test_revoked_binding_cannot_be_revoked_again():
    app, writer = client([binding(status="revoked")])
    response = app.delete("/internal/channel-bindings/binding-1", headers=auth())
    assert response.status_code == 409
    assert writer.revocations == []


def test_invalid_bearer_is_rejected():
    app, writer = client()
    response = app.get(
        "/internal/channel-bindings?organization_ref=org-1",
        headers=auth("bad-jwt"),
    )
    assert response.status_code == 401
    assert writer.revocations == []
