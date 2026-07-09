"""GPS sidecar loading, parsing, and summary helpers for intake metadata."""

from __future__ import annotations

import re
import csv
from collections.abc import Mapping
from typing import Any

from map.ingestion.altitude_metadata import (
    AltitudeSample,
    altitude_reference_for_tag,
    altitude_sample,
    altitude_summary_from_samples,
)
from map.ingestion.metadata_report_files import SidecarLoader
from scripts.ihv_sorter.gps_parsing import (
    coerce_gps_point,
    parse_csv_points_text,
    parse_gpx_points_text,
    parse_labeled_or_pair_points,
)
from scripts.ihv_sorter.gps_sampling import sample_gps_points

MRK_LAT_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*,\s*Lat\b", re.IGNORECASE)
MRK_LON_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*,\s*Lon\b", re.IGNORECASE)
MRK_ALT_RE = re.compile(
    r"(-?\d+(?:\.\d+)?)\s*,\s*(Ellh|HMSL|Alt|Altitude)\b",
    re.IGNORECASE,
)
SRT_ALT_FIELD_RE = re.compile(
    r"(?:^|[\[\s,;])"
    r"(?P<label>"
    r"rel_alt|relative_alt|relative_altitude|relativealtitude|"
    r"abs_alt|absolute_alt|absolute_altitude|absolutealtitude|"
    r"gps_alt|gps_altitude|gpsaltitude|altitude|alt"
    r")\s*[:=]\s*"
    r"(?P<value>[-+]?(?:\d+(?:\.\d*)?|\.\d+))",
    re.IGNORECASE,
)
GPX_ELEVATION_RE = re.compile(r"<ele>\s*([^<]+?)\s*</ele>", re.IGNORECASE)
GPS_SIDECAR_EXTENSIONS = {".csv", ".gpx", ".mrk", ".nav", ".obs", ".srt"}
PARSEABLE_GPS_SIDECAR_EXTENSIONS = {".csv", ".gpx", ".mrk", ".srt"}
MAX_SERIALIZED_GPS_POINTS = 500
_RELATIVE_ALTITUDE_LABELS = ("relalt", "relativealt", "relativealtitude")
_ABSOLUTE_ALTITUDE_LABELS = (
    "hmsl",
    "gpsalt",
    "gpsaltitude",
    "absalt",
    "absolutealt",
    "absolutealtitude",
    "ellh",
    "ele",
    "elevation",
    "alt",
    "altitude",
)


def sidecar_gps_metadata(
    bucket: str,
    key: str,
    extension: str,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
) -> dict[str, Any]:
    """Load and summarize GPS hints from a supported text sidecar object.

    Args:
        bucket: S3 bucket that owns the sidecar object.
        key: Object key for the sidecar file.
        extension: Lowercase sidecar extension, including the leading dot.
        endpoint_url: Optional S3 endpoint passed through to the loader.
        max_sidecar_bytes: Maximum sidecar byte count the loader may read.
        parse_sidecar_content: Whether content parsing is enabled for this report run.
        sidecar_loader: Callable that returns sidecar text or ``None`` when the object should
            not be loaded.

    Returns:
        Serialized sidecar GPS metadata with parse status, point counts, optional sampled
        points, and altitude summary fields when present.
    """

    if not parse_sidecar_content:
        return {
            "parsed": False,
            "reason": "sidecar content parsing disabled",
            "point_count": 0,
        }
    if extension not in PARSEABLE_GPS_SIDECAR_EXTENSIONS:
        return {
            "parsed": False,
            "reason": "unsupported GPS sidecar text extension",
            "point_count": 0,
        }
    text = sidecar_loader(bucket, key, endpoint_url, max_sidecar_bytes)
    if text is None:
        return {
            "parsed": False,
            "reason": "not loaded or exceeded max_sidecar_bytes",
            "point_count": 0,
        }
    points = parse_sidecar_gps_points_text(text, extension)
    altitude_samples = parse_sidecar_altitude_samples_text(text, extension)
    metadata = build_sidecar_gps_summary(
        points,
        parsed=True,
        reason=None,
        altitude_samples=altitude_samples,
    )
    if points:
        metadata["points"] = [
            list(point) for point in sample_gps_points(points, MAX_SERIALIZED_GPS_POINTS)
        ]
    return metadata


def parse_sidecar_gps_points_text(
    text: str,
    extension: str,
) -> list[tuple[float, float]]:
    """Parse GPS points from supported sidecar text into ``(lon, lat)`` pairs."""
    extension = extension.lower()
    if extension == ".csv":
        return parse_csv_points_text(text)
    if extension == ".gpx":
        return parse_gpx_points_text(text)
    if extension == ".srt":
        return parse_labeled_or_pair_points(text)
    if extension == ".mrk":
        return parse_mrk_points_text(text)
    return []


def parse_sidecar_altitudes_text(text: str, extension: str) -> list[float]:
    """Parse altitude samples from supported sidecar text."""

    return [
        sample.altitude_m
        for sample in parse_sidecar_altitude_samples_text(text, extension)
    ]


def parse_sidecar_altitude_samples_text(
    text: str,
    extension: str,
) -> list[AltitudeSample]:
    """Parse altitude samples plus selected source tags from supported sidecars."""

    extension = extension.lower()
    if extension == ".csv":
        return _parse_csv_altitude_samples_text(text)
    if extension == ".gpx":
        return _parse_gpx_altitude_samples_text(text)
    if extension == ".srt":
        return _parse_srt_altitude_samples_text(text)
    if extension == ".mrk":
        return _parse_mrk_altitude_samples_text(text)
    return []


def parse_mrk_points_text(text: str) -> list[tuple[float, float]]:
    """Parse DJI MRK timestamp lines into ``(lon, lat)`` coordinate pairs."""

    points: list[tuple[float, float]] = []
    for line in text.splitlines():
        lat_match = MRK_LAT_RE.search(line)
        lon_match = MRK_LON_RE.search(line)
        if not lat_match or not lon_match:
            continue
        point = coerce_gps_point(lon_match.group(1), lat_match.group(1))
        if point is not None:
            points.append(point)
    return points


def _parse_srt_altitudes_text(text: str) -> list[float]:
    """Parse preferred DJI subtitle altitude fields one caption line at a time."""

    return [sample.altitude_m for sample in _parse_srt_altitude_samples_text(text)]


def _parse_srt_altitude_samples_text(text: str) -> list[AltitudeSample]:
    """Parse preferred DJI subtitle altitude fields one caption line at a time."""

    samples: list[AltitudeSample] = []
    for line in text.splitlines():
        sample = _preferred_altitude_sample_from_matches(
            _altitude_matches_from_srt_line(line)
        )
        if sample is not None:
            samples.append(sample)
    return samples


def _parse_csv_altitudes_text(text: str) -> list[float]:
    """Parse altitude columns from CSV sidecars."""

    return [sample.altitude_m for sample in _parse_csv_altitude_samples_text(text)]


def _parse_csv_altitude_samples_text(text: str) -> list[AltitudeSample]:
    """Parse altitude columns from CSV sidecars."""

    rows = csv.DictReader(text.splitlines())
    samples: list[AltitudeSample] = []
    for row in rows:
        sample = _preferred_altitude_sample_from_matches(
            {
                _normalize_altitude_label(key): [(str(key), value)]
                for key, value in row.items()
                if key is not None
            }
        )
        if sample is not None:
            samples.append(sample)
    return samples


def _parse_gpx_altitudes_text(text: str) -> list[float]:
    """Parse GPX trackpoint elevations."""

    return [sample.altitude_m for sample in _parse_gpx_altitude_samples_text(text)]


def _parse_gpx_altitude_samples_text(text: str) -> list[AltitudeSample]:
    """Parse GPX trackpoint elevations."""

    samples: list[AltitudeSample] = []
    for match in GPX_ELEVATION_RE.finditer(text):
        sample = altitude_sample(
            match.group(1),
            tag="ele",
            reference=altitude_reference_for_tag("ele"),
        )
        if sample is not None:
            samples.append(sample)
    return samples


def _parse_mrk_altitudes_text(text: str) -> list[float]:
    """Parse DJI MRK altitude fields."""

    return [sample.altitude_m for sample in _parse_mrk_altitude_samples_text(text)]


def _parse_mrk_altitude_samples_text(text: str) -> list[AltitudeSample]:
    """Parse DJI MRK altitude fields."""

    samples: list[AltitudeSample] = []
    for line in text.splitlines():
        sample = _preferred_altitude_sample_from_matches(
            _altitude_matches_from_mrk_line(line)
        )
        if sample is not None:
            samples.append(sample)
    return samples


def _preferred_altitude_from_matches(matches: Mapping[str, Any]) -> float | None:
    """Return the best altitude value, preferring relative flight height."""

    sample = _preferred_altitude_sample_from_matches(
        {
            label: [(label, value)]
            for label, value in matches.items()
            if value is not None
        }
    )
    return sample.altitude_m if sample is not None else None


def _preferred_altitude_sample_from_matches(
    matches: Mapping[str, list[tuple[str, Any]]],
) -> AltitudeSample | None:
    """Return the best altitude sample, preferring relative flight height."""

    for labels in (_RELATIVE_ALTITUDE_LABELS, _ABSOLUTE_ALTITUDE_LABELS):
        for label in labels:
            for raw_label, value in matches.get(label, []):
                sample = altitude_sample(
                    value,
                    tag=raw_label,
                    reference=altitude_reference_for_tag(raw_label),
                )
                if sample is not None:
                    return sample
    return None


def _altitude_matches_from_srt_line(line: str) -> dict[str, list[tuple[str, Any]]]:
    matches: dict[str, list[tuple[str, Any]]] = {}
    for match in SRT_ALT_FIELD_RE.finditer(line):
        raw_label = match.group("label")
        matches.setdefault(_normalize_altitude_label(raw_label), []).append(
            (raw_label, match.group("value"))
        )
    return matches


def _altitude_matches_from_mrk_line(line: str) -> dict[str, list[tuple[str, Any]]]:
    matches: dict[str, list[tuple[str, Any]]] = {}
    for match in MRK_ALT_RE.finditer(line):
        raw_label = match.group(2)
        matches.setdefault(_normalize_altitude_label(raw_label), []).append(
            (raw_label, match.group(1))
        )
    return matches


def _normalize_altitude_label(label: str) -> str:
    """Normalize altitude labels from Exif, SRT, CSV, or MRK text."""

    return re.sub(r"[^a-z0-9]", "", label.lower())


def build_sidecar_gps_summary(
    points: list[tuple[float, float]],
    *,
    parsed: bool,
    reason: str | None,
    altitudes: list[float] | None = None,
    altitude_samples: list[AltitudeSample] | None = None,
) -> dict[str, Any]:
    """Serialize summary metadata for a parsed sidecar GPS payload."""
    summary: dict[str, Any] = {
        "parsed": parsed,
        "point_count": len(points),
        "first_point": list(points[0]) if points else None,
        "last_point": list(points[-1]) if points else None,
    }
    if altitude_samples is not None:
        summary.update(altitude_summary_from_samples(altitude_samples))
    else:
        summary.update(
            altitude_summary_from_samples(
                [altitude_sample(value) for value in altitudes or []]
            )
        )
    if reason is not None:
        summary["reason"] = reason
    return summary
