"""GPS sidecar file discovery and extraction helpers.

This module manages sidecar GPS track files that accompany media sets:

- Discovering and ranking candidate sidecar paths beside a media folder.
- Parsing the first ranked candidate that yields usable GPS points.
- Extracting per-file sidecar points for individual media files.
- Running exiftool to pull embedded GPS tracks from media files.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TypeVar

from ihv_sorter.subprocess_helpers import run_text_command
from ihv_sorter.gps_parsing import parse_points_file

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".insv", ".avi", ".mkv"}
SIDECAR_RANKING_KEYWORDS = ("geo", "gps", "flight", "track")
SIDECAR_POINT_EXTS = (".csv", ".gpx", ".srt")

T = TypeVar("T", Path, str)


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
    """Collect supported sidecar files for a media folder.

    Args:
        folder: Folder to scan for sidecars.

    Returns:
        Candidate sidecar paths for the folder.
    """
    candidates: list[Path] = []
    for suffix in SIDECAR_POINT_EXTS:
        candidates.extend(folder.glob(f"*{suffix}"))
    return candidates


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


def extract_sidecar_points(media_file: Path) -> list[tuple[float, float]]:
    """Collect sidecar points that sit beside a media file.

    Args:
        media_file: Media file whose sibling sidecars should be parsed.

    Returns:
        All points found in sibling GPX, CSV, and SRT sidecars.
    """
    stem = media_file.stem
    parent = media_file.parent
    points: list[tuple[float, float]] = []

    for ext in (".gpx", ".csv", ".srt"):
        for candidate in (parent / f"{stem}{ext}", parent / f"{stem}{ext.upper()}"):
            if candidate.is_file():
                points.extend(parse_points_file(candidate))
                break

    return points


def exiftool_points(
    exiftool_cmd: str,
    media_file: Path,
    sample_every: int,
    max_points: int,
) -> list[tuple[float, float]]:
    """Extract GPS points from exiftool output.

    Args:
        exiftool_cmd: Exiftool executable to run.
        media_file: Media file to inspect.
        sample_every: Keep every Nth point from the stream.
        max_points: Maximum points to collect, or ``0`` for no limit.

    Returns:
        Parsed ``(lon, lat)`` points from exiftool output.
    """
    cmd = [
        exiftool_cmd,
        "-n",
        "-GPSLatitude",
        "-GPSLongitude",
        "-p",
        "$GPSLatitude,$GPSLongitude",
    ]
    if media_file.suffix.lower() in VIDEO_EXTS:
        cmd.insert(1, "-ee")
    cmd.append(str(media_file))

    try:
        proc = run_text_command(cmd)
    except (OSError, subprocess.SubprocessError):
        return []

    if proc.returncode not in (0, 1):
        return []

    points: list[tuple[float, float]] = []
    for idx, raw in enumerate(proc.stdout.splitlines()):
        if sample_every > 1 and (idx % sample_every) != 0:
            continue
        line = raw.strip()
        if not line or "," not in line:
            continue

        latlon = line.split(",", 1)
        try:
            lat = float(latlon[0].strip())
            lon = float(latlon[1].strip())
        except ValueError:
            continue

        if abs(lat) < 1e-9 and abs(lon) < 1e-9:
            continue

        points.append((lon, lat))
        if max_points > 0 and len(points) >= max_points:
            break

    return points


__all__ = [
    "SIDECAR_POINT_EXTS",
    "SIDECAR_RANKING_KEYWORDS",
    "VIDEO_EXTS",
    "exiftool_points",
    "extract_sidecar_points",
    "first_parsed_sidecar_points",
    "folder_sidecar_candidates",
    "parse_folder_sidecar_points",
    "sidecar_candidate_sort_key",
]
