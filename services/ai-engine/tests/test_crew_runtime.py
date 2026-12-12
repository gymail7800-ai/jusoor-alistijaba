from types import SimpleNamespace

from jusoor_ai_engine.config import Settings
from jusoor_ai_engine.contracts import TaskRequest
from jusoor_ai_engine.crew_runtime import PIPELINE, run_crewai


class FakeCrewAI:
    def __init__(self):
        self.agents = []
        self.tasks = []
        self.crew_kwargs = None
        self.llms = []

    def module(self):
        owner = self

        class LLM:
            def __init__(self, **kwargs):
                owner.llms.append(kwargs)

        class Agent:
            def __init__(self, **kwargs):
                owner.agents.append(kwargs)

        class Task:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
                owner.tasks.append(self)

        class Crew:
            def __init__(self, **kwargs):
                owner.crew_kwargs = kwargs

            def kickoff(self):
                return "synthetic crew analysis only"

        return SimpleNamespace(
            Agent=Agent,
            LLM=LLM,
            Task=Task,
            Crew=Crew,
            Process=SimpleNamespace(sequential="sequential"),
        )


def test_live_multi_agent_pipeline_is_sequential_and_has_no_tools(monkeypatch):
    fake = FakeCrewAI()
    monkeypatch.setitem(__import__("sys").modules, "crewai", fake.module())
    settings = Settings(
        enabled=True, mode="crewai",
        llm_model="synthetic-test-model", llm_api_key="synthetic-test-key",
    )
    request = TaskRequest(
        role="multi_agent",
        objective="Review a synthetic response workflow",
        context={"sample": "non-sensitive synthetic context"},
    )
    result = run_crewai(request, settings, data_classification="deidentified")

    assert result.status == "completed"
    assert result.writes_performed is False
    assert result.requires_human_approval is True
    assert result.summary == "synthetic crew analysis only"
    assert len(fake.agents) == len(PIPELINE) == 6
    assert PIPELINE == ("executive", "ux", "data", "partnerships", "response", "quality")
    assert len(fake.tasks) == 6
    assert fake.llms == [{"model": "synthetic-test-model", "api_key": "synthetic-test-key"}]
    assert fake.crew_kwargs["process"] == "sequential"
    assert fake.crew_kwargs["agents"] is not None
    assert fake.crew_kwargs["tasks"] is not None
    for agent in fake.agents:
        assert agent["allow_delegation"] is False
        assert agent["llm"] is not None
        assert "tools" not in agent
        assert "api_key" not in agent
    for index, task in enumerate(fake.tasks):
        assert task.kwargs["agent"] is not None
        assert task.kwargs["expected_output"]
        if index == 0:
            assert task.kwargs["context"] is None
        else:
            assert task.kwargs["context"] == [fake.tasks[index - 1]]


def test_single_agent_uses_no_tools_and_keeps_human_approval(monkeypatch):
    fake = FakeCrewAI()
    monkeypatch.setitem(__import__("sys").modules, "crewai", fake.module())
    settings = Settings(
        enabled=True, mode="crewai",
        llm_model="synthetic-test-model", llm_api_key="synthetic-test-key",
    )
    result = run_crewai(
        TaskRequest(role="oversight", objective="Review a synthetic policy"),
        settings, data_classification="synthetic",
    )
    assert result.status == "completed"
    assert result.role == "oversight"
    assert result.writes_performed is False
    assert result.requires_human_approval is True
    assert len(fake.agents) == 1
    assert len(fake.tasks) == 1
    assert fake.llms == [{"model": "synthetic-test-model", "api_key": "synthetic-test-key"}]
    assert fake.agents[0]["allow_delegation"] is False
    assert fake.agents[0]["llm"] is not None
    assert "tools" not in fake.agents[0]


def test_crewai_adapter_blocks_before_import_when_live_mode_is_disabled(monkeypatch):
    imported = []
    original_import = __import__

    def guarded_import(name, *args, **kwargs):
        if name == "crewai":
            imported.append(name)
            raise AssertionError("CrewAI must not be imported when live mode is disabled")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", guarded_import)
    settings = Settings(enabled=False, mode="crewai")
    try:
        run_crewai(
            TaskRequest(role="data", objective="Review synthetic aggregate data"),
            settings, data_classification="synthetic",
        )
    except RuntimeError as exc:
        assert "disabled" in str(exc)
    else:
        raise AssertionError("Disabled live mode must fail closed")
    assert imported == []



def test_live_crewai_fails_closed_without_trusted_server_classification(monkeypatch):
    fake = FakeCrewAI()
    monkeypatch.setitem(__import__("sys").modules, "crewai", fake.module())
    settings = Settings(
        enabled=True, mode="crewai",
        llm_model="synthetic-test-model", llm_api_key="synthetic-test-key",
    )
    try:
        run_crewai(
            TaskRequest(role="data", objective="Review synthetic aggregate data"),
            settings,
        )
    except RuntimeError as exc:
        assert "trusted server-side data classification" in str(exc)
    else:
        raise AssertionError("Unclassified input must not reach CrewAI")
    assert fake.agents == []
    assert fake.tasks == []
    assert fake.llms == []
