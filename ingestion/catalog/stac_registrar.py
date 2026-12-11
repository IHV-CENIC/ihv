"""Register prepared map-ingestion report sets into the STAC catalog.

This owner validates ready sets, projects complete dataset metadata, and calls the existing
catalog writer. Required identity, optional spatial evidence, I360 metadata, derivative
links, and skipped-set results stay private to the complete registration operations.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ingestion.workflows.pipeline import register_dataset
from ingestion.workflows.derived_product_links import (
    vegetation_index_product_links as _vegetation_index_product_links,
)
from storage.s3.s3_uri import parse_s3_uri, s3_uri
from common.values.text_values import identifier_slug as _identifier_slug
from common.values.text_values import stripped_text as _stripped_text
from ingestion.contracts.report_sets import (
    report_relative_set_path,
    report_set_id,
    report_set_name,
    report_source_bucket,
    skipped_report_set,
)
from ingestion.contracts.sorting_candidates import (
    SORTING_CANDIDATE_NOT_READY_REASON,
    ready_sorting_candidate,
)
from ingestion.contracts.validation import ValidationError
from common.values.summary_values import sorted_string_counts
from common.io.json_helpers import load_json_object


def register_report_stac_items(
    report: Mapping[str, Any],
    store: Any,
    *,
    report_uri: str | None = None,
    max_sets: int | None = None,
) -> dict[str, Any]:
    """Register ready report sets through the configured catalog store.

    Args:
        report: Prepared map-ingestion report containing sorted sets and optional derivative
            jobs.
        store: Catalog store implementation accepted by `register_dataset`.
        report_uri: Optional source report path or URI to preserve on registered datasets.
        max_sets: Optional cap for smoke tests or bounded operator runs.

    Returns:
        Registration report with registered dataset IDs, skipped set rows, and summary counts.
    """

    bucket = report_source_bucket(report)
    jobs_by_set = _group_derivative_jobs_by_set(report.get("derivative_jobs", []))
    selected = list(report.get("sets", []))
    if max_sets is not None:
        selected = selected[:max_sets]

    registered: list[str] = []
    skipped: list[dict[str, Any]] = []
    for item in selected:
        metadata, reason = _build_dataset_metadata(
            item,
            bucket=bucket,
            jobs_by_set=jobs_by_set,
            report_uri=report_uri,
        )
        if metadata is None:
            skipped.append(skipped_report_set(item, reason))
            continue
        try:
            record = register_dataset(metadata, store)
        except ValidationError as exc:
            skipped.append(skipped_report_set(item, f"invalid_dataset_record: {exc}"))
            continue
        registered.append(record.dataset_id)

    return {
        "schema_version": 1,
        "source_report": report_uri,
        "summary": {
            "registered_dataset_count": len(registered),
            "selected_set_count": len(selected),
            "skipped_set_count": len(skipped),
            "by_skip_reason": sorted_string_counts(
                str(item.get("reason") or "") for item in skipped
            ),
        },
        "registered_dataset_ids": registered,
        "skipped_sets": skipped,
    }


def register_report_stac_items_from_path(
    report_path: str | Path,
    store: Any,
    *,
    max_sets: int | None = None,
) -> dict[str, Any]:
    """Load a prepared report and register ready sets into the catalog.

    Args:
        report_path: JSON report produced by the map-ingestion report chain.
        store: Catalog store implementation accepted by `register_dataset`.
        max_sets: Optional cap for smoke tests or bounded operator runs.

    Returns:
        Registration report produced from the loaded input report.

    Raises:
        OSError: If the report cannot be read.
        json.JSONDecodeError: If the report is not valid JSON.
        ValueError: If the report is not an object.
    """

    report_file = Path(report_path)
    report = load_json_object(report_file)
    return register_report_stac_items(
        report,
        store,
        report_uri=str(report_file),
        max_sets=max_sets,
    )


def _build_dataset_metadata(
    item: Mapping[str, Any],
    *,
    bucket: str,
    jobs_by_set: Mapping[str, Sequence[Mapping[str, Any]]],
    report_uri: str | None,
) -> tuple[dict[str, Any] | None, str]:
    """Build catalog dataset metadata for one ready report set.

    Args:
        item: Prepared report set containing classification, extraction, and sorting payloads.
        bucket: S3 bucket used when a sorting candidate provides only a destination prefix.
        jobs_by_set: Planned derivative jobs keyed by source set ID.
        report_uri: Optional report path or URI to preserve on the dataset record.

    Returns:
        A ``(metadata, reason)`` pair. ``metadata`` is ``None`` when the set is not ready or
        lacks required dataset fields. Missing-field explanations follow validation order.
    """

    candidate = ready_sorting_candidate(item)
    if candidate is None:
        return None, SORTING_CANDIDATE_NOT_READY_REASON

    classification = dict(item.get("classification") or {})
    extracted = dict(item.get("extracted_metadata") or {})
    capture_geometry = dict(extracted.get("capture_geometry") or {})
    spatial_assignment = dict(extracted.get("spatial_assignment") or {})
    capture_date = _stripped_text(
        candidate.get("capture_date") or extracted.get("capture_date")
    )
    asset_class = _stripped_text(item.get("asset_class") or classification.get("asset_class"))
    modality = _stripped_text(item.get("modality") or classification.get("modality"))
    source = _stripped_text(candidate.get("source") or extracted.get("source"))
    storage_uri = _storage_uri(candidate, bucket)
    missing = [
        name
        for name, value in (
            ("asset_class", asset_class),
            ("capture_date", capture_date),
            ("modality", modality),
            ("source", source),
            ("storage_uri", storage_uri),
        )
        if not value
    ]
    if missing:
        return None, f"missing_dataset_fields: {', '.join(missing)}"

    capture_start, capture_end = _capture_window(extracted, capture_date)
    dataset_id = _dataset_id(item, asset_class, capture_date, source)
    metadata: dict[str, Any] = {
        "asset_class": asset_class,
        "bbox": capture_geometry.get("bbox"),
        "block_id": (
            None
            if candidate.get("route_boundary_id")
            else candidate.get("block_id") or spatial_assignment.get("block_id")
        ),
        **(
            {"route_boundary_id": candidate["route_boundary_id"]}
            if candidate.get("route_boundary_id")
            else {}
        ),
        "capture_end": capture_end,
        "capture_start": capture_start,
        "dataset_id": dataset_id,
        "modality": modality,
        "processing_state": "registered",
        "set_name": _stripped_text(
            candidate.get("set_name") or extracted.get("set_name") or report_set_name(item)
        ),
        "source": source,
        "source_object_count": item.get("object_count") or len(item.get("files") or []),
        "source_path": item.get("relative_set_path"),
        "source_report": report_uri,
        "source_set_id": item.get("set_id"),
        "source_total_size": item.get("total_size"),
        "storage_uri": storage_uri,
    }
    if storage_uri.startswith("s3://"):
        _, storage_key = parse_s3_uri(storage_uri)
        if storage_key.startswith(("IHV/SORTED/", "IHV_UPLOAD/_unsorted/")):
            metadata["ihv_storage_prefix"] = storage_key.rstrip("/") + "/"
    planned_jobs = [dict(job) for job in jobs_by_set.get(report_set_id(item), [])]
    metadata.update(
        {
            **_capture_geometry_metadata(capture_geometry),
            **_spatial_assignment_metadata(spatial_assignment),
            **_i360_metadata(extracted),
            **_derivative_metadata(
                asset_class=asset_class, extracted=extracted, planned_jobs=planned_jobs
            ),
        }
    )
    return metadata, ""


def _group_derivative_jobs_by_set(
    value: Any,
) -> dict[str, list[Mapping[str, Any]]]:
    """Group valid derivative job rows by their source set ID.

    Args:
        value: Iterable report value containing derivative-job mappings.

    Returns:
        Derivative jobs keyed by non-empty source set ID; malformed rows are ignored.
    """

    jobs: dict[str, list[Mapping[str, Any]]] = {}
    for item in value or []:
        if not isinstance(item, Mapping):
            continue
        set_id = report_set_id(item)
        if set_id:
            jobs.setdefault(set_id, []).append(item)
    return jobs


def _storage_uri(candidate: Mapping[str, Any], bucket: str) -> str:
    """Return a dataset storage URI from candidate destination fields."""

    if candidate.get("destination_uri"):
        return str(candidate["destination_uri"])
    prefix = _stripped_text(candidate.get("destination_prefix"))
    if not prefix:
        return ""
    return s3_uri(bucket, prefix)


def _capture_window(extracted: Mapping[str, Any], capture_date: str) -> tuple[str, str]:
    """Return capture start/end timestamps, falling back to the full capture date."""

    start = _stripped_text(extracted.get("capture_start"))
    end = _stripped_text(extracted.get("capture_end"))
    if start and end:
        return start, end
    return f"{capture_date}T00:00:00Z", f"{capture_date}T23:59:59Z"


def _dataset_id(
    item: Mapping[str, Any],
    asset_class: str,
    capture_date: str,
    source: str,
) -> str:
    """Return the explicit, source, or synthesized dataset ID for one report set."""

    explicit = _stripped_text(item.get("dataset_id"))
    if explicit:
        return explicit
    set_id = report_set_id(item)
    if set_id:
        return set_id
    fields = [asset_class, capture_date, source, report_relative_set_path(item)]
    slug = _identifier_slug("-".join(fields))
    return slug or "map-ingestion-dataset"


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
    vegetation_links = _vegetation_index_product_links(planned_jobs)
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


__all__ = ["register_report_stac_items", "register_report_stac_items_from_path"]
