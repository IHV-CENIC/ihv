"""Define model-specific contracts consumed by the shared CVAT shim runtime."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol


class CvatInvocationBackend(Protocol):
    """Describe the model-specific operation required by the shared HTTP routes."""

    def invoke(self, payload: Mapping[str, Any]) -> Any:
        """Return a JSON-serializable CVAT response for one invocation payload."""


@dataclass(frozen=True)
class CvatShimAppSettings:
    """Supply model-specific values to the invariant CVAT HTTP application.

    Attributes:
        title: OpenAPI title for the model-specific service.
        preload_environment: Environment variable that explicitly enables startup model
            loading.
        logger_name: Logger used when an unexpected model invocation fails.
        failure_label: Model name included in the operator-facing failure log.
        function_name: Resolve the only dashboard function this service exposes.
        function_document: Build the dashboard document for discovery or a targeted lookup.
        dashboard_versions: Build the Nuclio dashboard-version response.
    """

    title: str
    preload_environment: str
    logger_name: str
    failure_label: str
    function_name: Callable[[], str]
    function_document: Callable[[str | None], dict[str, Any]]
    dashboard_versions: Callable[[], dict[str, Any]]


__all__ = ["CvatInvocationBackend", "CvatShimAppSettings"]
