"""Proposed deny-by-default role capability matrix for Jusoor V3.

This is a testable design artifact, NOT an authentication or authorization
boundary. Enforcement must be implemented server-side and in database policies.
"""
from typing import Literal

Role = Literal[
    "system_admin",
    "field_agent",
    "reviewer",
    "donor",
    "procurement_officer",
    "delivery_officer",
    "independent_auditor",
    "ai_agent",
]

Action = Literal[
    "manage_members",
    "manage_system_settings",
    "create_draft",
    "update_own_draft",
    "submit_for_verification",
    "upload_evidence",
    "view_assigned_record",
    "view_verification_queue",
    "verify_gap",
    "approve_publication",
    "request_correction",
    "view_public_opportunities",
    "submit_funding_pledge",
    "view_own_pledges",
    "view_approved_requests",
    "submit_supplier_offer",
    "compare_supplier_offers",
    "record_delivery_evidence",
    "submit_delivery_for_review",
    "read_audit_metadata",
    "read_authorized_reports",
    "read_synthetic_or_deidentified_input",
    "submit_advisory_draft",
]

ROLE_CAPABILITIES: dict[str, frozenset[str]] = {
    "system_admin": frozenset({
        "manage_members",
        "manage_system_settings",
    }),
    "field_agent": frozenset({
        "create_draft",
        "update_own_draft",
        "submit_for_verification",
        "upload_evidence",
        "view_assigned_record",
    }),
    "reviewer": frozenset({
        "view_verification_queue",
        "verify_gap",
        "approve_publication",
        "request_correction",
    }),
    "donor": frozenset({
        "view_public_opportunities",
        "submit_funding_pledge",
        "view_own_pledges",
    }),
    "procurement_officer": frozenset({
        "view_approved_requests",
        "submit_supplier_offer",
        "compare_supplier_offers",
    }),
    "delivery_officer": frozenset({
        "record_delivery_evidence",
        "submit_delivery_for_review",
    }),
    "independent_auditor": frozenset({
        "read_audit_metadata",
        "read_authorized_reports",
    }),
    "ai_agent": frozenset({
        "read_synthetic_or_deidentified_input",
        "submit_advisory_draft",
    }),
}


def can_perform(role: str, action: str) -> bool:
    """Return whether the proposed matrix grants a capability; deny by default."""
    return action in ROLE_CAPABILITIES.get(role, frozenset())
