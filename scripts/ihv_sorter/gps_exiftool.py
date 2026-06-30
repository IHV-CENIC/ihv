"""ExifTool-backed embedded GPS extraction helpers for sorter media files.

Video suffix classification comes from ``scan_discovery_sources`` so discovery, GPS
assignment, and ExifTool sampling agree on which media types need embedded-track extraction.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ihv.subprocess_helpers import run_text_command
from ihv_sorter.gps_exiftool_parsing import (
    parse_exiftool_latlon_lines,
    parse_insta360_embedded_gps_text,
)
from ihv_sorter.scan_discovery_sources import VIDEO_EXTS

EXPANDED_VIDEO_GPS_EXTS = {".insv"}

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


@contextmanager
def _temp_video_copy(src: Path) -> Iterator[Path]:
    """Copy *src* to a local temporary file, yield the copy path, then remove it."""
    tmp_fd, tmp_name = tempfile.mkstemp(suffix=src.suffix)
    try:
        os.close(tmp_fd)
        shutil.copy2(src, tmp_name)
        yield Path(tmp_name)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)


def insv_lrv_proxy(insv_path: Path) -> Path | None:
    """Return the matching LRV proxy for an INSV file, or ``None``."""
    stem = insv_path.stem
    if not stem.startswith("VID_"):
        return None
    lrv_stem = "LRV_" + stem[4:].replace("_00_", "_01_", 1)
    lrv_path = insv_path.with_name(lrv_stem + ".lrv")
    return lrv_path if lrv_path.exists() else None


def exiftool_points(
    exiftool_cmd: str,
    media_file: Path,
    sample_every: int,
    max_points: int,
) -> list[tuple[float, float]]:
    """Extract GPS points from ExifTool output."""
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
        copy_src = (
            insv_lrv_proxy(media_file) if media_file.suffix.lower() == ".insv" else None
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

        points = parse_exiftool_latlon_lines(
            proc.stdout,
            sample_every=sample_every,
            max_points=max_points,
        )
        if not is_video:
            return points
        if media_file.suffix.lower() not in EXPANDED_VIDEO_GPS_EXTS:
            return points

        expanded_cmd = [exiftool_cmd, "-ee", str(exec_path)]
        try:
            expanded_proc = run_text_command(expanded_cmd)
        except (OSError, subprocess.SubprocessError):
            return []
        if expanded_proc.returncode not in (0, 1):
            return []
        expanded_points = parse_insta360_embedded_gps_text(
            expanded_proc.stdout,
            sample_every=sample_every,
            max_points=max_points,
        )
        return expanded_points if len(expanded_points) > len(points) else points


__all__ = [
    "VIDEO_EXTS",
    "exiftool_points",
    "insv_lrv_proxy",
    "parse_exiftool_latlon_lines",
    "parse_insta360_embedded_gps_text",
]
