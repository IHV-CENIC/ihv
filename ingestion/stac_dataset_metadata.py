"""Build catalog dataset metadata from prepared map-ingestion report sets."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ingestion.report_sets import (
    report_relative_set_path,
    report_set_id,
    report_set_name,
)
from ingestion.stac_dataset_enrichment import build_dataset_metadata_enrichment
from ingestion.sorting_candidates import (
    SORTING_CANDIDATE_NOT_READY_REASON,
    ready_sorting_candidate,
)
from storage.s3_uri import parse_s3_uri, s3_uri
from common.text_values import identifier_slug as _identifier_slug
from common.text_values import stripped_text as _stripped_text


def build_dataset_metadata(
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
        build_dataset_metadata_enrichment(
            asset_class=asset_class,
            extracted=extracted,
            capture_geometry=capture_geometry,
            spatial_assignment=spatial_assignment,
            planned_jobs=planned_jobs,
        )
    )
    return metadata, ""


def group_derivative_jobs_by_set(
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


__all__ = ["build_dataset_metadata", "group_derivative_jobs_by_set"]
