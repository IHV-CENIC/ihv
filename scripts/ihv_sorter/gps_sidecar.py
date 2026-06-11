"""GPS sidecar file discovery and extraction helpers.

This module manages sidecar GPS track files that accompany media sets:

- Discovering and ranking candidate sidecar paths beside a media folder.
- Parsing the first ranked candidate that yields usable GPS points.
- Extracting per-file sidecar points for individual media files.
- Running exiftool to pull embedded GPS tracks from media files.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from ihv.subprocess_helpers import run_text_command
from ihv_sorter.gps_parsing import parse_points_file

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".insv", ".avi", ".mkv"}

_NETWORK_FSTYPES = frozenset({"ceph", "cephfs", "fuse.ceph", "fuse.cephfs", "nfs", "nfs4"})


def _is_network_path(path: Path) -> bool:
    """Return True if *path* resides on a known network filesystem.

    Parses ``/proc/mounts`` to find the deepest matching mount point and
    checks whether its filesystem type is in ``_NETWORK_FSTYPES``.  Returns
    ``False`` on any I/O error (e.g. macOS or other non-Linux platforms).

    Args:
        path: Filesystem path to inspect.

    Returns:
        ``True`` when ``path`` resolves under a known network-backed filesystem;
        otherwise ``False``.
    """
    try:
        mounts_text = Path("/proc/mounts").read_text(encoding="utf-8")
    except OSError:
        return False
    resolved = str(path.resolve())
    best_len = 0
    best_fstype = ""
    for line in mounts_text.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        mount_point, fstype = parts[1], parts[2]
        if resolved == mount_point or resolved.startswith(mount_point.rstrip("/") + "/"):
            if len(mount_point) > best_len:
                best_len = len(mount_point)
                best_fstype = fstype
    return best_fstype in _NETWORK_FSTYPES


@contextmanager
def _temp_video_copy(src: Path) -> Iterator[Path]:
    """Copy *src* to a local temporary file, yield the copy path, then remove it.

    The temporary file preserves the original file suffix so that exiftool
    can infer the media type from the extension.

    Args:
        src: Source media file to copy locally.

    Yields:
        Path to the temporary local copy.
    """
    tmp_fd, tmp_name = tempfile.mkstemp(suffix=src.suffix)
    try:
        os.close(tmp_fd)
        shutil.copy2(src, tmp_name)
        yield Path(tmp_name)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)


def _insv_lrv_proxy(insv_path: Path) -> Path | None:
    """Return the matching LRV proxy for an INSV file, or ``None``.

    Insta360 cameras create a low-resolution proxy (``.lrv``) alongside each
    high-resolution recording (``.insv``).  The proxy embeds identical GPS
    data and is typically 10–20× smaller.  Example mapping::

        VID_20250826_120921_00_001.insv → LRV_20250826_120921_01_001.lrv

    Returns ``None`` if the stem does not follow the ``VID_`` naming pattern
    or if the sibling ``.lrv`` file does not exist.

    Args:
        insv_path: Insta360 ``.insv`` recording path.

    Returns:
        Matching ``.lrv`` proxy path when present, otherwise ``None``.
    """
    stem = insv_path.stem  # e.g. VID_20250826_120921_00_001
    if not stem.startswith("VID_"):
        return None
    lrv_stem = "LRV_" + stem[4:].replace("_00_", "_01_", 1)
    lrv_path = insv_path.with_name(lrv_stem + ".lrv")
    return lrv_path if lrv_path.exists() else None


SIDECAR_RANKING_KEYWORDS = ("geo", "gps", "flight", "track")
SIDECAR_POINT_EXTS = (".csv", ".gpx", ".srt")
STATIC_SIDECAR_MIN_POINTS = 30
TRUNCATION_BOUNDARY_BYTES = 4 * 1024 * 1024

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


def _sidecar_quality_warnings(
    sidecar_path: Path,
    points: list[tuple[float, float]],
) -> list[str]:
    """Return quality warnings for parsed sidecar GPS evidence."""
    warnings: list[str] = []
    try:
        size = sidecar_path.stat().st_size
    except OSError:
        size = 0

    if (
        sidecar_path.suffix.lower() == ".srt"
        and size > 0
        and size % TRUNCATION_BOUNDARY_BYTES == 0
    ):
        warnings.append(
            f"GPS sidecar {sidecar_path.name} is exactly {size} bytes; "
            "it may be truncated"
        )

    unique_points = set(points)
    if len(points) >= STATIC_SIDECAR_MIN_POINTS and len(unique_points) <= 1:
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


def has_sidecar_truncation_warning(extraction: SidecarExtraction) -> bool:
    """Return True when any parsed sidecar may be truncated."""
    return any("may be truncated" in warning for warning in extraction.warnings)


def exiftool_points(
    exiftool_cmd: str,
    media_file: Path,
    sample_every: int,
    max_points: int,
) -> list[tuple[float, float]]:
    """Extract GPS points from exiftool output.

    For video files on network filesystems (CephFS, NFS, etc.) the media is
    first copied to a local temporary file before invoking exiftool.  This
    avoids the high latency of ``exiftool -ee``'s random-seek access pattern
    over a network-backed mount.

    Args:
        exiftool_cmd: Exiftool executable to run.
        media_file: Media file to inspect.
        sample_every: Keep every Nth point from the stream.
        max_points: Maximum points to collect, or ``0`` for no limit.

    Returns:
        Parsed ``(lon, lat)`` points from exiftool output.
    """
    is_video = media_file.suffix.lower() in VIDEO_EXTS
    cmd = [
        exiftool_cmd,
        "-n",
        "-GPSLatitude",
        "-GPSLongitude",
        "-p",
        "$GPSLatitude,$GPSLongitude",
    ]
    if is_video:
        cmd.insert(1, "-ee")
    cmd.append(str(media_file))

    ctx: contextlib.AbstractContextManager[Path] = contextlib.nullcontext(media_file)
    if is_video and _is_network_path(media_file):
        # For .insv files prefer the much-smaller .lrv proxy: Insta360 cameras
        # embed identical GPS data in both files, but the proxy is 10-20x smaller.
        copy_src = (
            _insv_lrv_proxy(media_file) if media_file.suffix.lower() == ".insv" else None
        ) or media_file
        ctx = _temp_video_copy(copy_src)
    with ctx as exec_path:
        cmd[-1] = str(exec_path)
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
    "SidecarExtraction",
    "VIDEO_EXTS",
    "exiftool_points",
    "extract_sidecar_points",
    "extract_sidecar_points_with_diagnostics",
    "first_parsed_sidecar_points",
    "folder_sidecar_candidates",
    "has_sidecar_truncation_warning",
    "parse_folder_sidecar_points",
    "sidecar_candidate_sort_key",
]
