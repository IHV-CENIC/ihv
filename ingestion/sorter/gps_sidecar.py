"""GPS sidecar file discovery and extraction helpers.

This module manages sidecar GPS track files that accompany media sets:

- Discovering and ranking candidate sidecar paths beside a media folder.
- Parsing the first ranked candidate that yields usable GPS points.
- Extracting per-file sidecar points for individual media files.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from ingestion.gps.gps_sidecar_parsing import parse_points_file

SIDECAR_RANKING_KEYWORDS = ("geo", "gps", "flight", "track")
SIDECAR_POINT_EXTS = (".csv", ".gpx", ".srt")
STATIC_SIDECAR_MIN_POINTS = 30
TRUNCATION_BOUNDARY_BYTES = 1024 * 1024
DJI_RECORD_END = b"</font>"

T = TypeVar("T", Path, str)


@dataclass(frozen=True)
class SidecarExtraction:
    """GPS sidecar extraction result plus quality diagnostics."""

    points: list[tuple[float, float]]
    files: list[Path]
    warnings: list[str]


def sidecar_candidate_sort_key(path: Path | str) -> tuple[int, str]:
    """Rank sidecar filenames so keyword-bearing names sort first.

    Args:
        path: Candidate sidecar path.

    Returns:
        A sort key that prioritizes keyword-bearing names.
    """
    name = Path(path).name.lower()
    return (
        0 if any(keyword in name for keyword in SIDECAR_RANKING_KEYWORDS) else 1,
        name,
    )


def first_parsed_sidecar_points(
    candidates: Iterable[T],
    *,
    parse_candidate: Callable[[T], list[tuple[float, float]]],
) -> list[tuple[float, float]]:
    """Return the first ranked sidecar candidate that yields GPS points.

    Args:
        candidates: Candidate sidecar identifiers or paths.
        parse_candidate: Callback that parses one candidate into points.

    Returns:
        The first non-empty parsed point list.
    """
    for candidate in sorted(candidates, key=sidecar_candidate_sort_key):
        points = parse_candidate(candidate)
        if points:
            return points
    return []


def folder_sidecar_candidates(folder: Path) -> list[Path]:
    """Collect sidecars in extension order, preserving each glob's file order.

    Args:
        folder: Folder to scan for sidecars.

    Returns:
        Candidate sidecar paths for the folder.
    """
    return [path for suffix in SIDECAR_POINT_EXTS for path in folder.glob(f"*{suffix}")]


def parse_folder_sidecar_points(
    folder: Path,
    *,
    candidates: Iterable[T] | None = None,
    parse_candidate: Callable[[T], list[tuple[float, float]]] | None = None,
) -> list[tuple[float, float]]:
    """Find and parse ranked sidecar GPS track files for one media folder.

    Args:
        folder: Folder to scan when explicit candidates are not supplied.
        candidates: Optional sidecar candidates to rank and parse.
        parse_candidate: Optional parser to use with explicit candidates.

    Returns:
        The first non-empty set of parsed sidecar points.
    """
    if candidates is None:
        return first_parsed_sidecar_points(
            folder_sidecar_candidates(folder),
            parse_candidate=parse_points_file,
        )

    if parse_candidate is None:
        raise ValueError("parse_candidate is required when candidates are provided")

    return first_parsed_sidecar_points(
        candidates,
        parse_candidate=parse_candidate,
    )


def _ends_inside_dji_record(sidecar_path: Path) -> bool:
    """Return whether a DJI SRT sidecar stops before the end of its last record."""
    try:
        with sidecar_path.open("rb") as stream:
            if b"FrameCnt" not in stream.read(512):
                return False
            stream.seek(max(0, sidecar_path.stat().st_size - 256))
            return not stream.read().rstrip().endswith(DJI_RECORD_END)
    except OSError:
        return False


def _sidecar_quality_warnings(
    sidecar_path: Path,
    points: list[tuple[float, float]],
) -> list[str]:
    """Check truncation and count unique coordinates only for sufficiently long tracks."""
    warnings: list[str] = []
    try:
        size = sidecar_path.stat().st_size
    except OSError:
        size = 0

    is_srt = sidecar_path.suffix.lower() == ".srt" and size > 0
    if is_srt and size % TRUNCATION_BOUNDARY_BYTES == 0:
        warnings.append(
            f"GPS sidecar {sidecar_path.name} is exactly {size} bytes; it may be truncated"
        )
    elif is_srt and _ends_inside_dji_record(sidecar_path):
        warnings.append(
            f"GPS sidecar {sidecar_path.name} ends inside a DJI record; it may be truncated"
        )

    if len(points) >= STATIC_SIDECAR_MIN_POINTS and len(unique_points := set(points)) <= 1:
        warnings.append(
            f"GPS sidecar {sidecar_path.name} has {len(points)} rows but only "
            f"{len(unique_points)} unique coordinate; recording may be stationary "
            "or GPS may be stuck"
        )

    return warnings


def extract_sidecar_points_with_diagnostics(media_file: Path) -> SidecarExtraction:
    """Collect sidecar points beside a media file with quality warnings."""
    stem = media_file.stem
    parent = media_file.parent
    points: list[tuple[float, float]] = []
    files: list[Path] = []
    warnings: list[str] = []

    for ext in (".gpx", ".csv", ".srt"):
        for candidate in (parent / f"{stem}{ext}", parent / f"{stem}{ext.upper()}"):
            if candidate.is_file():
                candidate_points = parse_points_file(candidate)
                points.extend(candidate_points)
                files.append(candidate)
                warnings.extend(_sidecar_quality_warnings(candidate, candidate_points))
                break

    return SidecarExtraction(points=points, files=files, warnings=warnings)


def extract_sidecar_points(media_file: Path) -> list[tuple[float, float]]:
    """Collect sidecar points that sit beside a media file.

    Args:
        media_file: Media file whose sibling sidecars should be parsed.

    Returns:
        All points found in sibling GPX, CSV, and SRT sidecars.
    """
    return extract_sidecar_points_with_diagnostics(media_file).points


__all__ = [
    "SIDECAR_POINT_EXTS",
    "SIDECAR_RANKING_KEYWORDS",
    "SidecarExtraction",
    "extract_sidecar_points",
    "extract_sidecar_points_with_diagnostics",
    "first_parsed_sidecar_points",
    "folder_sidecar_candidates",
    "parse_folder_sidecar_points",
    "sidecar_candidate_sort_key",
]
