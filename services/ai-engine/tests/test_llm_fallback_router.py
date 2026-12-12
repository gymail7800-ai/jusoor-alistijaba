from types import SimpleNamespace

import pytest

from jusoor_ai_engine.llm_fallback_router import (
    FallbackRouteResult,
    FreeModelEndpoint,
    FreeModelFallbackRouter,
)


def test_automatic_fallback_on_first_model_failure():
    endpoints = [
        FreeModelEndpoint(provider="nvidia_nim", model_id="nemotron-3-ultra", priority=1),
        FreeModelEndpoint(provider="nvidia_nim", model_id="kimi-k3.1-pro", priority=2),
    ]
    calls: list[str] = []

    def fake_invoker(endpoint: FreeModelEndpoint, payload: dict[str, str]) -> dict[str, str]:
        calls.append(endpoint.qualified_name)
        if endpoint.model_id == "nemotron-3-ultra":
            raise ConnectionError("Primary free endpoint timeout")
        return {"answer": f"ok:{payload['prompt']}"}

    router = FreeModelFallbackRouter(endpoints=endpoints, invoker=fake_invoker)
    result = router.route({"prompt": "Summarize shelter capacity"})

    assert isinstance(result, FallbackRouteResult)
    assert result.selected_provider == "nvidia_nim"
    assert result.selected_model == "kimi-k3.1-pro"
    assert result.output == {"answer": "ok:Summarize shelter capacity"}
    assert result.attempted_models == [
        "nvidia_nim/nemotron-3-ultra",
        "nvidia_nim/kimi-k3.1-pro",
    ]
    assert result.fallback_count == 1
    assert calls == [
        "nvidia_nim/nemotron-3-ultra",
        "nvidia_nim/kimi-k3.1-pro",
    ]


def test_rejects_paid_model_endpoint_creation_and_routing():
    with pytest.raises(PermissionError):
        FreeModelEndpoint(
            provider="openai",
            model_id="gpt-4o",
            priority=1,
            is_free_tier=False,
        )

    router = FreeModelFallbackRouter(endpoints=[])
    paid_like_endpoint = SimpleNamespace(
        provider="anthropic",
        model_id="claude-sonnet",
        priority=1,
        is_free_tier=False,
        enabled=True,
        qualified_name="anthropic/claude-sonnet",
    )
    with pytest.raises(PermissionError):
        router.add_endpoint(paid_like_endpoint)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "pii_payload",
    [
        {"head_name": "Ali"},
        {"phone": "771234567"},
        {"email": "user@example.org"},
        {"national_id": "1234567890"},
        {"full_name": "Ali Ahmed"},
        {"nested": {"contact_info": "Reach me at ali.ahmed@example.com"}},
        "Call +967 771 234 567 immediately",
    ],
)
def test_blocks_pii_before_invoking_any_model(pii_payload):
    called = False

    def spy_invoker(endpoint: FreeModelEndpoint, payload):
        nonlocal called
        called = True
        return "should-not-run"

    router = FreeModelFallbackRouter(invoker=spy_invoker)

    with pytest.raises(PermissionError):
        router.route(pii_payload)

    assert called is False


def test_raises_runtime_error_when_all_free_models_fail():
    def always_fail(endpoint: FreeModelEndpoint, payload):
        raise RuntimeError(f"{endpoint.qualified_name} failed")

    router = FreeModelFallbackRouter(invoker=always_fail)

    with pytest.raises(RuntimeError, match="All free-tier models unavailable"):
        router.route({"task": "triage_summary"})


def test_safe_local_dry_run_mode_by_default():
    router = FreeModelFallbackRouter()
    result = router.route({"task": "daily_digest"})

    assert result.selected_provider == "nvidia_nim"
    assert result.selected_model == "nemotron-3-ultra"
    assert result.fallback_count == 0
    assert result.attempted_models == ["nvidia_nim/nemotron-3-ultra"]
    assert result.output["dry_run"] is True
    assert result.output["network_called"] is False
    assert result.output["status"] == "simulated_ok"
