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

from map.ingestion.altitude_samples import (
    AltitudeSample,
    altitude_reference_for_tag,
    altitude_sample,
)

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
        return _parse_labeled_altitude_samples_text(text, SRT_ALT_FIELD_RE)
    if extension == ".mrk":
        return _parse_labeled_altitude_samples_text(text, MRK_ALT_RE)
    return []


def _parse_labeled_altitude_samples_text(
    text: str,
    pattern: re.Pattern[str],
) -> list[AltitudeSample]:
    """Parse one preferred altitude sample from each labeled sidecar line.

    Args:
        text: Sidecar content whose lines carry labeled altitude fields.
        pattern: Compiled expression with named ``label`` and ``value`` groups.

    Returns:
        The preferred sample from every line that yields one, in source order.
    """

    samples: list[AltitudeSample] = []
    for line in text.splitlines():
        sample = _preferred_altitude_sample_from_matches(
            _altitude_matches_from_line(line, pattern)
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
        matches.setdefault(_normalize_altitude_label(raw_label), []).append(
            (raw_label, match.group("value"))
        )
    return matches


def _normalize_altitude_label(label: str) -> str:
    """Normalize altitude labels from CSV, SRT, GPX, or MRK text."""

    return re.sub(r"[^a-z0-9]", "", label.lower())
