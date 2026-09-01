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
class CvatDashboardVersionSettings:
    """Describe one model shim's shared dashboard-version environment family.

    Attributes:
        environment_prefix: Prefix for the ``_ARCH``, ``_GIT_COMMIT``, and ``_VERSION``
            variables read by the shared version owner.
        default_label: Human-readable build label used when ``_VERSION`` is absent.
    """

    environment_prefix: str
    default_label: str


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
        dashboard_version: Model-specific environment family and default build label used by
            the shared Nuclio dashboard-version owner.
    """

    title: str
    preload_environment: str
    logger_name: str
    failure_label: str
    function_name: Callable[[], str]
    function_document: Callable[[str | None], dict[str, Any]]
    dashboard_version: CvatDashboardVersionSettings


__all__ = [
    "CvatDashboardVersionSettings",
    "CvatInvocationBackend",
    "CvatShimAppSettings",
]
