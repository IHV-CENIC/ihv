"""ExifTool-backed embedded GPS extraction helpers for sorter media files.

Video suffix classification comes from ``scan_discovery_sources`` so discovery, GPS
assignment, and ExifTool sampling agree on which media types need embedded-track extraction.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
from pathlib import Path

from ihv.subprocess_helpers import run_text_command
import scripts.ihv_sorter.gps_exiftool_parsing as _gps_exiftool_parsing
from scripts.ihv_sorter.scan_discovery_i360 import i360_lrv_proxy_name
from scripts.ihv_sorter.scan_discovery_sources import VIDEO_EXTS as _VIDEO_EXTS

EXPANDED_VIDEO_GPS_EXTS = {".insv"}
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
    """Extract GPS points from ExifTool output."""
    is_video = media_file.suffix.lower() in _VIDEO_EXTS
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
        if media_file.suffix.lower() == ".insv":
            copy_src = insv_lrv_proxy(media_file)
            if copy_src is not None:
                # The capture-level LRV is already the reduced stream. Reading it directly
                # avoids copying 1-2 GB to ephemeral storage, where ExifTool can spend much
                # longer scanning Insta360's large telemetry atom.
                ctx = contextlib.nullcontext(copy_src)
            else:
                print(
                    f"WARN: no LRV proxy found for {media_file}; "
                    "reading the network INSV directly with a bounded timeout",
                    file=sys.stderr,
                )
    with ctx as exec_path:
        cmd[-1] = str(exec_path)
        proc = _run_exiftool(cmd, media_file=media_file)
        if proc is None:
            return []

        if proc.returncode not in (0, 1):
            return []

        points = _gps_exiftool_parsing.parse_exiftool_latlon_lines(
            proc.stdout,
            sample_every=sample_every,
            max_points=max_points,
        )
        if not is_video:
            return points
        if media_file.suffix.lower() not in EXPANDED_VIDEO_GPS_EXTS:
            return points

        expanded_cmd = [
            exiftool_cmd,
            "-ee",
            "-G3",
            "-s",
            "-a",
            "-u",
            "-GPSLatitude",
            "-GPSLongitude",
            str(exec_path),
        ]
        expanded_proc = _run_exiftool(expanded_cmd, media_file=media_file)
        if expanded_proc is None:
            return []
        if expanded_proc.returncode not in (0, 1):
            return []
        expanded_points = _gps_exiftool_parsing.parse_insta360_embedded_gps_text(
            expanded_proc.stdout,
            sample_every=sample_every,
            max_points=max_points,
        )
        return expanded_points if len(expanded_points) > len(points) else points


__all__ = [
    "exiftool_points",
    "insv_lrv_proxy",
]
