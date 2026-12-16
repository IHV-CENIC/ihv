"""Own the control-folder names and the JSON-line record format of the shared-media mirror.

Each mirror stage keeps its state under the `.ihv-mirror` control folder of the destination.
The writer, the readers, the relay, and the proof store write one compact JSON array per
line, and they read the lines back with the same bounds and shape checks. This module holds
those rules, so that each stage reads and writes the same format.

The s3-mirror image copies this file to its package path under `/opt/ihv/`, next to the
stage modules.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
from typing import Any, BinaryIO
from uuid import uuid4

RUN_ID = re.compile(r"\d{8}T\d{6}Z-[a-f0-9]{32}\Z")
SHA256 = re.compile(r"[a-f0-9]{64}\Z")
CONTROL = ".ihv-mirror"

type Fingerprint = tuple[int, int, int, int]

# A supported filesystem path is bounded. This leaves room for JSON escapes.
_MAX_RECORD_BYTES = 65536


def scheduled_session(job_name: str, cronjob: str, namespace: str, east_claim: str) -> str:
    """Derive a shared session from the native CronJob minute and destination identity."""
    prefix = f"{cronjob}-"
    minute = job_name.removeprefix(prefix)
    # The v1.34 CronJob controller names its Jobs with epoch minutes.
    if (
        not cronjob
        or not namespace
        or not east_claim
        or minute == job_name
        or not re.fullmatch(r"[1-9][0-9]{6,9}", minute)
    ):
        raise ValueError("The scheduled mirror Job identity is invalid.")
    scheduled_minute = int(minute)
    scheduled = datetime.fromtimestamp(scheduled_minute * 60, UTC)
    identity = json.dumps([namespace, east_claim, scheduled_minute]).encode()
    return f"{scheduled:%Y%m%dT%H%M%SZ}-{sha256(identity).hexdigest()[:32]}"


def safe_path(name: str) -> str:
    """Reject paths that checksum files cannot represent without ambiguity."""
    path = PurePosixPath(name)
    if (
        not path.parts
        or path.parts[0] == CONTROL
        or path.is_absolute()
        or any(p in {"", ".", ".."} for p in name.split("/"))
        or any(c in name for c in "\n\r\\")
        or path.as_posix() != name
    ):
        raise ValueError("The mirror path is unsafe or unsupported.")
    return name


def open_regular(path: Path) -> BinaryIO:
    """Open a regular file for binary reads without following a final symlink."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("The proof input must be a regular file.")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def bounded_lines(stream: BinaryIO) -> Iterator[bytes]:
    """Yield complete record lines, and reject a partial or oversized last line."""
    while block := stream.readline(_MAX_RECORD_BYTES):
        if not block.endswith(b"\n"):
            raise ValueError("The proof contains an incomplete or oversized row.")
        yield block


def fields(value: Any, count: int) -> list[Any]:
    """Return a decoded record row when it is a list of exactly `count` fields."""
    if not isinstance(value, list) or len(value) != count:
        raise ValueError("The proof row has the wrong shape.")
    return value


def fingerprint(value: Any) -> Fingerprint:
    """Return a size, mtime, ctime, and inode identity from a decoded record field."""
    size, mtime, ctime, inode = fields(value, 4)
    if (
        any(type(item) is not int for item in (size, mtime, ctime, inode))
        or min(size, inode) < 0
    ):
        raise ValueError("The proof fingerprint is invalid.")
    return size, mtime, ctime, inode


def path_field(value: Any) -> str:
    """Return a decoded record field as a safe mirror path."""
    if not isinstance(value, str):
        raise ValueError("The proof path must be a string.")
    return safe_path(value)


def encode(row: object) -> str:
    """Encode one row as a compact ASCII JSON line."""
    return json.dumps(row, ensure_ascii=True, separators=(",", ":")) + "\n"


def file_digest(path: Path) -> str:
    """Return the SHA-256 digest of a regular file."""
    digest = sha256()
    with open_regular(path) as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def publish(path: Path, rows: Iterable[object]) -> None:
    """Write the rows to a private file and link it to a new path, with both synced.

    The link fails when the path exists, so a record is written once and never replaced.
    """
    private = path.with_name(f".{path.name}-{uuid4().hex}.incoming")
    try:
        with private.open("x", encoding="utf-8", newline="\n") as stream:
            for row in rows:
                stream.write(encode(row))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(private, path, follow_symlinks=False)
    finally:
        private.unlink(missing_ok=True)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
