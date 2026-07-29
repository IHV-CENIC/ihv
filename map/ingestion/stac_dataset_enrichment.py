"""Build optional catalog metadata for prepared map-ingestion datasets.

Required dataset identity and source fields remain in
:mod:`map.ingestion.stac_dataset_metadata`. This module owns optional geometry,
spatial-assignment, I360, and derivative-product fields that enrich a valid
base dataset before catalog registration.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.derived_product_links import vegetation_index_product_links


def build_dataset_metadata_enrichment(
    *,
    asset_class: str,
    extracted: Mapping[str, Any],
    capture_geometry: Mapping[str, Any],
    spatial_assignment: Mapping[str, Any],
    planned_jobs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return optional dataset fields from extracted and derivative evidence.

    Args:
        asset_class: Normalized dataset asset class.
        extracted: Extracted metadata for the prepared report set.
        capture_geometry: Normalized capture geometry payload.
        spatial_assignment: Normalized spatial assignment payload.
        planned_jobs: Serialized derivative jobs planned for the source set.

    Returns:
        Optional geometry, assignment, I360, job, and vegetation-index fields
        ready to merge into required dataset metadata.
    """

    metadata: dict[str, Any] = {}
    metadata.update(_capture_geometry_metadata(capture_geometry))
    metadata.update(_spatial_assignment_metadata(spatial_assignment))
    metadata.update(_i360_metadata(extracted))
    metadata.update(
        _derivative_metadata(
            asset_class=asset_class,
            extracted=extracted,
            planned_jobs=planned_jobs,
        )
    )
    return metadata


def _capture_geometry_metadata(
    capture_geometry: Mapping[str, Any],
) -> dict[str, Any]:
    """Return optional capture path, footprint, and preferred geometry fields.

    Args:
        capture_geometry: Extracted point, path, footprint, and bounding-box
            evidence.

    Returns:
        Capture path and footprint fields plus the preferred STAC geometry.
        Footprints take precedence over points, which take precedence over
        capture paths.
    """

    metadata: dict[str, Any] = {}
    capture_path = capture_geometry.get("capture_path")
    footprint = capture_geometry.get("footprint")
    point = capture_geometry.get("point")
    if isinstance(capture_path, Mapping):
        metadata["capture_path"] = capture_path
    if isinstance(footprint, Mapping):
        metadata["footprint"] = footprint
        metadata["geometry"] = footprint
    elif isinstance(point, Mapping):
        metadata["geometry"] = point
    elif isinstance(capture_path, Mapping):
        metadata["geometry"] = capture_path
    return metadata


def _spatial_assignment_metadata(
    spatial_assignment: Mapping[str, Any],
) -> dict[str, Any]:
    """Return optional assignment-confidence and route identity fields.

    Args:
        spatial_assignment: Extracted block and route assignment evidence.

    Returns:
        Non-empty confidence and route fields using their established catalog
        names.
    """

    metadata: dict[str, Any] = {}
    if spatial_assignment.get("assignment_confidence"):
        metadata["assignment_confidence"] = spatial_assignment["assignment_confidence"]
    if spatial_assignment.get("route_id"):
        metadata["route_id"] = spatial_assignment["route_id"]
    return metadata


def _i360_metadata(extracted: Mapping[str, Any]) -> dict[str, Any]:
    """Return optional I360 grouping and embedded-telemetry fields.

    Args:
        extracted: Extracted set metadata with optional I360 evidence.

    Returns:
        Flattened catalog grouping fields, the complete group payload, and a
        copied embedded-metadata payload when present.
    """

    metadata: dict[str, Any] = {}
    group = extracted.get("i360_segment_group")
    if isinstance(group, Mapping) and group.get("catalog_group_id"):
        metadata["catalog_group_id"] = group["catalog_group_id"]
        metadata["catalog_group_kind"] = group.get("catalog_group_kind")
        metadata["catalog_group_member_count"] = group.get("segment_count")
        metadata["catalog_group_member_index"] = group.get("member_index")
        metadata["catalog_group_member_set_ids"] = group.get("member_set_ids")
        metadata["catalog_group_member_paths"] = group.get("member_relative_set_paths")
        metadata["catalog_group"] = dict(group)
    embedded = extracted.get("i360_embedded_metadata")
    if isinstance(embedded, Mapping):
        metadata["i360_embedded_metadata"] = dict(embedded)
    return metadata


def _derivative_metadata(
    *,
    asset_class: str,
    extracted: Mapping[str, Any],
    planned_jobs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return optional derivative-job and vegetation-index fields.

    Args:
        asset_class: Normalized source dataset asset class.
        extracted: Extracted metadata with optional existing product links.
        planned_jobs: Planned derivative jobs for the source set.

    Returns:
        Planned jobs when present and vegetation-index links only for
        multispectral datasets.
    """

    metadata: dict[str, Any] = {}
    if planned_jobs:
        metadata["planned_derivative_jobs"] = list(planned_jobs)
    vegetation_links = vegetation_index_product_links(planned_jobs)
    if not vegetation_links:
        vegetation_links = _existing_vegetation_index_products(extracted)
    if asset_class == "drone_multispectral" and vegetation_links:
        metadata["vegetation_index_products"] = vegetation_links
    return metadata


def _existing_vegetation_index_products(
    extracted: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Return vegetation-index links already attached to set metadata.

    Args:
        extracted: Extracted set metadata with optional product links.

    Returns:
        Copied mapping rows from a non-string sequence; malformed values and
        rows are omitted.
    """

    products = extracted.get("vegetation_index_products")
    if not isinstance(products, Sequence) or isinstance(products, (str, bytes)):
        return []
    return [dict(item) for item in products if isinstance(item, Mapping)]


__all__ = ["build_dataset_metadata_enrichment"]
