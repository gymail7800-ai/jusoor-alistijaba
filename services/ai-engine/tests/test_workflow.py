import pytest

from jusoor_ai_engine.workflow import (
    CaseStatus,
    DuplicateCandidate,
    IntakeAssessment,
    assess_intake,
    validate_transition,
)


def test_incomplete_intake_requests_information():
    result = assess_intake(IntakeAssessment(
        case_reference="CASE-001",
        missing_fields=["district"],
        category="shelter",
        classification_confidence=0.99,
    ))
    assert result.decision == "request_information"
    assert result.status == CaseStatus.NEEDS_INFORMATION
    assert result.requires_human_approval is False
    assert "required_information_missing" in result.reason_codes


def test_high_similarity_is_review_not_auto_rejection():
    result = assess_intake(IntakeAssessment(
        case_reference="CASE-002",
        duplicate_candidates=[DuplicateCandidate(
            reference="CASE-OLD",
            similarity=0.98,
            evidence_codes=["same_location", "similar_household_size"],
        )],
        category="water",
        classification_confidence=0.95,
    ))
    assert result.decision == "human_duplicate_review"
    assert result.status == CaseStatus.DUPLICATE_REVIEW
    assert result.requires_human_approval is True
    assert result.evidence["strongest_candidate"]["reference"] == "CASE-OLD"


def test_valid_classification_can_advance_without_award_decision():
    result = assess_intake(IntakeAssessment(
        case_reference="CASE-003",
        category="health",
        classification_confidence=0.91,
        proposed_priority="high",
    ))
    assert result.decision == "classify"
    assert result.status == CaseStatus.CLASSIFIED
    assert result.requires_human_approval is False


def test_low_confidence_requires_review():
    result = assess_intake(IntakeAssessment(
        case_reference="CASE-004",
        category="shelter",
        classification_confidence=0.62,
    ))
    assert result.decision == "classification_review"
    assert result.requires_human_approval is True


def test_invalid_lifecycle_transition_is_rejected():
    with pytest.raises(ValueError, match="transition_not_allowed"):
        validate_transition(CaseStatus.RECEIVED, CaseStatus.COMPLETED)


def test_valid_lifecycle_transition_is_allowed():
    validate_transition(CaseStatus.RECEIVED, CaseStatus.CLASSIFIED)
