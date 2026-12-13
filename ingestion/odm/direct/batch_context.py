"""Share the batch context and the per-entry transition across Direct ODM state owners.

``ExecutionContext`` is the read-only batch view that the runner builds once per tick.
``DirectOdmTransition`` bundles one planned entry with that view. The ordinary state owner,
the publication registry, its retry policy, final registration, and the recovery journals all
advance the same transition type.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


class ExecutionContext(Protocol):
    """Expose the immutable batch values that Job submission and registration read.

    Attributes:
        batch_id: Stable identifier embedded in Job labels.
        submit: Whether the current tick may create Kubernetes Jobs.
        batch_api: Kubernetes BatchV1 API-compatible client.
        report_directory: Root for verification and registration artifacts.
        store_kind: Catalog backend selected for final registration.
        store_root: Catalog backend root or connection location.
        titiler_url: TiTiler origin used for public COG inspection.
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


@dataclass(frozen=True)
class DirectOdmTransition:
    """Bundle one planned entry and its immutable execution dependencies.

    The bundle is frozen, but ``entry`` and ``execution`` are the durable records that each
    state owner changes in place.

    Attributes:
        entry: Mutable approval-manifest candidate being advanced.
        execution: Mutable durable execution record owned by ``entry``.
        plan: Deterministic sorted-ODM plan persisted for the candidate.
        product: First planned orthomosaic product selected for publication.
        context: Immutable batch configuration and Kubernetes transport.
    """

    entry: dict[str, Any]
    execution: dict[str, Any]
    plan: Mapping[str, Any]
    product: Mapping[str, Any]
    context: ExecutionContext

    @property
    def dataset_id(self) -> str:
        """Return the stable dataset identifier used by Jobs and reports."""

        return str(self.entry["dataset_id"])

    @property
    def state(self) -> str:
        """Return the normalized durable execution state."""

        return str(self.execution.get("state") or "queued")

    def result(self) -> dict[str, str]:
        """Return the scheduler tick result from the entry's current state."""

        return {"dataset_id": self.dataset_id, "state": str(self.execution["state"])}


__all__ = ["DirectOdmTransition", "ExecutionContext"]
