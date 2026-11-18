"""Decode sidecar GPS and altitude evidence through one paired format policy.

Keep text loading, parse guards, bounded point output, and altitude provenance here.
Coordinate-only coverage callers retain the same parsing interface.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from collections.abc import Callable
import re
from typing import Any
from ingestion.media.gps_metadata_summary import gps_file_summary as _gps_file_summary
from ingestion.media.metadata_file_contracts import SidecarLoader
from ingestion.sorter.gps_coordinates import coerce_nonzero_gps_point
from ingestion.sorter.gps_sidecar_parsing import (
    parse_csv_points_text,
    parse_gpx_points_text,
    parse_labeled_or_pair_points,
)
from ingestion.sorter.gps_sampling import sample_gps_points
import csv
from collections.abc import Mapping
from ingestion.media.altitude_samples import (
    AltitudeSample as _AltitudeSample,
    altitude_sample as _altitude_sample,
)
from common.values.text_values import ascii_alphanumeric_key as _ascii_alphanumeric_key


MRK_LAT_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*,\s*Lat\b", re.IGNORECASE)


MRK_LON_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*,\s*Lon\b", re.IGNORECASE)


GPS_SIDECAR_EXTENSIONS = {".csv", ".gpx", ".mrk", ".nav", ".obs", ".srt"}


MAX_SERIALIZED_GPS_POINTS = 500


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
    altitude_samples = _parse_sidecar_altitude_samples_text(text, extension)
    metadata = _gps_file_summary(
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
    """Parse GPS points from supported sidecar text into ``(lon, lat)`` pairs.

    Args:
        text: Sidecar content to inspect.
        extension: Lowercase or mixed-case extension, including the leading dot.

    Returns:
        Valid GPS points in source order. Unsupported extensions return an empty list.
    """
    parsers = _SIDECAR_TEXT_PARSERS.get(extension.lower())
    return parsers.points(text) if parsers is not None else []


def _parse_mrk_points_text(text: str) -> list[tuple[float, float]]:
    """Parse DJI MRK timestamp lines into ``(lon, lat)`` coordinate pairs.

    Args:
        text: MRK sidecar content.

    Returns:
        Valid coordinate pairs in source order.
    """

    points: list[tuple[float, float]] = []
    for line in text.splitlines():
        lat_match = MRK_LAT_RE.search(line)
        lon_match = MRK_LON_RE.search(line)
        if not lat_match or not lon_match:
            continue
        point = coerce_nonzero_gps_point(lon_match.group(1), lat_match.group(1))
        if point is not None:
            points.append(point)
    return points


MRK_ALT_RE = re.compile(
    r"(?P<value>-?\d+(?:\.\d+)?)\s*,\s*(?P<label>Ellh|HMSL|Alt|Altitude)\b",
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


def _parse_sidecar_altitude_samples_text(
    text: str,
    extension: str,
) -> list[_AltitudeSample]:
    """Parse altitude samples and source tags from supported sidecar text.

    Args:
        text: Sidecar content to inspect.
        extension: Lowercase or mixed-case extension, including the leading dot.

    Returns:
        Valid altitude samples in source order. Unsupported extensions return an
        empty list.
    """

    parsers = _SIDECAR_TEXT_PARSERS.get(extension.lower())
    return parsers.altitudes(text) if parsers is not None else []


def _parse_labeled_altitude_samples_text(
    text: str,
    pattern: re.Pattern[str],
) -> list[_AltitudeSample]:
    """Parse one preferred altitude sample from each labeled sidecar line.

    Args:
        text: Sidecar content whose lines carry labeled altitude fields.
        pattern: Compiled expression with named ``label`` and ``value`` groups.

    Returns:
        The preferred sample from every line that yields one, in source order.
    """

    samples: list[_AltitudeSample] = []
    for line in text.splitlines():
        sample = _preferred_altitude_sample_from_matches(
            _altitude_matches_from_line(line, pattern)
        )
        if sample is not None:
            samples.append(sample)
    return samples


def _parse_csv_altitude_samples_text(text: str) -> list[_AltitudeSample]:
    """Parse altitude columns from CSV sidecars."""

    rows = csv.DictReader(text.splitlines())
    samples: list[_AltitudeSample] = []
    for row in rows:
        sample = _preferred_altitude_sample_from_matches(
            {
                _ascii_alphanumeric_key(key): [(str(key), value)]
                for key, value in row.items()
                if key is not None
            }
        )
        if sample is not None:
            samples.append(sample)
    return samples


def _parse_gpx_altitude_samples_text(text: str) -> list[_AltitudeSample]:
    """Parse GPX elevations with reference inference owned by the sample constructor."""

    samples: list[_AltitudeSample] = []
    for match in GPX_ELEVATION_RE.finditer(text):
        sample = _altitude_sample(
            match.group(1),
            tag="ele",
        )
        if sample is not None:
            samples.append(sample)
    return samples


def _preferred_altitude_sample_from_matches(
    matches: Mapping[str, list[tuple[str, Any]]],
) -> _AltitudeSample | None:
    """Return the first valid relative altitude, then the first absolute altitude.

    Args:
        matches: Source-ordered label and value pairs keyed by normalized label.

    Returns:
        The first valid sample in label-priority order, or None when none is usable.
    """

    for labels in (_RELATIVE_ALTITUDE_LABELS, _ABSOLUTE_ALTITUDE_LABELS):
        for label in labels:
            for raw_label, value in matches.get(label, []):
                sample = _altitude_sample(
                    value,
                    tag=raw_label,
                )
                if sample is not None:
                    return sample
    return None


def _altitude_matches_from_line(
    line: str,
    pattern: re.Pattern[str],
) -> dict[str, list[tuple[str, Any]]]:
    """Return normalized altitude-field matches from one labeled sidecar line.

    Args:
        line: Single sidecar line to inspect.
        pattern: Compiled expression with named ``label`` and ``value`` groups.

    Returns:
        Raw label and value pairs grouped by their normalized label.
    """

    matches: dict[str, list[tuple[str, Any]]] = {}
    for match in pattern.finditer(line):
        raw_label = match.group("label")
        matches.setdefault(_ascii_alphanumeric_key(raw_label), []).append(
            (raw_label, match.group("value"))
        )
    return matches


@dataclass(frozen=True)
class _SidecarTextParsers:
    """Pair the coordinate and altitude readers for one supported format.

    Attributes:
        points: Parse source-ordered longitude and latitude pairs.
        altitudes: Parse source-ordered altitude samples with provenance.
    """

    points: Callable[[str], list[tuple[float, float]]]
    altitudes: Callable[[str], list[_AltitudeSample]]


_SIDECAR_TEXT_PARSERS = {
    ".csv": _SidecarTextParsers(parse_csv_points_text, _parse_csv_altitude_samples_text),
    ".gpx": _SidecarTextParsers(parse_gpx_points_text, _parse_gpx_altitude_samples_text),
    ".srt": _SidecarTextParsers(
        parse_labeled_or_pair_points,
        partial(_parse_labeled_altitude_samples_text, pattern=SRT_ALT_FIELD_RE),
    ),
    ".mrk": _SidecarTextParsers(
        _parse_mrk_points_text,
        partial(_parse_labeled_altitude_samples_text, pattern=MRK_ALT_RE),
    ),
}
PARSEABLE_GPS_SIDECAR_EXTENSIONS = set(_SIDECAR_TEXT_PARSERS)


__all__ = [
    "GPS_SIDECAR_EXTENSIONS",
    "PARSEABLE_GPS_SIDECAR_EXTENSIONS",
    "MAX_SERIALIZED_GPS_POINTS",
    "sidecar_gps_metadata",
    "parse_sidecar_gps_points_text",
]
