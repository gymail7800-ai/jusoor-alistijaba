from jusoor_ai_engine.config import Settings
from jusoor_ai_engine.contracts import IntegrationTriageRequest
from jusoor_ai_engine.bridge import execute_triage_and_notify


def test_bridge_mock_returns_review_only_payload():
    request = IntegrationTriageRequest(
        case_reference="CASE-123",
        source_channel="platform",
        role="response",
        objective="Review a synthetic shelter request",
        context={"sample": "synthetic data"},
    )
    result = execute_triage_and_notify(
        request,
        mode="mock",
        settings=Settings(enabled=True, mode="mock"),
    )

    assert result.status == "simulated"
    assert result.dry_run is True\n    # Regex-only pattern masking is not proof that all PII has been removed.\n    assert result.pii_redacted is False
    assert result.requires_human_approval is True
    assert result.writes_performed is False
    assert result.telegram_draft["sent"] is False
    assert result.platform_payload["writes_performed"] is False


def test_bridge_live_mode_fails_closed_without_trusted_classifier(monkeypatch):
    imported = []
    original_import = __import__

    def guarded_import(name, *args, **kwargs):
        if name == "crewai":
            imported.append(name)
            raise AssertionError("CrewAI must not be imported without trusted classification")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", guarded_import)
    request = IntegrationTriageRequest(
        case_reference="CASE-456",
        source_channel="web",
        role="response",
        objective="Review a synthetic water request",
        context={"sample": "synthetic data"},
    )
    settings = Settings(
        enabled=True,
        mode="crewai",
        llm_model="synthetic-test-model",
        llm_api_key="synthetic-test-key",
    )

    try:
        execute_triage_and_notify(request, mode="crewai", settings=settings)
    except RuntimeError as exc:
        assert "trusted server-side data classification" in str(exc)
    else:
        raise AssertionError("Live bridge must remain blocked without trusted classification")

    assert imported == []
