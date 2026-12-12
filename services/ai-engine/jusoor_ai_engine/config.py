from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    enabled: bool = False
    mode: str = "mock"
    api_token: str = ""
    llm_model: str = ""
    llm_api_key: str = ""
    gateway_enabled: bool = False
    gateway_runtime_factory: str = ""
    queue_ingress_enabled: bool = False
    queue_ingress_token: str = ""
    queue_producer_dsn: str = ""

    @classmethod
    def from_env(cls) -> "Settings":
        enabled = os.getenv("AI_ENGINE_ENABLED", "false").strip().lower() == "true"
        mode = os.getenv("AI_ENGINE_MODE", "mock").strip().lower()
        if mode not in {"mock", "crewai"}:
            raise ValueError("AI_ENGINE_MODE must be 'mock' or 'crewai'")

        gateway_value = os.getenv("JUSOOR_GATEWAY_ENABLED", "false").strip().lower()
        if gateway_value not in {"true", "false"}:
            raise ValueError("JUSOOR_GATEWAY_ENABLED must be 'true' or 'false'")
        gateway_enabled = gateway_value == "true"
        gateway_factory = os.getenv("JUSOOR_GATEWAY_RUNTIME_FACTORY", "").strip()
        if gateway_enabled and not gateway_factory:
            raise ValueError(
                "JUSOOR_GATEWAY_RUNTIME_FACTORY is required when the gateway is enabled"
            )

        return cls(
            enabled=enabled,
            mode=mode,
            api_token=os.getenv("AI_ENGINE_API_TOKEN", ""),
            llm_model=os.getenv("LLM_MODEL", ""),
            llm_api_key=os.getenv("LLM_API_KEY", ""),
            gateway_enabled=gateway_enabled,
            gateway_runtime_factory=gateway_factory,
            queue_ingress_enabled=os.getenv("AI_QUEUE_INGRESS_ENABLED", "false").strip().lower() == "true",
            queue_ingress_token=os.getenv("AI_QUEUE_INGRESS_TOKEN", ""),
            queue_producer_dsn=os.getenv("JUSOOR_AI_QUEUE_PRODUCER_DSN", ""),
        )

    def validate_live_mode(self) -> None:
        if not self.enabled:
            raise RuntimeError("AI engine is disabled")
        if self.mode != "crewai":
            raise RuntimeError("CrewAI mode is not selected")
        if not self.llm_model or not self.llm_api_key:
            raise RuntimeError("A model and provider key must be configured privately")
