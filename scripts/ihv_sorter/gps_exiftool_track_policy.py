"""Build ExifTool GPS commands and select the most complete usable track."""

from __future__ import annotations

import subprocess
from pathlib import Path


_USABLE_RETURN_CODES = frozenset({0, 1})
_EXPANDED_TRACK_SUFFIXES = frozenset({".insv"})


def compact_gps_command(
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


def expanded_insta360_gps_command(exiftool_cmd: str, media_file: Path) -> list[str]:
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


def usable_stdout(process: subprocess.CompletedProcess[str] | None) -> str | None:
    """Return output from a successful or warning-only ExifTool process.

    Args:
        process: Completed ExifTool process, or ``None`` when execution failed.

    Returns:
        Standard output for return codes zero and one; otherwise ``None``.
    """

    if process is None or process.returncode not in _USABLE_RETURN_CODES:
        return None
    return process.stdout


def needs_expanded_insta360_track(media_file: Path) -> bool:
    """Return whether a media suffix needs the expanded Insta360 GPS pass.

    Args:
        media_file: Original media path being sampled.

    Returns:
        ``True`` only for formats whose compact output can omit timed GPS records.
    """

    return media_file.suffix.lower() in _EXPANDED_TRACK_SUFFIXES


def prefer_more_complete_track(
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


__all__ = [
    "compact_gps_command",
    "expanded_insta360_gps_command",
    "needs_expanded_insta360_track",
    "prefer_more_complete_track",
    "usable_stdout",
]
