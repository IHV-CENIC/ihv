"""Verify and register completed direct-ODM publication products.

The publication state registry delegates public visibility, COG evidence, and catalog writes
here. This owner persists the existing verification and registration reports and closes the
durable execution state only after exactly one orthomosaic is registered.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from typing import Any, Protocol

from ingestion.catalog.catalog_backends import catalog_store_from_settings as _catalog_store
from ingestion.odm.direct_odm_batch_context import RegistrationContext
from ingestion.odm.direct_odm_geometry_review import gate_odm_geometry as _gate_odm_geometry
from ingestion.odm.direct_odm_cog_coverage_review import (
    gate_cog_coverage as _gate_cog_coverage,
)
from ingestion.odm.direct_odm_metadata_job import ORIENTATION_PREFLIGHT_VERSION
from ingestion.odm.direct_odm_rtk_summary import (
    SourceRtkSummaryError,
    bind_published_rtk_summary,
    position_review_hold_reason,
)
from ingestion.sorting.sorted_odm_publication import (
    public_asset_is_available as _public_asset_is_available,
)
from ingestion.sorting.sorted_odm_publication import verify_public_cog as _verify_public_cog
from ingestion.sorting.sorted_odm_registration import (
    register_published_sorted_odm_products as _register_products,
)
from common.io.json_helpers import (
    write_json_object_atomically as _write_json_object_atomically,
)
from common.io.json_helpers import load_json_object


class _PublicationRegistrationTransition(Protocol):
    """Describe the planned publication transition consumed by registration.

    Attributes:
        entry: Approved candidate whose source prefix identifies the ODM report.
        execution: Mutable durable execution record owned by the manifest entry.
        plan: Deterministic sorted-ODM plan persisted for the candidate.
        product: Planned orthomosaic product to verify and register.
        context: Immutable report and catalog configuration.
        dataset_id: Stable dataset identifier used by report artifacts.
    """

    @property
    def entry(self) -> Mapping[str, Any]:
        """Return the approved candidate."""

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
    def context(self) -> RegistrationContext:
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
    if not _gate_odm_geometry(
        transition.entry,
        transition.execution,
        transition.context.report_directory,
    ):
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
    if not _gate_cog_coverage(
        transition.product,
        transition.execution,
        transition.context.report_directory,
        transition.dataset_id,
    ):
        return transition.result()
    plan = transition.plan
    if (transition.product.get("processing_metadata") or {}).get("survey_area"):
        coverage = load_json_object(
            Path(transition.execution["report_paths"]["cog_coverage_review"])
        )
        plan = deepcopy(dict(plan))
        survey = plan["orthomosaic_products"][0]["processing_metadata"]["survey_area"]
        survey.update(
            coverage=coverage["survey_coverage"],
            complete_fields=coverage["complete_fields"],
            coverage_evidence=transition.execution["report_paths"]["cog_coverage_review"],
        )
        _write_json_object_atomically(Path(transition.execution["report_paths"]["plan"]), plan)
    if (
        transition.execution.get("odm_metadata_orientation_version")
        == ORIENTATION_PREFLIGHT_VERSION
    ):
        try:
            plan = bind_published_rtk_summary(plan)
        except SourceRtkSummaryError:
            transition.execution["state"] = "awaiting_public_cog"
            transition.execution["reason"] = "source_rtk_summary_unavailable"
            return transition.result()
        _write_json_object_atomically(Path(transition.execution["report_paths"]["plan"]), plan)
        source_summary = plan["orthomosaic_products"][0]["processing_metadata"][
            "source_rtk_summary"
        ]
        transition.execution["report_paths"]["source_rtk_summary"] = source_summary[
            "evidence_uri"
        ]
        transition.execution["source_manifest_sha256"] = source_summary[
            "source_manifest_sha256"
        ]
        review_reason = position_review_hold_reason(
            transition.entry, plan["orthomosaic_products"][0]
        )
        if review_reason:
            transition.execution["state"] = "awaiting_public_cog"
            transition.execution["reason"] = review_reason
            return transition.result()
    store = _catalog_store(
        store_kind=transition.context.store_kind,
        store_root=transition.context.store_root,
    )
    registration = _register_products(
        plan,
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
