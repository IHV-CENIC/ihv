"""Extract sampled GPS through complete bounded ExifTool command policy.

Own compact and expanded commands, usable output, track selection, execution paths,
proxies, and timeouts. Shared text parsers and discovery suffixes retain their owners."""

from __future__ import annotations
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from common.io.subprocess_helpers import run_text_command
import ingestion.sorter.gps_exiftool_parsing as _gps_exiftool_parsing
from ingestion.sorter.scan_discovery_i360 import i360_lrv_proxy_name
from ingestion.sorter.scan_discovery_media import VIDEO_EXTS as _VIDEO_EXTS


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
    """Run ExifTool with a timeout and preserve a diagnostic on timeout.

    Args:
        command: Complete ExifTool argument vector.
        media_file: Original media path used in timeout diagnostics.

    Returns:
        The process result, or None after a timeout or process-launch failure.
    """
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
    compact_points = _extract_points(
        _compact_gps_command(
            exiftool_cmd,
            exec_path,
            embedded_track=is_video,
        ),
        media_file=media_file,
        parser=_gps_exiftool_parsing.parse_exiftool_latlon_lines,
        sample_every=sample_every,
        max_points=max_points,
    )
    if compact_points is None:
        return []
    if not _needs_expanded_insta360_track(media_file):
        return compact_points
    expanded_points = _extract_points(
        _expanded_insta360_gps_command(exiftool_cmd, exec_path),
        media_file=media_file,
        parser=_gps_exiftool_parsing.parse_insta360_embedded_gps_text,
        sample_every=sample_every,
        max_points=max_points,
    )
    if expanded_points is None:
        return []
    return _prefer_more_complete_track(compact_points, expanded_points)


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


def _extract_points(
    command: list[str],
    *,
    media_file: Path,
    parser: Callable[..., list[tuple[float, float]]],
    sample_every: int,
    max_points: int,
) -> list[tuple[float, float]] | None:
    """Run one ExifTool GPS pass and dispatch its usable output to a direct parser.

    Args:
        command: Compact or expanded ExifTool argument vector.
        media_file: Original media path used for execution diagnostics.
        parser: Direct compact or expanded text parser matching ``command`` output.
        sample_every: Raw valid-record cadence passed to the parser.
        max_points: Maximum parsed points, or zero for no point-count cap.

    Returns:
        Parsed points, or ``None`` when ExifTool produced no usable output.
    """
    stdout = _usable_stdout(_run_exiftool(command, media_file=media_file))
    if stdout is None:
        return None
    return parser(
        stdout,
        sample_every=sample_every,
        max_points=max_points,
    )


_USABLE_RETURN_CODES = frozenset({0, 1})


_EXPANDED_TRACK_SUFFIXES = frozenset({".insv"})


def _compact_gps_command(
    exiftool_cmd: str,
    media_file: Path,
    *,
    embedded_track: bool,
) -> list[str]:
    """Build the compact latitude/longitude extraction command.

    Args:
        exiftool_cmd: ExifTool executable or command path.
        media_file: Media path ExifTool should inspect.
        embedded_track: Whether ExifTool should expand timed metadata records.

    Returns:
        Argument vector for compact numeric latitude/longitude output.
    """

    command = [exiftool_cmd]
    if embedded_track:
        command.append("-ee")
    command.extend(
        [
            "-n",
            "-GPSLatitude",
            "-GPSLongitude",
            "-p",
            "$GPSLatitude,$GPSLongitude",
            str(media_file),
        ]
    )
    return command


def _expanded_insta360_gps_command(exiftool_cmd: str, media_file: Path) -> list[str]:
    """Build the expanded Insta360 GPS-only extraction command.

    Args:
        exiftool_cmd: ExifTool executable or command path.
        media_file: Insta360 media path ExifTool should inspect.

    Returns:
        Argument vector for grouped repeated GPS fields without unrelated telemetry.
    """

    return [
        exiftool_cmd,
        "-ee",
        "-G3",
        "-s",
        "-a",
        "-u",
        "-GPSLatitude",
        "-GPSLongitude",
        str(media_file),
    ]


def _usable_stdout(process: subprocess.CompletedProcess[str] | None) -> str | None:
    """Return output from a successful or warning-only ExifTool process.

    Args:
        process: Completed ExifTool process, or ``None`` when execution failed.

    Returns:
        Standard output for return codes zero and one; otherwise ``None``.
    """

    if process is None or process.returncode not in _USABLE_RETURN_CODES:
        return None
    return process.stdout


def _needs_expanded_insta360_track(media_file: Path) -> bool:
    """Return whether a media suffix needs the expanded Insta360 GPS pass.

    Args:
        media_file: Original media path being sampled.

    Returns:
        ``True`` only for formats whose compact output can omit timed GPS records.
    """

    return media_file.suffix.lower() in _EXPANDED_TRACK_SUFFIXES


def _prefer_more_complete_track(
    compact_points: list[tuple[float, float]],
    expanded_points: list[tuple[float, float]],
) -> list[tuple[float, float]]:
    """Choose expanded points only when they contain more track records.

    Args:
        compact_points: Points parsed from compact numeric output.
        expanded_points: Points parsed from expanded Insta360 telemetry.

    Returns:
        The more complete list, retaining compact output when counts tie.
    """

    if len(expanded_points) > len(compact_points):
        return expanded_points
    return compact_points


__all__ = ["exiftool_points", "insv_lrv_proxy"]
