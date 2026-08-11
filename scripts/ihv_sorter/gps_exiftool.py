"""ExifTool-backed embedded GPS extraction helpers for sorter media files.

Video suffix classification comes from ``scan_discovery_sources`` so discovery, GPS
assignment, and ExifTool sampling agree on which media types need embedded-track extraction.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from ihv.subprocess_helpers import run_text_command
import scripts.ihv_sorter.gps_exiftool_parsing as _gps_exiftool_parsing
import scripts.ihv_sorter.gps_exiftool_track_policy as _track_policy
from scripts.ihv_sorter.scan_discovery_i360 import i360_lrv_proxy_name
from scripts.ihv_sorter.scan_discovery_sources import VIDEO_EXTS as _VIDEO_EXTS

DEFAULT_EXIFTOOL_TIMEOUT_SECONDS = 900.0

_NETWORK_FSTYPES = frozenset({"ceph", "cephfs", "fuse.ceph", "fuse.cephfs", "nfs", "nfs4"})


def _is_network_path(path: Path) -> bool:
    """Return True if *path* resides on a known network filesystem."""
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


def insv_lrv_proxy(insv_path: Path) -> Path | None:
    """Return the canonical capture-level LRV proxy for an INSV file.

    Args:
        insv_path: Source Insta360 video path whose sibling proxy is inspected.

    Returns:
        The existing capture-level LRV sibling, or ``None`` when the source name is not an
        Insta360 INSV capture or its canonical proxy is absent.
    """
    proxy_name = i360_lrv_proxy_name(insv_path.name)
    if not proxy_name:
        return None
    proxy_path = insv_path.with_name(proxy_name)
    return proxy_path if proxy_path.exists() else None


def _exiftool_timeout_seconds() -> float:
    """Return the bounded ExifTool timeout configured for one metadata pass."""
    raw_value = os.environ.get(
        "SORTER_EXIFTOOL_TIMEOUT_SECONDS",
        str(DEFAULT_EXIFTOOL_TIMEOUT_SECONDS),
    )
    try:
        return max(1.0, float(raw_value))
    except ValueError:
        return DEFAULT_EXIFTOOL_TIMEOUT_SECONDS


def _run_exiftool(
    command: list[str],
    *,
    media_file: Path,
) -> subprocess.CompletedProcess[str] | None:
    """Run ExifTool with a bounded timeout and preserve a diagnostic on timeout."""
    timeout = _exiftool_timeout_seconds()
    try:
        return run_text_command(command, timeout=timeout)
    except subprocess.TimeoutExpired:
        print(
            f"WARN: exiftool timed out after {timeout:g}s for {media_file}",
            file=sys.stderr,
        )
        return None
    except (OSError, subprocess.SubprocessError):
        return None


def exiftool_points(
    exiftool_cmd: str,
    media_file: Path,
    sample_every: int,
    max_points: int,
) -> list[tuple[float, float]]:
    """Extract sampled GPS points from one media file with bounded ExifTool passes.

    Args:
        exiftool_cmd: ExifTool executable or command path.
        media_file: Original media path to inspect.
        sample_every: Raw valid-record cadence to retain while parsing.
        max_points: Maximum points to return, or zero for no point-count cap.

    Returns:
        Parsed ``(longitude, latitude)`` points, or an empty list when execution fails.
    """

    is_video = media_file.suffix.lower() in _VIDEO_EXTS
    exec_path = _gps_execution_path(media_file, is_video=is_video)
    compact_points = _extract_compact_points(
        exiftool_cmd,
        exec_path,
        media_file=media_file,
        embedded_track=is_video,
        sample_every=sample_every,
        max_points=max_points,
    )
    if compact_points is None:
        return []
    if not _track_policy.needs_expanded_insta360_track(media_file):
        return compact_points
    expanded_points = _extract_expanded_points(
        exiftool_cmd,
        exec_path,
        media_file=media_file,
        sample_every=sample_every,
        max_points=max_points,
    )
    if expanded_points is None:
        return []
    return _track_policy.prefer_more_complete_track(compact_points, expanded_points)


def _gps_execution_path(media_file: Path, *, is_video: bool) -> Path:
    """Choose the original media or capture-level LRV path for ExifTool."""

    if not is_video or not _is_network_path(media_file):
        return media_file
    if media_file.suffix.lower() != ".insv":
        return media_file
    proxy_path = insv_lrv_proxy(media_file)
    if proxy_path is not None:
        # The capture-level LRV is already the reduced stream. Reading it directly avoids
        # copying 1-2 GB to ephemeral storage and scanning the large telemetry atom.
        return proxy_path
    print(
        f"WARN: no LRV proxy found for {media_file}; "
        "reading the network INSV directly with a bounded timeout",
        file=sys.stderr,
    )
    return media_file


def _extract_compact_points(
    exiftool_cmd: str,
    exec_path: Path,
    *,
    media_file: Path,
    embedded_track: bool,
    sample_every: int,
    max_points: int,
) -> list[tuple[float, float]] | None:
    """Run and parse the compact ExifTool GPS pass when its result is usable."""

    command = _track_policy.compact_gps_command(
        exiftool_cmd,
        exec_path,
        embedded_track=embedded_track,
    )
    stdout = _track_policy.usable_stdout(_run_exiftool(command, media_file=media_file))
    if stdout is None:
        return None
    return _gps_exiftool_parsing.parse_exiftool_latlon_lines(
        stdout,
        sample_every=sample_every,
        max_points=max_points,
    )


def _extract_expanded_points(
    exiftool_cmd: str,
    exec_path: Path,
    *,
    media_file: Path,
    sample_every: int,
    max_points: int,
) -> list[tuple[float, float]] | None:
    """Run and parse the expanded Insta360 GPS pass when its result is usable."""

    command = _track_policy.expanded_insta360_gps_command(exiftool_cmd, exec_path)
    stdout = _track_policy.usable_stdout(_run_exiftool(command, media_file=media_file))
    if stdout is None:
        return None
    return _gps_exiftool_parsing.parse_insta360_embedded_gps_text(
        stdout,
        sample_every=sample_every,
        max_points=max_points,
    )


__all__ = [
    "exiftool_points",
    "insv_lrv_proxy",
]
