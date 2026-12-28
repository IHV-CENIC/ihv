"""Fetch archived WAL segments into the WAL folder of a stopped standby, so that it catches up.

A CloudNativePG copy streams from its primary and has no archive of its own. When it falls
further behind than the primary keeps WAL, it stops with ``requested WAL segment ... has
already been removed``. PostgreSQL in standby mode replays the segments that it finds in
``pg_wal`` before it streams, so this module fetches the missing segments from the WAL-G
archive into that folder while the copy is hibernated.

It fetches ``--first`` and each next segment with ``wal-g wal-fetch``, in order, until:

- ``end``: the archive has no next segment, and WAL-G exits 74. The copy streams the rest from
  the primary.
- ``space``: the next segment would leave less than the reserve free on the WAL volume. Wake
  the copy, so that it replays the fetched segments, and run again from ``next``.
- ``limit``: it fetched ``--max-segments`` segments.
- ``error``: a fetch failed for another reason, or wrote a segment of the wrong size.

Each segment goes to a temporary name first, and replaces the final name only when it is
complete. The run prints one JSON receipt and exits 1 after an error. Run it in the
``ihv-wal-g`` image as the PostgreSQL user, with the WAL-G storage settings of the archive and
only the WAL claim of a hibernated copy mounted. The claim attaches to one node at a time, so
the copy cannot run during the fetch.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

SEGMENT_BYTES = 16 * 1024 * 1024
# A WAL file name holds the timeline, the log number, and the segment within that log.
SEGMENTS_PER_LOG = 0x1_0000_0000 // SEGMENT_BYTES
SEGMENT_NAME = re.compile(r"^[0-9A-F]{24}$")
# WAL-G exits 74 when the archive has no such segment, and writes no file.
NOT_IN_ARCHIVE = 74
DEFAULT_PG_WAL = Path("/var/lib/postgresql/wal/pg_wal")
FETCH_TIMEOUT_SECONDS = 300
_STDERR_TAIL = 400

# Fetch one segment to a path: the WAL-G exit status and the end of its error output.
Fetch = Callable[[str, Path], tuple[int, str]]


def next_segment(name: str) -> str:
    """Return the name of the WAL segment after ``name`` on the same timeline.

    Args:
        name: A WAL segment file name of 24 upper-case hexadecimal digits.

    Returns:
        The next segment name. After the last segment of a log, the next log starts at 0.

    Raises:
        ValueError: ``name`` is not a WAL segment file name.
    """
    if not SEGMENT_NAME.match(name):
        raise ValueError(f"not a WAL segment name: {name!r}")
    log, segment = int(name[8:16], 16), int(name[16:], 16) + 1
    if segment == SEGMENTS_PER_LOG:
        log, segment = log + 1, 0
    return f"{name[:8]}{log:08X}{segment:08X}"


def run_fetch(segment: str, target: Path) -> tuple[int, str]:
    """Fetch one segment with ``wal-g wal-fetch`` and return its exit status and error tail."""
    completed = subprocess.run(
        ["wal-g", "wal-fetch", segment, str(target)],
        capture_output=True,
        text=True,
        timeout=FETCH_TIMEOUT_SECONDS,
        check=False,
    )
    return completed.returncode, completed.stderr[-_STDERR_TAIL:]


def free_bytes(path: Path) -> int:
    """Return the free bytes of the file system that holds ``path``."""
    return shutil.disk_usage(path).free


def catch_up(
    first: str,
    pg_wal: Path,
    *,
    fetch: Fetch = run_fetch,
    free: Callable[[Path], int] = free_bytes,
    reserve_bytes: int,
    max_segments: int,
) -> dict[str, Any]:
    """Fetch segments from ``first`` into ``pg_wal`` and return the receipt.

    Args:
        first: Name of the first missing segment, from the log of the copy.
        pg_wal: WAL folder of the stopped copy.
        fetch: Fetches one segment to a path, replaced in tests.
        free: Returns the free bytes of the WAL volume, replaced in tests.
        reserve_bytes: Free bytes to leave on the WAL volume after the last segment.
        max_segments: Most segments to fetch in this run.

    Returns:
        The receipt: ``first``, ``fetched`` (count), ``last`` (the last segment written, or
        None), ``next`` (the segment to fetch in a later run), ``stoppedBy``, and ``error``
        after an error.

    Raises:
        ValueError: ``first`` is not a WAL segment name.
    """
    segment = first
    next_segment(first)  # Reject a bad name before any fetch.
    receipt: dict[str, Any] = {"first": first, "fetched": 0, "last": None}
    while True:
        if receipt["fetched"] >= max_segments:
            receipt["stoppedBy"] = "limit"
            break
        if free(pg_wal) - SEGMENT_BYTES < reserve_bytes:
            receipt["stoppedBy"] = "space"
            break
        temporary = pg_wal / f".{segment}.catchup"
        status, error = fetch(segment, temporary)
        if status == NOT_IN_ARCHIVE:
            temporary.unlink(missing_ok=True)
            receipt["stoppedBy"] = "end"
            break
        size = temporary.stat().st_size if status == 0 and temporary.exists() else None
        if status != 0 or size != SEGMENT_BYTES:
            temporary.unlink(missing_ok=True)
            receipt["stoppedBy"] = "error"
            receipt["error"] = f"{segment}: exit {status}, size {size}: {error.strip()}"
            break
        temporary.chmod(0o600)
        os.replace(temporary, pg_wal / segment)
        receipt["fetched"] += 1
        receipt["last"] = segment
        segment = next_segment(segment)
    receipt["next"] = segment
    return receipt


def main(argv: list[str] | None = None) -> int:
    """Fetch the missing segments of one stopped copy, print the receipt, return the status.

    Args:
        argv: Command arguments without the program name.

    Returns:
        0 when the run stopped at the end of the archive, for space, or at its limit, else 1.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--first", required=True, help="First missing WAL segment name.")
    parser.add_argument("--pg-wal", type=Path, default=DEFAULT_PG_WAL)
    parser.add_argument(
        "--reserve-gib",
        type=float,
        default=1.0,
        help="Free space to leave on the WAL volume, in GiB.",
    )
    parser.add_argument("--max-segments", type=int, default=4096)
    arguments = parser.parse_args(argv)
    if not arguments.pg_wal.is_dir():
        parser.error(f"{arguments.pg_wal} is not a folder")
    receipt = catch_up(
        arguments.first,
        arguments.pg_wal,
        fetch=run_fetch,
        free=free_bytes,
        reserve_bytes=int(arguments.reserve_gib * 1024**3),
        max_segments=arguments.max_segments,
    )
    print(json.dumps(receipt, sort_keys=True))
    return 1 if receipt["stoppedBy"] == "error" else 0


if __name__ == "__main__":
    sys.exit(main())
