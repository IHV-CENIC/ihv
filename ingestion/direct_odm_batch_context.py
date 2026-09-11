"""Share read-only execution context views across Direct ODM state owners.

Submission and registration expose only the fields used by their consumers.
Ordinary and publication transitions require their combined execution view.
"""

from pathlib import Path
from typing import Any, Protocol


class SubmissionContext(Protocol):
    """Expose immutable batch values required to submit a Job.

    Attributes:
        batch_id: Stable identifier embedded in Job labels.
        submit: Whether the current tick may create Kubernetes Jobs.
        batch_api: Kubernetes BatchV1 API-compatible client.
    """

    @property
    def batch_id(self) -> str:
        """Return the stable batch identifier used in Job labels."""

    @property
    def submit(self) -> bool:
        """Return whether this tick can create Kubernetes Jobs."""

    @property
    def batch_api(self) -> Any:
        """Return the Kubernetes batch client."""


class RegistrationContext(Protocol):
    """Expose catalog and report settings required by final registration.

    Attributes:
        report_directory: Root for verification and registration artifacts.
        store_kind: Catalog backend selected for final registration.
        store_root: Catalog backend root or connection location.
        titiler_url: TiTiler origin used for public COG inspection.
    """

    @property
    def report_directory(self) -> Path:
        """Return the root for publication reports."""

    @property
    def store_kind(self) -> str:
        """Return the catalog backend selected for registration."""

    @property
    def store_root(self) -> str | Path:
        """Return the catalog root or connection location."""

    @property
    def titiler_url(self) -> str:
        """Return the TiTiler origin for public COG inspection."""


class ExecutionContext(SubmissionContext, RegistrationContext, Protocol):
    """Combine submission and registration settings for full state advancement."""


__all__ = ["ExecutionContext", "RegistrationContext", "SubmissionContext"]
