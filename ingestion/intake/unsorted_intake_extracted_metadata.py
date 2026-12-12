"""Build extracted metadata payloads for unsorted intake set records.

The set planner owns grouping objects, selecting sorting candidates, and assembling the final
record envelope. This module owns the nested ``extracted_metadata`` block that summarizes file
roles, required tools, GPS evidence, capture geometry, altitude, and metadata cross-references.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from ingestion.media.extractor.output_summary import extractor_output_summary
from ingestion.media.extractor.requirements import (
    required_extractor_packages,
    required_tools,
)
from ingestion.media.gps_evidence.summary import SetGpsEvidence
from ingestion.media.i360_embedded_metadata import i360_embedded_metadata_reference
from ingestion.spatial.spatial_record_candidates import build_spatial_record_candidates
from common.values.summary_values import sorted_string_counts


def build_extracted_metadata(
    files: Sequence[Mapping[str, Any]],
    *,
    capture: Mapping[str, str | None],
    source: str,
    set_name: str,
    spatial_assignment: Mapping[str, object] | None,
    split_candidate: Mapping[str, Any] | None,
    capture_geometry: Mapping[str, Any] | None,
    set_id: str,
    gps: SetGpsEvidence,
) -> dict[str, Any]:
    """Build the report metadata block for one unsorted intake set.

    Inferred points add their own summary and geometry source label. They do not supply
    the set altitude: non-I360 sets prefer sidecar altitude, then embedded altitude.

    Args:
        files: Serialized file records for a grouped unsorted set.
        capture: Capture-date payload from path and filename inference.
        source: Source text parsed from the set path.
        set_name: Set folder or logical set name.
        spatial_assignment: Optional GIS block-assignment payload.
        split_candidate: Optional split-candidate payload from ordered GPS evidence.
        capture_geometry: Optional point or line geometry built from GPS evidence.
        set_id: Stable set identifier used by spatial-record candidates.
        gps: Precomputed ordered GPS sources from date-scoped file records.

    Returns:
        Nested ``extracted_metadata`` payload for the set record.
    """

    metadata: dict[str, Any] = {
        "capture_date": capture["capture_date"],
        "capture_date_source": capture["source"],
        "source": source,
        "set_name": set_name,
        "extensions": sorted({str(item["extension"]) for item in files}),
        "media_kind_counts": sorted_string_counts(item["media_kind"] for item in files),
        "sidecar_count": sum(1 for item in files if item["role"] == "sidecar"),
        "required_tools": required_tools(files),
        "required_extractor_packages": required_extractor_packages(files),
        "extractor_outputs_summary": extractor_output_summary(files),
        "sidecar_gps_summary": gps.sidecar.summary,
        "embedded_gps_summary": gps.embedded.summary,
        "filename_datetime_tokens": sorted(
            {
                str(item["filename_metadata"]["date_token"])
                for item in files
                if item["filename_metadata"].get("date_token")
            }
        ),
        "multispectral_bands": sorted(
            {
                str(item["filename_metadata"]["multispectral_band"])
                for item in files
                if item["filename_metadata"].get("multispectral_band")
            }
        ),
    }
    if gps.inferred.points:
        metadata["inferred_gps_summary"] = gps.inferred.summary
    capture_geometry = gps.geometry_with_provenance(capture_geometry)
    altitude = gps.altitude_for_source(source)
    if altitude:
        metadata["altitude_summary"] = altitude
    if spatial_assignment is not None:
        metadata["spatial_assignment"] = spatial_assignment
    if split_candidate is not None:
        metadata["split_candidate"] = dict(split_candidate)
    if capture_geometry is not None:
        metadata["capture_geometry"] = capture_geometry
        metadata["spatial_record_candidates"] = build_spatial_record_candidates(
            set_id,
            capture_geometry,
            spatial_assignment,
        )
    i360_embedded_metadata = i360_embedded_metadata_reference(
        source,
        metadata["embedded_gps_summary"],
    )
    if i360_embedded_metadata is not None:
        metadata["i360_embedded_metadata"] = i360_embedded_metadata
    return metadata


__all__ = ["build_extracted_metadata"]
