"""Register prepared map-ingestion report sets into the STAC catalog.

This module bridges the report-chain JSON payloads into the existing catalog writer. It builds
dataset metadata from ready sorted sets, attaches planned derivative jobs when present, and
records skipped sets without mutating the source report.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from map.ingestion.contracts import ValidationError
from map.ingestion.derived_product_links import vegetation_index_product_links
from map.ingestion.pipeline import register_dataset
from map.ingestion.report_sets import (
    report_relative_set_path,
    report_set_id,
    report_set_name,
    report_source_bucket,
    skipped_report_set,
)
from map.ingestion.s3_paths import s3_uri
from map.ingestion.sorting_candidates import (
    SORTING_CANDIDATE_NOT_READY_REASON,
    ready_sorting_candidate,
)
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.value_helpers import stripped_text

DATASET_ID_RE = re.compile(r"[^a-z0-9]+")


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
    jobs_by_set = _derivative_jobs_by_set(report.get("derivative_jobs", []))
    selected = list(report.get("sets", []))
    if max_sets is not None:
        selected = selected[:max_sets]

    registered: list[str] = []
    skipped: list[dict[str, Any]] = []
    for item in selected:
        metadata, reason = _dataset_metadata(
            item,
            bucket=bucket,
            jobs_by_set=jobs_by_set,
            report_uri=report_uri,
        )
        if metadata is None:
            skipped.append(_skipped_set(item, reason))
            continue
        try:
            record = register_dataset(metadata, store)
        except ValidationError as exc:
            skipped.append(_skipped_set(item, f"invalid_dataset_record: {exc}"))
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
    """

    report_file = Path(report_path)
    report = json.loads(report_file.read_text(encoding="utf-8"))
    return register_report_stac_items(
        report,
        store,
        report_uri=str(report_file),
        max_sets=max_sets,
    )


def _dataset_metadata(
    item: Mapping[str, Any],
    *,
    bucket: str,
    jobs_by_set: Mapping[str, Sequence[Mapping[str, Any]]],
    report_uri: str | None,
) -> tuple[dict[str, Any] | None, str]:
    """Build catalog dataset metadata for one ready report set.

    Returns:
        A `(metadata, reason)` pair. `metadata` is `None` when the set is not ready or lacks
        required dataset fields, and `reason` contains the skip explanation used in the result
        report.
    """

    candidate = ready_sorting_candidate(item)
    if candidate is None:
        return None, SORTING_CANDIDATE_NOT_READY_REASON

    classification = dict(item.get("classification") or {})
    extracted = dict(item.get("extracted_metadata") or {})
    capture_geometry = dict(extracted.get("capture_geometry") or {})
    spatial_assignment = dict(extracted.get("spatial_assignment") or {})
    capture_date = stripped_text(
        candidate.get("capture_date") or extracted.get("capture_date")
    )
    asset_class = stripped_text(item.get("asset_class") or classification.get("asset_class"))
    modality = stripped_text(item.get("modality") or classification.get("modality"))
    source = stripped_text(candidate.get("source") or extracted.get("source"))
    storage_uri = _storage_uri(candidate, bucket)
    missing = [
        name
        for name, value in {
            "asset_class": asset_class,
            "capture_date": capture_date,
            "modality": modality,
            "source": source,
            "storage_uri": storage_uri,
        }.items()
        if not value
    ]
    if missing:
        return None, f"missing_dataset_fields: {', '.join(missing)}"

    capture_start, capture_end = _capture_window(extracted, capture_date)
    dataset_id = _dataset_id(item, asset_class, capture_date, source)
    metadata: dict[str, Any] = {
        "asset_class": asset_class,
        "bbox": capture_geometry.get("bbox"),
        "block_id": candidate.get("block_id") or spatial_assignment.get("block_id"),
        "capture_end": capture_end,
        "capture_start": capture_start,
        "dataset_id": dataset_id,
        "modality": modality,
        "processing_state": "registered",
        "set_name": stripped_text(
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
    if isinstance(capture_geometry.get("capture_path"), Mapping):
        metadata["capture_path"] = capture_geometry["capture_path"]
    if isinstance(capture_geometry.get("footprint"), Mapping):
        metadata["footprint"] = capture_geometry["footprint"]
        metadata["geometry"] = capture_geometry["footprint"]
    elif isinstance(capture_geometry.get("point"), Mapping):
        metadata["geometry"] = capture_geometry["point"]
    elif isinstance(capture_geometry.get("capture_path"), Mapping):
        metadata["geometry"] = capture_geometry["capture_path"]
    if spatial_assignment.get("assignment_confidence"):
        metadata["assignment_confidence"] = spatial_assignment["assignment_confidence"]
    if spatial_assignment.get("route_id"):
        metadata["route_id"] = spatial_assignment["route_id"]
    i360_group = extracted.get("i360_segment_group")
    if isinstance(i360_group, Mapping) and i360_group.get("catalog_group_id"):
        metadata["catalog_group_id"] = i360_group["catalog_group_id"]
        metadata["catalog_group_kind"] = i360_group.get("catalog_group_kind")
        metadata["catalog_group_member_count"] = i360_group.get("segment_count")
        metadata["catalog_group_member_index"] = i360_group.get("member_index")
        metadata["catalog_group_member_set_ids"] = i360_group.get("member_set_ids")
        metadata["catalog_group_member_paths"] = i360_group.get(
            "member_relative_set_paths"
        )
        metadata["catalog_group"] = dict(i360_group)
    i360_embedded = extracted.get("i360_embedded_metadata")
    if isinstance(i360_embedded, Mapping):
        metadata["i360_embedded_metadata"] = dict(i360_embedded)
    planned_jobs = [dict(job) for job in jobs_by_set.get(report_set_id(item), [])]
    if planned_jobs:
        metadata["planned_derivative_jobs"] = planned_jobs
    vegetation_links = vegetation_index_product_links(planned_jobs)
    if not vegetation_links:
        vegetation_links = _existing_vegetation_index_products(extracted)
    if asset_class == "drone_multispectral" and vegetation_links:
        metadata["vegetation_index_products"] = vegetation_links
    return metadata, ""


def _existing_vegetation_index_products(
    extracted: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Return vegetation-index links already attached to set metadata."""

    products = extracted.get("vegetation_index_products")
    if not isinstance(products, Sequence) or isinstance(products, (str, bytes)):
        return []
    return [dict(item) for item in products if isinstance(item, Mapping)]


def _derivative_jobs_by_set(value: Any) -> dict[str, list[Mapping[str, Any]]]:
    """Group derivative job rows by source set ID."""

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
    prefix = stripped_text(candidate.get("destination_prefix"))
    if not prefix:
        return ""
    return s3_uri(bucket, prefix)


def _capture_window(extracted: Mapping[str, Any], capture_date: str) -> tuple[str, str]:
    """Return capture start/end timestamps, falling back to the full capture date."""

    start = stripped_text(extracted.get("capture_start"))
    end = stripped_text(extracted.get("capture_end"))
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

    explicit = stripped_text(item.get("dataset_id"))
    if explicit:
        return explicit
    set_id = report_set_id(item)
    if set_id:
        return set_id
    fields = [asset_class, capture_date, source, report_relative_set_path(item)]
    slug = DATASET_ID_RE.sub("-", "-".join(fields).lower()).strip("-")
    return slug or "map-ingestion-dataset"


def _skipped_set(item: Mapping[str, Any], reason: str) -> dict[str, Any]:
    """Build one skipped-set row for the registration report."""

    return skipped_report_set(item, reason)
