"""Build file- and set-level GPS metadata summaries for ingestion records."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from ingestion.media.altitude_summaries import (
    aggregate_altitude_summaries,
    altitude_summary_from_samples,
)


@dataclass(frozen=True)
class _GpsEvidenceKind:
    """Describe one set-level GPS evidence source and its summary key names.

    Attributes:
        metadata_key: File-record key holding this source's parsed GPS metadata.
        altitude_source: Source label passed to altitude aggregation.
        file_count_key: Summary key counting files carrying this evidence.
        parsed_file_count_key: Summary key counting files whose evidence parsed.
    """

    metadata_key: str
    altitude_source: str
    file_count_key: str
    parsed_file_count_key: str


@dataclass(frozen=True)
class GpsEvidence:
    """Collect every set-level projection for one GPS metadata source.

    Attributes:
        summary: Report-facing counts, endpoints, camera metadata, and altitude values.
        points: Valid longitude/latitude samples in file and source order.
        altitude_summary: Set-level altitude values including their source label.
    """

    summary: dict[str, Any]
    points: tuple[tuple[float, float], ...]
    altitude_summary: dict[str, Any]


@dataclass(frozen=True)
class SetGpsEvidence:
    """Keep ordered GPS sources and their shared set projection rules together.

    Attributes:
        sidecar: Evidence parsed from date-scoped sidecar records.
        embedded: Evidence parsed from date-scoped media metadata.
        inferred: Evidence inferred from I360 timestamp matches.
    """

    sidecar: GpsEvidence
    embedded: GpsEvidence
    inferred: GpsEvidence

    @classmethod
    def from_files(cls, files: Sequence[Mapping[str, Any]]) -> SetGpsEvidence:
        """Summarize each GPS source from the caller's already scoped file view.

        Args:
            files: File records in the order required by the enclosing set.

        Returns:
            Sidecar, embedded and inferred evidence with independent summaries.
        """
        return cls(
            sidecar=gps_evidence(files, source="sidecar"),
            embedded=gps_evidence(files, source="embedded"),
            inferred=gps_evidence(files, source="inferred"),
        )

    @property
    def embedded_and_inferred_points(self) -> tuple[tuple[float, float], ...]:
        """Return embedded points followed by inferred timestamp-match points."""
        return self.embedded.points + self.inferred.points

    def altitude_for_source(self, source: str) -> dict[str, Any]:
        """Select direct altitude evidence for a capture source.

        Args:
            source: Capture source token from the set path.

        Returns:
            Sidecar altitude when present, then embedded altitude. I360 returns
            an empty mapping. Inferred altitude never supplies set altitude.
        """
        if source.lower() == "i360":
            return {}
        return self.sidecar.altitude_summary or self.embedded.altitude_summary

    def geometry_with_provenance(
        self, geometry: Mapping[str, Any] | None
    ) -> Mapping[str, Any] | None:
        """Attach inferred provenance to a detached geometry when points contributed.

        Args:
            geometry: Existing capture geometry, when any points produced one.

        Returns:
            The original geometry without inferred points. Otherwise, a shallow
            copy with embedded, sidecar and timestamp-match source labels.
        """
        if not self.inferred.points or geometry is None:
            return geometry
        result = dict(geometry)
        sources = ["i360_timestamp_match"]
        if self.sidecar.points:
            sources.insert(0, "sidecar_gps")
        if self.embedded.points:
            sources.insert(0, "embedded_gps")
        result["geometry_source"] = "+".join(sources)
        result["sources"] = sources
        return result


_SIDECAR_GPS = _GpsEvidenceKind(
    metadata_key="sidecar_gps_metadata",
    altitude_source="sidecar_gps",
    file_count_key="sidecar_file_count",
    parsed_file_count_key="parsed_sidecar_file_count",
)
_EMBEDDED_GPS = _GpsEvidenceKind(
    metadata_key="embedded_gps_metadata",
    altitude_source="embedded_gps",
    file_count_key="media_file_count",
    parsed_file_count_key="parsed_media_file_count",
)
_GPS_EVIDENCE_KINDS = {
    "sidecar": _SIDECAR_GPS,
    "embedded": _EMBEDDED_GPS,
    "inferred": _GpsEvidenceKind(
        metadata_key="inferred_gps_metadata",
        altitude_source="i360_timestamp_match",
        file_count_key="media_file_count",
        parsed_file_count_key="matched_media_file_count",
    ),
}


def gps_file_summary(
    points: Sequence[tuple[float, float]],
    *,
    parsed: bool,
    reason: str | None = None,
    altitude_samples: Sequence[Any] = (),
) -> dict[str, Any]:
    """Build source-neutral GPS state for one ingested file.

    Point-list serialization remains with the embedded and sidecar owners because embedded
    extraction retains its complete bounded result while sidecars apply a separate sampling
    policy. This function owns the common status, endpoint, and altitude-provenance fields.

    Args:
        points: Valid ``(longitude, latitude)`` points in source order.
        parsed: Whether the source was successfully inspected.
        reason: Optional explanation for skipped or empty extraction.
        altitude_samples: Tagged altitude samples with reference metadata.

    Returns:
        Report-facing status, point count/endpoints, optional reason, and altitude summary.
    """

    summary: dict[str, Any] = {
        "parsed": parsed,
        "point_count": len(points),
        "first_point": list(points[0]) if points else None,
        "last_point": list(points[-1]) if points else None,
    }
    summary.update(altitude_summary_from_samples(altitude_samples))
    if reason is not None:
        summary["reason"] = reason
    return summary


def gps_evidence(
    files: Sequence[Mapping[str, Any]],
    *,
    source: Literal["sidecar", "embedded", "inferred"],
) -> GpsEvidence:
    """Build every set-level projection for one selected GPS metadata source.

    Args:
        files: File records belonging to one grouped media set.
        source: Sidecar, embedded, or inferred metadata to project.

    Returns:
        The report summary, ordered points, and source-labelled altitude summary derived from
        one selection of the source records.
    """

    kind = _GPS_EVIDENCE_KINDS[source]
    records = _gps_records(files, kind.metadata_key)
    altitude_summary = aggregate_altitude_summaries(
        records,
        altitude_source=kind.altitude_source,
    )
    return GpsEvidence(
        summary=_gps_summary(records, kind, altitude_summary),
        points=_gps_points(records),
        altitude_summary=altitude_summary,
    )


def _gps_summary(
    gps_records: Sequence[Mapping[str, Any]],
    kind: _GpsEvidenceKind,
    altitude_summary: Mapping[str, Any],
) -> dict[str, Any]:
    """Aggregate one GPS evidence source across a grouped media set.

    Args:
        gps_records: Selected file-level GPS metadata in source order.
        kind: Evidence source whose metadata key and summary key names apply.
        altitude_summary: Precomputed set-level altitude evidence for the selected source.

    Returns:
        Set-level counts, first and last populated parsed endpoints, and altitude evidence.
    """

    parsed_records = [item for item in gps_records if item.get("parsed")]
    first_point = next(
        (item.get("first_point") for item in parsed_records if item.get("first_point")), None
    )
    last_point = next(
        (
            item.get("last_point")
            for item in reversed(parsed_records)
            if item.get("last_point")
        ),
        None,
    )
    summary = {
        kind.file_count_key: len(gps_records),
        kind.parsed_file_count_key: len(parsed_records),
        "point_count": sum(int(item.get("point_count") or 0) for item in gps_records),
        "first_point": first_point,
        "last_point": last_point,
    }
    altitude = dict(altitude_summary)
    altitude.pop("altitude_source", None)
    summary.update(altitude)
    for field, summary_key in (
        ("camera_make", "camera_makes"),
        ("camera_model", "camera_models"),
        ("capture_datetime", "capture_datetimes"),
        ("capture_datetime_source", "capture_datetime_sources"),
    ):
        values = sorted(
            {
                str(item[field])
                for item in gps_records
                if isinstance(item.get(field), str) and str(item[field]).strip()
            }
        )
        if values:
            summary[summary_key] = values
    return summary


def _gps_records(
    files: Sequence[Mapping[str, Any]],
    metadata_key: str,
) -> list[Mapping[str, Any]]:
    """Collect object-shaped GPS metadata for one source across file records.

    Args:
        files: File records belonging to one grouped media set.
        metadata_key: File-record key holding the source's parsed GPS metadata.

    Returns:
        The present metadata mappings in file order.
    """

    return [
        item[metadata_key] for item in files if isinstance(item.get(metadata_key), Mapping)
    ]


def _gps_points(
    gps_records: Sequence[Mapping[str, Any]],
) -> tuple[tuple[float, float], ...]:
    """Collect parsed GPS point samples from selected file metadata."""

    points: list[tuple[float, float]] = []
    for metadata in gps_records:
        for point in metadata.get("points", []):
            if not isinstance(point, Sequence) or len(point) != 2:
                continue
            try:
                points.append((float(point[0]), float(point[1])))
            except (TypeError, ValueError):
                continue
    return tuple(points)


__all__ = [
    "GpsEvidence",
    "SetGpsEvidence",
    "gps_evidence",
    "gps_file_summary",
]
