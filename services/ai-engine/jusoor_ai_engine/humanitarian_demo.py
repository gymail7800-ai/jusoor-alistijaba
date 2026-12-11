"""Synthetic-only humanitarian response pilot.

All records are fictional fixtures. This module has no persistence, external
integrations, free-text intake, or real-person data collection.
"""
from __future__ import annotations

from copy import deepcopy

DEMO_CASES = [
    {
        "case_id": "DEMO-ADN-0001",
        "record_type": "synthetic",
        "status": "under_review",
        "area": {"governorate": "عدن", "district": "منطقة تجريبية"},
        "household": {"size": 5, "children": 2, "older_people": 1, "persons_with_disability": 0},
        "consent": {"demo_only": True, "real_data": False},
        "needs": [
            {"category": "shelter", "level": "high", "verified": False},
            {"category": "food", "level": "medium", "verified": False},
            {"category": "water", "level": "high", "verified": False},
        ],
        "assessment": {"status": "pending_human_review", "automated_decision": False},
        "referrals": [
            {"referral_id": "DREF-001", "service": "shelter_support", "status": "draft", "sent": False}
        ],
        "assistance": [
            {"item": "emergency_shelter_kit", "status": "proposed", "delivered": False}
        ],
        "next_action": "مراجعة بشرية للبيانات التجريبية والتحقق من الاحتياج قبل أي إحالة.",
    },
    {
        "case_id": "DEMO-IBB-0002",
        "record_type": "synthetic",
        "status": "awaiting_documents",
        "area": {"governorate": "إب", "district": "منطقة تجريبية"},
        "household": {"size": 3, "children": 1, "older_people": 0, "persons_with_disability": 1},
        "consent": {"demo_only": True, "real_data": False},
        "needs": [
            {"category": "health_access", "level": "high", "verified": False},
            {"category": "food", "level": "low", "verified": False},
        ],
        "assessment": {"status": "incomplete", "automated_decision": False},
        "referrals": [
            {"referral_id": "DREF-002", "service": "health_information", "status": "draft", "sent": False}
        ],
        "assistance": [
            {"item": "food_support", "status": "pending_review", "delivered": False}
        ],
        "next_action": "استكمال مراجعة بشرية تجريبية دون طلب أو تخزين وثائق حقيقية.",
    },
]

DEMO_AUDIT = [
    {"event_id": "DAUD-001", "case_id": "DEMO-ADN-0001", "event": "synthetic_fixture_loaded", "actor": "demo_system"},
    {"event_id": "DAUD-002", "case_id": "DEMO-IBB-0002", "event": "synthetic_fixture_loaded", "actor": "demo_system"},
]


def get_demo_overview() -> dict:
    cases = deepcopy(DEMO_CASES)
    return {
        "mode": "synthetic_demo",
        "real_person_data": False,
        "persistence_enabled": False,
        "external_actions_performed": False,
        "automated_eligibility_decisions": False,
        "human_review_required": True,
        "case_count": len(cases),
        "cases_by_status": {
            status: sum(case["status"] == status for case in cases)
            for status in sorted({case["status"] for case in cases})
        },
        "needs_summary": {
            category: sum(
                need["category"] == category
                for case in cases for need in case["needs"]
            )
            for category in sorted({
                need["category"] for case in cases for need in case["needs"]
            })
        },
        "cases": cases,
        "audit_events": deepcopy(DEMO_AUDIT),
    }


def get_demo_case(case_id: str) -> dict | None:
    for case in DEMO_CASES:
        if case["case_id"] == case_id:
            return deepcopy(case)
    return None
