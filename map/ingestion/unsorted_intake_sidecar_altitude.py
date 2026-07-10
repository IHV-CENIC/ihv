"""Parse altitude samples from GPS sidecar text for unsorted-intake metadata.

This module owns format-specific altitude extraction. GPS point parsing and serialized
metadata summaries remain in ``unsorted_intake_sidecar_gps`` so callers can use each
responsibility independently.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Mapping
from typing import Any

from map.ingestion.altitude_metadata import (
    AltitudeSample,
    altitude_reference_for_tag,
    altitude_sample,
)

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


def parse_sidecar_altitudes_text(text: str, extension: str) -> list[float]:
    """Parse altitude values from supported sidecar text.

    Args:
        text: Sidecar content to inspect.
        extension: Lowercase or mixed-case extension, including the leading dot.

    Returns:
        Altitude values in source order, preferring relative flight height when a
        sidecar record contains both relative and absolute values.
    """

    return [
        sample.altitude_m
        for sample in parse_sidecar_altitude_samples_text(text, extension)
    ]


def parse_sidecar_altitude_samples_text(
    text: str,
    extension: str,
) -> list[AltitudeSample]:
    """Parse altitude samples and source tags from supported sidecar text.

    Args:
        text: Sidecar content to inspect.
        extension: Lowercase or mixed-case extension, including the leading dot.

    Returns:
        Valid altitude samples in source order. Unsupported extensions return an
        empty list.
    """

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


def _preferred_altitude_sample_from_matches(
    matches: Mapping[str, list[tuple[str, Any]]],
) -> AltitudeSample | None:
    """Return the first valid relative altitude, then the first absolute altitude."""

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
    """Return normalized altitude-field matches from one subtitle line."""

    matches: dict[str, list[tuple[str, Any]]] = {}
    for match in SRT_ALT_FIELD_RE.finditer(line):
        raw_label = match.group("label")
        matches.setdefault(_normalize_altitude_label(raw_label), []).append(
            (raw_label, match.group("value"))
        )
    return matches


def _altitude_matches_from_mrk_line(line: str) -> dict[str, list[tuple[str, Any]]]:
    """Return normalized altitude-field matches from one MRK line."""

    matches: dict[str, list[tuple[str, Any]]] = {}
    for match in MRK_ALT_RE.finditer(line):
        raw_label = match.group(2)
        matches.setdefault(_normalize_altitude_label(raw_label), []).append(
            (raw_label, match.group(1))
        )
    return matches


def _normalize_altitude_label(label: str) -> str:
    """Normalize altitude labels from CSV, SRT, GPX, or MRK text."""

    return re.sub(r"[^a-z0-9]", "", label.lower())
