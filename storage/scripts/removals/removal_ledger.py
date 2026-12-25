"""Record each file that a removal tool takes off a Mac Studio drive, for the guards to read.

An automation that finds a file missing on the Mac asks this ledger whether the removal was
intended. Each line is one JSON object for one removed file: its absolute path, the size, the
SHA-256, the copy that stays on the Mac, the S3 key, the SHA-256 sum of the approved plan, and
the time. The removal tool appends the line and flushes it to the disk before it removes the
file. A crash can therefore leave a line for a file that still exists, but never a removed file
without a line.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path

DEFAULT_LEDGER = Path("/Volumes/ihv-studio-ext/.ihv-removal-ledger/removals.jsonl")


@dataclass(frozen=True)
class Removal:
    """One file that a removal tool took off a Mac drive.

    Attributes:
        path: Absolute path of the removed file.
        size: Size in bytes.
        sha256: SHA-256 sum of the removed bytes.
        kept: Absolute path of the copy with the same bytes that stays on the Mac.
        s3_key: Key in the bucket that holds the same bytes.
        plan_sha256: SHA-256 sum of the approved plan file.
        removed_at: UTC time in ISO 8601 when the line was written.
    """

    path: str
    size: int
    sha256: str
    kept: str
    s3_key: str
    plan_sha256: str
    removed_at: str


def append(ledger: Path, removal: Removal) -> None:
    """Append one removal and flush it to the disk before the caller removes the file.

    Args:
        ledger: The ledger file. Its folder is made when missing.
        removal: The removal to record.
    """

    ledger.parent.mkdir(parents=True, exist_ok=True)
    line = (json.dumps(asdict(removal), sort_keys=True) + "\n").encode()
    descriptor = os.open(ledger, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(descriptor, line)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def read(ledger: Path) -> list[Removal]:
    """Return every recorded removal, oldest first. A missing ledger records none.

    Raises:
        ValueError: A line is not a removal record, so no guard can trust the ledger.
    """

    if not ledger.exists():
        return []
    return parse(ledger.read_text(encoding="utf-8"), source=str(ledger))


def parse(text: str, *, source: str) -> list[Removal]:
    """Return the removals of ledger text, such as the output of ``rclone cat``.

    Args:
        text: The ledger lines.
        source: The ledger path, for the error message.

    Raises:
        ValueError: A line is not a removal record, so no guard can trust the ledger.
    """

    removals = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            removals.append(Removal(**json.loads(line)))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{source}:{number} is not a removal record: {exc}") from exc
    return removals


def removed_paths(removals: Iterable[Removal]) -> frozenset[str]:
    """Return the absolute paths that the ledger explains as intended removals."""

    return frozenset(removal.path for removal in removals)


__all__ = ["DEFAULT_LEDGER", "Removal", "append", "parse", "read", "removed_paths"]
