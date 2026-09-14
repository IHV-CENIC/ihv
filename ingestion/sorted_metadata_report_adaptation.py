"""Adapt current-intake records with sorted-report-specific metadata.

This module owns sorted-path parsing, sidecar pairing and content evidence, and coordinate
summaries. Current-intake assembly and embedded-GPS cache status belong to
:mod:`ingestion.sorted_metadata_report_assembly`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Mapping, Sequence

from ingestion.metadata_file_contracts import (
    TEXT_SIDECAR_EXTENSIONS as _TEXT_SIDECAR_EXTENSIONS,
    SidecarLoader as _SidecarLoader,
)
from ingestion.metadata_report_files import (
    media_for_sidecar as _media_for_sidecar,
    sidecar_content_metadata as _sidecar_content_metadata,
    sidecars_for_media as _sidecars_for_media,
)
from ingestion.prefixes import sorted_collection_path
from ingestion.sorted_paths import parse_sorted_set_path as _parse_sorted_set_path
from ingestion.sorted_set_metadata_coordinates import (
    coordinate_summary as _coordinate_summary,
)

if TYPE_CHECKING:
    from ingestion.metadata_report_options import MetadataReportOptions


def adapt_sorted_set_record_for_validation(
    record: Mapping[str, Any],
    *,
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    sidecar_loader: _SidecarLoader,
) -> dict[str, Any]:
    """Add sorted path and sidecar metadata to one current-intake set record.

    Args:
        record: Set record produced by the shared unsorted-intake builder.
        config: Sorted metadata report options controlling sidecar parsing.
        bucket: S3 bucket containing the set files.
        sorted_prefix: Prefix used to construct paired object keys.
        sidecar_loader: Loader for parseable text-sidecar content.

    Returns:
        A copied set record enriched for sorted-path validation.
    """

    adapted = dict(record)
    relative_parent = str(record.get("relative_set_path") or "").strip("/")
    path_parts = _parse_sorted_set_path(sorted_collection_path(relative_parent, sorted_prefix))
    path_metadata = {
        "block_id": path_parts.block_id,
        **(
            {"route_boundary_id": path_parts.route_boundary_id}
            if path_parts.route_boundary_id
            else {}
        ),
        "capture_date": path_parts.capture_date,
        "source": path_parts.source,
        "set_name": path_parts.set_name,
        "review_notes": list(path_parts.review_notes),
    }
    source_files = [dict(source_file) for source_file in record.get("files", [])]
    media_keys = {
        str(file_record["key"])
        for file_record in source_files
        if file_record.get("role") == "media"
    }
    sidecar_keys = {
        str(file_record["key"])
        for file_record in source_files
        if file_record.get("role") == "sidecar"
    }
    files: list[dict[str, Any]] = []
    for file_record in source_files:
        file_record["relative_parent"] = relative_parent
        file_record["path_metadata"] = path_metadata
        if file_record.get("role") == "media":
            linked_sidecars = _sidecars_for_media(
                str(file_record["relative_path"]),
                sorted_prefix=sorted_prefix,
                sidecar_keys=sidecar_keys,
            )
            file_record["sidecar_keys"] = _unique_strings(
                [*file_record.get("sidecar_keys", []), *linked_sidecars]
            )
        elif file_record.get("role") == "sidecar":
            file_record["paired_media_keys"] = _media_for_sidecar(
                str(file_record["relative_path"]),
                sorted_prefix=sorted_prefix,
                media_keys=media_keys,
            )
        _add_sorted_text_sidecar_metadata(
            file_record,
            config=config,
            bucket=bucket,
            sidecar_loader=sidecar_loader,
        )
        files.append(file_record)
    adapted["files"] = files
    extracted_metadata = dict(record.get("extracted_metadata") or {})
    extracted_metadata["classification"] = dict(record.get("classification") or {})
    extracted_metadata["coordinate_summary"] = _coordinate_summary(
        files,
        extracted_metadata.get("capture_geometry"),
        extracted_metadata.get("spatial_assignment"),
        sidecar_summary=extracted_metadata.get("sidecar_gps_summary") or {},
        embedded_summary=extracted_metadata.get("embedded_gps_summary") or {},
        altitude_summary=extracted_metadata.get("altitude_summary"),
    )
    adapted["extracted_metadata"] = extracted_metadata
    adapted["set_prefix"] = "/".join(
        part for part in (sorted_prefix.strip("/"), relative_parent) if part
    )
    return adapted


def _unique_strings(values: Sequence[Any]) -> list[str]:
    """Return non-empty strings in first-seen order."""

    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value or "")
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def _add_sorted_text_sidecar_metadata(
    file_record: dict[str, Any],
    *,
    config: MetadataReportOptions,
    bucket: str,
    sidecar_loader: _SidecarLoader,
) -> None:
    """Preserve sorted-report text-sidecar summaries on current intake records."""

    extension = str(file_record.get("extension") or "")
    if (
        file_record.get("role") != "sidecar"
        or not config.parse_sidecar_content
        or extension not in _TEXT_SIDECAR_EXTENSIONS
    ):
        return
    file_record["sidecar_content_metadata"] = _sidecar_content_metadata(
        bucket=bucket,
        key=str(file_record["key"]),
        endpoint_url=config.endpoint_url,
        max_sidecar_bytes=config.max_sidecar_bytes,
        sidecar_loader=sidecar_loader,
        extension=extension,
    )


__all__ = ["adapt_sorted_set_record_for_validation"]
