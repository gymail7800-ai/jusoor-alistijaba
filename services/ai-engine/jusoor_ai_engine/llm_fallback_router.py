from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Callable, Sequence

PII_FIELD_NAMES = frozenset(
    {
        "head_name",
        "phone",
        "email",
        "national_id",
        "full_name",
    }
)

_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_PATTERN = re.compile(r"(?:\+?\d[\d\s\-()]{6,}\d)")


@dataclass(frozen=True)
class FreeModelEndpoint:
    provider: str
    model_id: str
    priority: int
    is_free_tier: bool = True
    enabled: bool = True

    def __post_init__(self) -> None:
        if not self.is_free_tier:
            raise PermissionError(
                f"Paid model '{self.provider}/{self.model_id}' is not permitted; only free-tier models are allowed."
            )

    @property
    def qualified_name(self) -> str:
        return f"{self.provider}/{self.model_id}"


@dataclass(frozen=True)
class FallbackRouteResult:
    selected_provider: str
    selected_model: str
    output: Any
    attempted_models: list[str]
    fallback_count: int


DEFAULT_FREE_ENDPOINTS: tuple[FreeModelEndpoint, ...] = (
    FreeModelEndpoint(provider="nvidia_nim", model_id="nemotron-3-ultra", priority=1),
    FreeModelEndpoint(provider="nvidia_nim", model_id="kimi-k3.1-pro", priority=2),
)


class FreeModelFallbackRouter:
    """Safe free-tier LLM fallback router with strict PII and cost controls."""

    def __init__(
        self,
        endpoints: Sequence[FreeModelEndpoint] | None = None,
        invoker: Callable[[FreeModelEndpoint, Any], Any] | None = None,
        dry_run: bool = True,
    ) -> None:
        self._endpoints: list[FreeModelEndpoint] = []
        source_endpoints = DEFAULT_FREE_ENDPOINTS if endpoints is None else endpoints
        for endpoint in source_endpoints:
            self.add_endpoint(endpoint)
        self._invoker = invoker
        self.dry_run = dry_run

    @property
    def endpoints(self) -> tuple[FreeModelEndpoint, ...]:
        return tuple(self._endpoints)

    def add_endpoint(self, endpoint: FreeModelEndpoint) -> None:
        if not getattr(endpoint, "is_free_tier", False):
            raise PermissionError(
                f"Paid model '{endpoint.provider}/{endpoint.model_id}' is not permitted; only free-tier models are allowed."
            )
        self._endpoints.append(endpoint)

    @staticmethod
    def assert_no_pii(payload: Any) -> None:
        if isinstance(payload, dict):
            for key, value in payload.items():
                normalized_key = str(key).strip().lower()
                if normalized_key in PII_FIELD_NAMES:
                    raise PermissionError(
                        f"PII field '{key}' is blocked and cannot be sent to external LLM endpoints."
                    )
                FreeModelFallbackRouter.assert_no_pii(value)
        elif isinstance(payload, (list, tuple, set)):
            for item in payload:
                FreeModelFallbackRouter.assert_no_pii(item)
        elif isinstance(payload, str):
            if _EMAIL_PATTERN.search(payload):
                raise PermissionError(
                    "Email address pattern detected in payload; PII cannot be sent to LLM endpoints."
                )
            if _PHONE_PATTERN.search(payload):
                raise PermissionError(
                    "Phone number pattern detected in payload; PII cannot be sent to LLM endpoints."
                )

    def _dry_run_invoke(self, endpoint: FreeModelEndpoint, payload: Any) -> dict[str, Any]:
        return {
            "dry_run": True,
            "network_called": False,
            "provider": endpoint.provider,
            "model_id": endpoint.model_id,
            "status": "simulated_ok",
            "payload_type": type(payload).__name__,
        }

    def route(self, payload: Any) -> FallbackRouteResult:
        self.assert_no_pii(payload)

        candidates = sorted(
            (ep for ep in self._endpoints if ep.enabled),
            key=lambda ep: ep.priority,
        )

        attempted_models: list[str] = []
        for endpoint in candidates:
            if not getattr(endpoint, "is_free_tier", False):
                raise PermissionError(
                    f"Paid model '{endpoint.provider}/{endpoint.model_id}' is not permitted."
                )
            attempted_models.append(endpoint.qualified_name)
            try:
                if self._invoker is not None:
                    output = self._invoker(endpoint, payload)
                elif self.dry_run:
                    output = self._dry_run_invoke(endpoint, payload)
                else:
                    raise RuntimeError(
                        "External network invocation is disabled without an explicit invoker."
                    )
                return FallbackRouteResult(
                    selected_provider=endpoint.provider,
                    selected_model=endpoint.model_id,
                    output=output,
                    attempted_models=attempted_models,
                    fallback_count=len(attempted_models) - 1,
                )
            except PermissionError:
                raise
            except Exception:
                continue

        raise RuntimeError("All free-tier models unavailable")
