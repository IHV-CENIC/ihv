"""Start a new LaunchAgent log each month, and keep each old month compressed.

Usage: python -m storage.scripts.mac_watchdog.log_rotation LOG

launchd opens the ``StandardOutPath`` of an agent again at each start, so the runner calls
this before the agent's module. When the log began before the current month (UTC), it moves
to ``archive/STEM.START_to_TODAY.log`` beside it, and the next start creates a new log. The
start date of the current log is in ``LOG.started``. A log from before the first rotation
has no such file, so its creation date names it.

The running agent keeps writing into the moved file through its open descriptor. So a later
run, after the agent has exited, compresses it to ``.log.gz``. A run compresses only the
months of its own log, because another agent may still write its own moved log. No month is
ever deleted.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import gzip
import os
from pathlib import Path
import shutil
from typing import Sequence

ARCHIVE_FOLDER = "archive"


def _creation_date(path: Path) -> date | None:
    """Return the UTC creation date of a file, where the file system records it."""
    created = getattr(path.stat(), "st_birthtime", None)
    return None if created is None else datetime.fromtimestamp(created, timezone.utc).date()


def _start_date(log: Path, marker: Path) -> date | None:
    """Return the date the current log began: from its marker, or else its creation."""
    if marker.is_file():
        try:
            return date.fromisoformat(marker.read_text().strip())
        except ValueError:
            pass  # A damaged marker must not stop each later rotation.
    return _creation_date(log)


def _free_name(path: Path) -> Path:
    """Return the path, or a numbered one, so that neither it nor its ``.gz`` exists."""
    candidate, number = path, 0
    while candidate.exists() or candidate.with_name(candidate.name + ".gz").exists():
        number += 1
        candidate = path.with_name(f"{path.stem}-{number}{path.suffix}")
    return candidate


def _compress_moved(archive: Path, log: Path) -> None:
    """Compress each month of this log that an earlier run moved, and keep it."""
    for moved in sorted(archive.glob(f"{log.stem}.*{log.suffix}")):
        packed = moved.with_name(moved.name + ".gz")
        partial = moved.with_name(moved.name + ".gz.partial")
        # Level 6 packs the first 727 MB log in seconds, well inside the 180-second heartbeat.
        with moved.open("rb") as source, gzip.open(partial, "wb", compresslevel=6) as target:
            shutil.copyfileobj(source, target)
        os.replace(partial, packed)
        moved.unlink()


def rotate_monthly(log: Path, *, now: datetime | None = None) -> Path | None:
    """Move the log to the archive when it began before this month, and return its new path."""
    log = Path(log)
    today = (now or datetime.now(timezone.utc)).date()
    archive = log.parent / ARCHIVE_FOLDER
    if archive.is_dir():
        _compress_moved(archive, log)
    if not log.exists():
        return None
    marker = log.with_name(log.name + ".started")
    started = _start_date(log, marker)
    if started is not None and (started.year, started.month) == (today.year, today.month):
        if not marker.is_file():
            marker.write_text(f"{started.isoformat()}\n")
        return None
    archive.mkdir(exist_ok=True)
    label = started.isoformat() if started is not None else "unknown"
    moved = _free_name(archive / f"{log.stem}.{label}_to_{today.isoformat()}{log.suffix}")
    log.rename(moved)
    marker.write_text(f"{today.isoformat()}\n")
    return moved


def main(argv: Sequence[str] | None = None) -> int:
    """Rotate the named log, and print where a moved log went."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("log", type=Path)
    moved = rotate_monthly(parser.parse_args(argv).log)
    if moved is not None:
        print(f"Moved the log of the last month to {moved}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
