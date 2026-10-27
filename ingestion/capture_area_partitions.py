"""Draft per-area image-family plans without authorizing processing.

Folder boundaries retain physical lineage. Camera centers only suggest area membership.
They do not measure image coverage or prove that a mission completed, resumed, or restarted.
Every product remains held for those reviews, including products with no candidate images.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import math
from typing import Any
from zoneinfo import ZoneInfo

from GIS.kmz.kml_polygon_geometry import point_in_polygon, point_segment_distance
from ingestion.geojson_polygon_geometry import polygon_groups_from_geojson, PolygonRings

_SPECTRAL_BANDS = {"Green", "Red", "RedEdge", "NIR"}
_CAPTURE_ZONE = ZoneInfo("America/Los_Angeles")


@dataclass(frozen=True)
class CaptureFamily:
    """Retain one exposure's images and ordered telemetry within a physical source.

    ``family_id`` is local to the source. ``images`` contains band/key pairs, including
    the optional RGB original. ``captured_at`` uses a calibrated, timezone-aware clock.
    Missing position or time remains explicit. Sequence numbers must be positive and unique.
    """

    family_id: str
    sequence: int
    captured_at: datetime | None
    position: tuple[float, float] | None
    images: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class CaptureSource:
    """Retain one physical source and its complete exposure-family inventory.

    ``capture_date`` is the Pacific capture day. ``capture_profile`` identifies the proposed
    compatible processing profile. Equal profile labels still require compatibility review.
    A source or its contiguous runs must not be assumed to represent a mission attempt.
    """

    source_id: str
    capture_date: str
    capture_profile: str
    families: tuple[CaptureFamily, ...]


def plan_capture_area_partitions(
    sources: Sequence[CaptureSource],
    areas: Mapping[str, Mapping[str, object]],
) -> dict[str, Any]:
    """Return a deterministic review ledger and one draft product per survey area.

    Args:
        sources: Explicit same-day, same-profile sources with whole multispectral families.
        areas: Area identities mapped to Polygon or MultiPolygon GeoJSON geometries.

    Returns:
        Detached JSON data with every family, candidate membership, unresolved families,
        and ordered source runs. No file is moved, deduplicated, or approved. Runs show
        assignment changes and sequence gaps, not inferred aborts or restarts. The digest
        binds geometry, source identities, images, telemetry, and proposed membership.

    Raises:
        ValueError: If source identity, date, profile, family identity, sequence, image keys,
            or area geometry cannot support an unambiguous review ledger.
    """
    ordered = sorted(sources, key=lambda source: source.source_id)
    if not ordered or not areas:
        raise ValueError("Sources and survey areas are required")
    _validate_sources(ordered)
    polygons = {
        name: _area_polygons(name, geometry) for name, geometry in sorted(areas.items())
    }
    families: list[dict[str, Any]] = []
    source_rows: list[dict[str, Any]] = []
    runs: list[dict[str, Any]] = []
    for source in ordered:
        rows = [
            _family_row(source.source_id, family, polygons)
            for family in sorted(source.families, key=lambda family: family.sequence)
        ]
        families.extend(rows)
        times = [row["captured_at"] for row in rows]
        source_rows.append(
            {
                "source_id": source.source_id,
                "family_count": len(rows),
                "time_order_status": (
                    "unknown"
                    if not times or any(time is None for time in times)
                    else "ordered"
                    if all(a < b for a, b in zip(times, times[1:]))
                    else "nonmonotonic"
                ),
            }
        )
        runs.extend(_source_runs(source.source_id, rows))
    products = [
        {
            "area_id": name,
            "status": "review_required",
            "coverage_status": "unknown",
            "attempt_status": "unknown",
            "required_reviews": [
                "scan_membership",
                "edge_context",
                "attempts",
                "source_compatibility",
                "coverage",
                "native_quality",
            ],
            "family_refs": [
                row["family_ref"]
                for row in families
                if row["assignment_status"] == "candidate" and row["area_ids"] == [name]
            ],
        }
        for name in polygons
    ]
    report = {
        "schema_version": 1,
        "purpose": "area_partition_review_only",
        "capture_date": ordered[0].capture_date,
        "capture_profile": ordered[0].capture_profile,
        "assignment_basis": "camera_center_in_route_polygon",
        "areas": deepcopy(dict(sorted(areas.items()))),
        "input_family_count": len(families),
        "sources": source_rows,
        "families": families,
        "source_runs": runs,
        "products": products,
        "review_family_refs": [
            row["family_ref"] for row in families if row["assignment_status"] != "candidate"
        ],
    }
    digest = sha256(
        json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    return {**report, "plan_sha256": digest}


def _validate_sources(sources: Sequence[CaptureSource]) -> None:
    """Reject identities that would lose or merge physical input records."""
    seen_sources: set[str] = set()
    seen_keys: set[str] = set()
    for source in sources:
        if not source.source_id or source.source_id in seen_sources:
            raise ValueError("Physical source IDs must be nonempty and unique")
        seen_sources.add(source.source_id)
        if date.fromisoformat(source.capture_date).isoformat() != source.capture_date:
            raise ValueError("Capture dates must use ISO calendar dates")
        if source.capture_date != sources[0].capture_date:
            raise ValueError("Capture sources must share one Pacific capture date")
        if not source.capture_profile or source.capture_profile != sources[0].capture_profile:
            raise ValueError("Capture sources must share one processing profile")
        seen_families: set[str] = set()
        seen_sequences: set[int] = set()
        for family in source.families:
            if not family.family_id or family.family_id in seen_families:
                raise ValueError("Family IDs must be nonempty and unique within a source")
            if (
                type(family.sequence) is not int
                or family.sequence <= 0
                or family.sequence in seen_sequences
            ):
                raise ValueError(
                    "Family sequences must be positive and unique within a source"
                )
            seen_families.add(family.family_id)
            seen_sequences.add(family.sequence)
            if family.captured_at is not None:
                if family.captured_at.utcoffset() is None:
                    raise ValueError("Capture timestamps must include a timezone")
                if (
                    family.captured_at.astimezone(_CAPTURE_ZONE).date().isoformat()
                    != source.capture_date
                ):
                    raise ValueError(
                        "Exposure time differs from the declared Pacific capture date"
                    )
            for band, key in family.images:
                if not band or not key or key in seen_keys:
                    raise ValueError("Each source image must have one band and one unique key")
                seen_keys.add(key)


def _area_polygons(name: str, geometry: Mapping[str, object]) -> list[PolygonRings]:
    """Validate polygon input before using the shared geometry decoder."""
    if not name or geometry.get("type") not in {"Polygon", "MultiPolygon"}:
        raise ValueError("Each survey area must have an ID and polygon geometry")
    raw = geometry.get("coordinates")
    groups = [raw] if geometry["type"] == "Polygon" else raw
    if not isinstance(groups, list) or not groups:
        raise ValueError("Survey area polygons cannot be empty")
    for group in groups:
        if not isinstance(group, list) or not group:
            raise ValueError("Survey area rings cannot be empty")
        for ring in group:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError(
                    "Survey area rings must be closed with at least four positions"
                )
            if any(
                not isinstance(point, (list, tuple))
                or len(point) < 2
                or not _valid_position(tuple(point[:2]))
                for point in ring
            ):
                raise ValueError("Survey area coordinates must be finite WGS-84 positions")
    return polygon_groups_from_geojson(geometry)


def _valid_position(point: tuple[float, float] | None) -> bool:
    """Return whether a camera or polygon position is finite and in WGS-84 bounds."""
    return (
        point is not None
        and all(math.isfinite(value) for value in point)
        and (abs(point[0]) <= 180 and abs(point[1]) <= 90)
    )


def _family_row(
    source_id: str, family: CaptureFamily, areas: Mapping[str, list[PolygonRings]]
) -> dict[str, Any]:
    """Preserve one complete input family and its tentative geometric assignment."""
    point = family.position if _valid_position(family.position) else None
    matches: list[str] = []
    touching = False
    if point is not None:
        lon, lat = point
        for name, groups in areas.items():
            for rings in groups:
                on_edge = any(
                    point_segment_distance(lon, lat, *a, *b) <= 1e-12
                    for ring in rings
                    for a, b in zip(ring, ring[1:])
                )
                touching |= on_edge
                if on_edge or (
                    point_in_polygon(lon, lat, rings[0])
                    and not any(point_in_polygon(lon, lat, hole) for hole in rings[1:])
                ):
                    matches.append(name)
                    break
    bands = Counter(band for band, _ in family.images)
    complete = (
        set(bands) - {"RGB"} == _SPECTRAL_BANDS
        and all(bands[band] == 1 for band in _SPECTRAL_BANDS)
        and bands["RGB"] <= 1
    )
    status = (
        "incomplete_family"
        if not complete
        else "unlocated"
        if point is None
        else "boundary"
        if touching
        else "outside"
        if not matches
        else "ambiguous"
        if len(matches) > 1
        else "candidate"
    )
    return {
        "family_ref": [source_id, family.family_id],
        "sequence": family.sequence,
        "captured_at": (
            family.captured_at.astimezone(timezone.utc).isoformat()
            if family.captured_at
            else None
        ),
        "position": list(point) if point is not None else None,
        "images": [list(image) for image in sorted(family.images)],
        "area_ids": matches,
        "assignment_status": status,
    }


def _source_runs(source_id: str, rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep contiguous assignment runs without guessing mission-attempt boundaries."""
    runs: list[dict[str, Any]] = []
    for row in rows:
        if (
            not runs
            or runs[-1]["area_ids"] != row["area_ids"]
            or runs[-1]["assignment_status"] != row["assignment_status"]
            or runs[-1]["end_sequence"] + 1 != row["sequence"]
        ):
            runs.append(
                {
                    "source_id": source_id,
                    "area_ids": list(row["area_ids"]),
                    "assignment_status": row["assignment_status"],
                    "start_sequence": row["sequence"],
                    "family_refs": [],
                }
            )
        runs[-1]["end_sequence"] = row["sequence"]
        runs[-1]["family_refs"].append(list(row["family_ref"]))
    return runs
