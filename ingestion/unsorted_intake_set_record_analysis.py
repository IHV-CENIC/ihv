"""Derive capture, spatial, and sorting evidence for unsorted-intake set records.

The analysis owner consumes enriched file records and grouped S3 members. It
builds the derived report payloads without owning file mutation or final record
envelope assembly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence, TYPE_CHECKING, cast

from ingestion.gps_metadata_summary import gps_evidence as _gps_evidence
from ingestion.capture_date_scope import same_date_capture_files as _same_date_capture_files
from ingestion.s3_media_objects import S3MediaObject as _S3MediaObject
from ingestion.spatial_assignment import (
    assign_points_to_block as _assign_points_to_block,
    candidate_block_id_for_assignment as _candidate_block_id_for_assignment,
)
from ingestion.spatial_capture_context import (
    SpatialCaptureContext as _SpatialCaptureContext,
)
from ingestion.spatial_capture_geometry import (
    build_capture_geometry as _build_capture_geometry,
)
from ingestion.spatial_kml import SpatialBoundaryPolygons as _SpatialBoundaryPolygons
from ingestion.split_candidates import build_split_candidate as _build_split_candidate
from ingestion.unsorted_intake_extracted_metadata import (
    build_extracted_metadata as _build_extracted_metadata,
)
from ingestion.unsorted_intake_metadata import classification as _classify_unsorted_files
from ingestion.unsorted_intake_paths import (
    capture_date_for_set as _capture_date_for_set,
    set_id_for_path as _set_id_for_path,
    set_name_from_path as _set_name_from_path,
    source_from_path as _source_from_path,
)
from ingestion.unsorted_sorting_candidate import (
    build_sorting_candidate as _build_sorting_candidate,
)

if TYPE_CHECKING:
    from ingestion.unsorted_intake_sets import SetRecordOptions


@dataclass(frozen=True)
class SetRecordAnalysis:
    """Derived report payloads for one enriched unsorted-intake set.

    Attributes:
        set_id: Stable identifier derived from source, capture date, and set name.
        classification: Source and file-evidence classification payload.
        extracted_metadata: Nested capture, GPS, altitude, and spatial metadata payload.
        sorting_candidate: Proposed sorted destination and its assignment evidence.
    """

    set_id: str
    classification: dict[str, Any]
    extracted_metadata: dict[str, Any]
    sorting_candidate: dict[str, Any]


def analyze_set_record(
    bucket: str,
    relative_set_path: str,
    members: Sequence[_S3MediaObject],
    files: Sequence[Mapping[str, Any]],
    *,
    options: SetRecordOptions,
) -> SetRecordAnalysis:
    """Build derived capture, spatial, and sorting evidence for one set.

    GPS summaries and spatial evidence use the date-scoped file view. Embedded points
    and inferred I360 timestamp matches both contribute to spatial assignment and geometry.
    Altitude selection uses sidecar or embedded evidence; I360 sets omit that selection.

    Args:
        bucket: S3 bucket that owns the capture set.
        relative_set_path: Grouped path relative to the unsorted source prefix.
        members: Ordered S3 objects that belong to the set.
        files: Enriched serialized records for ``members``.
        options: Shared spatial and destination settings for the intake report.

    Returns:
        Immutable derived payloads ready for the enclosing set-record envelope.
    """

    source = _source_from_path(relative_set_path)
    set_name = _set_name_from_path(relative_set_path)
    gps_files = _same_date_capture_files(files, relative_set_path)
    capture = _capture_date_for_set(gps_files, relative_set_path, list(members))
    gps_files = _same_date_capture_files(
        gps_files, relative_set_path, capture_date=capture["capture_date"]
    )
    classification = _classify_unsorted_files(source, files)
    sidecar_gps = _gps_evidence(gps_files, source="sidecar")
    embedded_gps = _gps_evidence(gps_files, source="embedded")
    altitude_summary = (
        sidecar_gps.altitude_summary or embedded_gps.altitude_summary
        if source.lower() != "i360"
        else {}
    )
    capture_context = _SpatialCaptureContext.from_classification(
        source=source,
        classification=classification,
        altitude_summary=altitude_summary,
    )
    sidecar_points = sidecar_gps.points
    inferred_gps = _gps_evidence(gps_files, source="inferred")
    embedded_points = embedded_gps.points + inferred_gps.points
    spatial_assignment = _spatial_assignment(
        sidecar_points,
        embedded_points,
        options.spatial_boundaries,
        options.boundary_source,
        capture_context=capture_context,
    )
    split_candidate = _build_split_candidate(
        gps_files,
        spatial_boundaries=options.spatial_boundaries,
        spatial_assignment=spatial_assignment,
        capture_context=capture_context,
    )
    capture_geometry = _build_capture_geometry(sidecar_points, embedded_points)
    set_id = _set_id_for_path(source, capture["capture_date"], set_name, relative_set_path)
    sorting_spatial_assignment = spatial_assignment
    assigned_block = _candidate_block_id_for_assignment(spatial_assignment)
    if split_candidate and split_candidate.get("candidate"):
        assigned_block = None
        sorting_spatial_assignment = dict(spatial_assignment or {})
        split_reason = str(
            split_candidate.get("message")
            or "ordered GPS evidence contains distinct block-route sections"
        )
        sorting_spatial_assignment["reasons"] = [
            *[
                str(reason)
                for reason in cast(
                    Iterable[object], sorting_spatial_assignment.get("reasons") or []
                )
            ],
            split_reason,
        ]
    sorting_candidate = _build_sorting_candidate(
        bucket,
        options.sorted_prefix,
        block_id=assigned_block,
        capture_date=capture["capture_date"],
        source=source,
        set_name=set_name,
        classification=classification,
        spatial_assignment=sorting_spatial_assignment,
    )
    extracted_metadata = _build_extracted_metadata(
        files,
        capture=capture,
        source=source,
        set_name=set_name,
        spatial_assignment=spatial_assignment,
        split_candidate=split_candidate,
        capture_geometry=capture_geometry,
        set_id=set_id,
        sidecar_gps=sidecar_gps,
        embedded_gps=embedded_gps,
        inferred_gps=inferred_gps,
    )
    return SetRecordAnalysis(
        set_id=set_id,
        classification=classification,
        extracted_metadata=extracted_metadata,
        sorting_candidate=sorting_candidate,
    )


def _spatial_assignment(
    sidecar_points: Sequence[tuple[float, float]],
    embedded_points: Sequence[tuple[float, float]],
    spatial_boundaries: _SpatialBoundaryPolygons | None,
    boundary_source: str | None,
    *,
    capture_context: _SpatialCaptureContext,
) -> dict[str, object] | None:
    """Assign available capture points to a block when boundaries are configured.

    Args:
        sidecar_points: Coordinates parsed from text sidecars.
        embedded_points: Embedded coordinates and inferred I360 timestamp matches.
        spatial_boundaries: Optional typed field and UgCS boundary geometry.
        boundary_source: Optional provenance path for the boundary geometry.
        capture_context: Source and classification evidence for assignment policy.

    Returns:
        Spatial assignment evidence, or ``None`` when no boundaries are configured.
    """

    if spatial_boundaries is None:
        return None
    return _assign_points_to_block(
        [*sidecar_points, *embedded_points],
        spatial_boundaries,
        boundary_source=boundary_source,
        capture_context=capture_context,
    )


__all__ = ["SetRecordAnalysis", "analyze_set_record"]
