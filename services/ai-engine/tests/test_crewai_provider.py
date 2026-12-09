from types import SimpleNamespace
import sys

from jusoor_ai_engine.config import Settings
from jusoor_ai_engine.contracts import TaskRequest
from jusoor_ai_engine.crew_runtime import run_crewai


def test_crewai_explicitly_uses_configured_gemini_llm(monkeypatch):
    captured = {"llm": None, "agents": [], "crew": None}

    class FakeLLM:
        def __init__(self, **kwargs):
            captured["llm"] = kwargs

    class FakeAgent:
        def __init__(self, **kwargs):
            captured["agents"].append(kwargs)

    class FakeTask:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakeCrew:
        def __init__(self, **kwargs):
            captured["crew"] = kwargs

        def kickoff(self):
            return "Mock provider output; no network request."

    fake_crewai = SimpleNamespace(
        Agent=FakeAgent,
        Crew=FakeCrew,
        LLM=FakeLLM,
        Process=SimpleNamespace(sequential="sequential"),
        Task=FakeTask,
    )
    monkeypatch.setitem(sys.modules, "crewai", fake_crewai)

    settings = Settings(
        enabled=True,
        mode="crewai",
        llm_model="gemini/example-model",
        llm_api_key="test-only-not-a-real-key",
    )
    result = run_crewai(
        TaskRequest(role="multi_agent", objective="Review a sample workflow"),
        settings,
    )

    assert captured["llm"]["model"] == "gemini/example-model"
    assert captured["llm"]["api_key"] == "test-only-not-a-real-key"
    assert captured["llm"]["temperature"] == 0.2
    assert len(captured["agents"]) == 5
    assert all(agent["llm"] is not None for agent in captured["agents"])
    assert all(agent["allow_delegation"] is False for agent in captured["agents"])
    assert result.status == "completed"
    assert result.requires_human_approval is True
    assert result.writes_performed is False
