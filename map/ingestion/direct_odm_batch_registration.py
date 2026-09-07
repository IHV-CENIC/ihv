"""Verify and register completed direct-ODM publication products.

The publication state registry delegates public visibility, COG evidence, and catalog writes
here. This owner persists the existing verification and registration reports and closes the
durable execution state only after exactly one orthomosaic is registered.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, Protocol

from map.ingestion.catalog_backends import catalog_store_from_settings as _catalog_store
from map.ingestion.sorted_odm_publication import (
    public_asset_is_available as _public_asset_is_available,
)
from map.ingestion.sorted_odm_publication import verify_public_cog as _verify_public_cog
from map.ingestion.sorted_odm_registration import (
    register_published_sorted_odm_products as _register_products,
)
from scripts.json_helpers import write_json_object_atomically as _write_json_object_atomically


class _PublicationRegistrationContext(Protocol):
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


class _PublicationRegistrationTransition(Protocol):
    """Describe the planned publication transition consumed by registration.

    Attributes:
        execution: Mutable durable execution record owned by the manifest entry.
        plan: Deterministic sorted-ODM plan persisted for the candidate.
        product: Planned orthomosaic product to verify and register.
        context: Immutable report and catalog configuration.
        dataset_id: Stable dataset identifier used by report artifacts.
    """

    @property
    def execution(self) -> dict[str, Any]:
        """Return the mutable durable execution record."""

    @property
    def plan(self) -> Mapping[str, Any]:
        """Return the persisted processing plan."""

    @property
    def product(self) -> Mapping[str, Any]:
        """Return the planned orthomosaic product."""

    @property
    def context(self) -> _PublicationRegistrationContext:
        """Return the immutable batch dependencies."""

    @property
    def dataset_id(self) -> str:
        """Return the stable dataset identifier."""

    def result(self) -> dict[str, str]:
        """Return the scheduler tick result from the current durable state."""


def register_publication(
    transition: _PublicationRegistrationTransition,
) -> dict[str, str]:
    """Verify one public COG and register its product when evidence is complete.

    Args:
        transition: Planned product, mutable execution, and catalog dependencies.

    Returns:
        Dataset ID and resulting publication state.
    """

    public_uri = str(transition.product["public_asset_uri"])
    if not _public_asset_is_available(public_uri):
        return transition.result()
    verification = _verify_public_cog(public_uri, transition.context.titiler_url)
    verification_path = (
        transition.context.report_directory
        / "direct-odm-batch"
        / f"{transition.dataset_id}-cog-verification.json"
    )
    _write_json_object_atomically(verification_path, verification)
    transition.execution["report_paths"]["cog_verification"] = str(verification_path)
    if verification["status"] != "verified":
        transition.execution["state"] = "awaiting_public_cog"
        transition.execution["reason"] = str(verification["reason"])
        return transition.result()
    store = _catalog_store(
        store_kind=transition.context.store_kind,
        store_root=transition.context.store_root,
    )
    registration = _register_products(
        transition.plan,
        store,
        report_uri=transition.execution["report_paths"]["plan"],
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: verification["spatial_metadata"],
    )
    registration_path = (
        transition.context.report_directory
        / "direct-odm-batch"
        / f"{transition.dataset_id}-registration.json"
    )
    _write_json_object_atomically(registration_path, registration)
    transition.execution["report_paths"]["registration"] = str(registration_path)
    if registration["summary"]["registered_orthomosaic_count"] != 1:
        transition.execution["state"] = "failed"
        transition.execution["reason"] = "derived_stac_registration_failed"
        return transition.result()
    transition.execution.pop("reason", None)
    transition.execution["state"] = "completed"
    return transition.result()


__all__ = ["register_publication"]
