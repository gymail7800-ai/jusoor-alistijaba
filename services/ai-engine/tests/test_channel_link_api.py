from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from jusoor_ai_engine.channel_link_api import create_channel_link_router


class Verifier:
    def verify(self, token):
        if token != "good-jwt":
            return None
        return SimpleNamespace(subject_ref="user-1")


class Memberships:
    def __init__(self, records):
        self.records = records

    def list_for_subject(self, subject_ref):
        return [r for r in self.records if r.subject_ref == subject_ref]


class LinkService:
    def __init__(self):
        self.issued = []

    def issue(self, account, *, platform, bot_ref):
        self.issued.append((account, platform, bot_ref))
        return "single-use-challenge-value"


def membership(active=True, org="org-1", subject="user-1"):
    return SimpleNamespace(
        subject_ref=subject, organization_ref=org,
        role="field_agent", active=active,
    )


def client(records):
    service = LinkService()
    app = FastAPI()
    app.include_router(create_channel_link_router(
        token_verifier=Verifier(),
        memberships=Memberships(records),
        link_service=service,
        allowed_bots=frozenset({("telegram", "bot-main")}),
    ))
    return TestClient(app), service


def payload(org="org-1", bot="bot-main"):
    return {"platform": "telegram", "bot_ref": bot, "organization_ref": org}


def test_authenticated_active_member_can_issue_challenge_for_own_org():
    app, service = client([membership()])
    response = app.post(
        "/internal/channel-links", headers={"Authorization": "Bearer good-jwt"},
        json=payload(),
    )
    assert response.status_code == 200
    assert response.json()["challenge"] == "single-use-challenge-value"
    assert response.json()["expires_in_seconds"] == 300
    account, platform, bot_ref = service.issued[0]
    assert account.subject_ref == "user-1"
    assert account.organization_ref == "org-1"
    assert account.membership_active is True
    assert platform == "telegram" and bot_ref == "bot-main"


def test_invalid_bearer_is_rejected_without_issuing_challenge():
    app, service = client([membership()])
    response = app.post(
        "/internal/channel-links", headers={"Authorization": "Bearer bad"},
        json=payload(),
    )
    assert response.status_code == 401
    assert service.issued == []


def test_inactive_membership_cannot_issue_challenge():
    app, service = client([membership(active=False)])
    response = app.post(
        "/internal/channel-links", headers={"Authorization": "Bearer good-jwt"},
        json=payload(),
    )
    assert response.status_code == 403
    assert service.issued == []


def test_client_cannot_issue_for_another_organization():
    app, service = client([membership(org="org-1")])
    response = app.post(
        "/internal/channel-links", headers={"Authorization": "Bearer good-jwt"},
        json=payload(org="org-attacker"),
    )
    assert response.status_code == 403
    assert service.issued == []


def test_non_allowlisted_bot_is_not_disclosed_or_used():
    app, service = client([membership()])
    response = app.post(
        "/internal/channel-links", headers={"Authorization": "Bearer good-jwt"},
        json=payload(bot="unknown-bot"),
    )
    assert response.status_code == 404
    assert service.issued == []


def test_duplicate_membership_records_fail_closed():
    app, service = client([membership(), membership()])
    response = app.post(
        "/internal/channel-links", headers={"Authorization": "Bearer good-jwt"},
        json=payload(),
    )
    assert response.status_code == 403
    assert service.issued == []
