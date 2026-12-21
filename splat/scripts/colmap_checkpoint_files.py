"""Snapshot COLMAP databases and transfer verified bundle adjustment files."""

from __future__ import annotations

import argparse
from collections import deque
from collections.abc import Collection, Iterator
from concurrent.futures import ThreadPoolExecutor
import contextlib
from contextlib import closing
from ctypes import CDLL, c_long, get_errno
import errno
from hashlib import sha256
from itertools import islice
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
from typing import TypedDict


_CHUNK_BYTES = 8 * 1024 * 1024
_READERS = 8
_SQLITE_SIDECARS = ("-wal", "-shm", "-journal")
_CHECKPOINT_TABLES = ("images", "keypoints", "descriptors", "two_view_geometries")
_REQUIRED_MODELS = frozenset({"cameras.bin", "images.bin", "points3D.bin"})
_MODEL_NAMES = _REQUIRED_MODELS | {"frames.bin", "rigs.bin"}
_AT_FDCWD = -100
_RENAME_NOREPLACE = 1
_RENAME_EXCL = 4
_LINUX_RENAMEAT2 = {"x86_64": 316, "aarch64": 276}
# The CephFS kernel client gives EINVAL for every rename flag, RENAME_NOREPLACE included.
_NO_RENAME_FLAGS = frozenset({errno.EINVAL, errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP})


class FileReceipt(TypedDict):
    """Byte count and SHA-256 of the verified destination."""

    sha256: str
    bytes: int


class CheckpointFileChangedError(OSError):
    """Report a changed file during a verified read."""


def require_model_names(names: Collection[str]) -> None:
    """Require all three COLMAP model files and allow the optional rig and frame files."""
    if not _REQUIRED_MODELS <= set(names) <= _MODEL_NAMES:
        raise ValueError(
            "Expected the three required COLMAP model files and optional rigs or frames"
        )


def rename_new_path(staged: Path, destination: Path) -> None:
    """Publish a file or directory atomically at an unused path on the same filesystem."""
    source, target = os.fsencode(staged), os.fsencode(destination)
    if b"\0" in source or b"\0" in target:
        raise ValueError("Checkpoint paths must not contain a NUL byte")
    library = CDLL(None, use_errno=True)
    if sys.platform == "linux":
        args = (_AT_FDCWD, source, _AT_FDCWD, target, _RENAME_NOREPLACE)
        rename = getattr(library, "renameat2", None)
        if rename is not None:
            result = rename(*args)
        else:
            machine = os.uname().machine
            number = _LINUX_RENAMEAT2.get(machine)
            if number is None:
                raise NotImplementedError(f"No renameat2 syscall number for {machine}")
            # Linux libcs without a wrapper can still use the same atomic kernel operation.
            library.syscall.restype = c_long
            result = library.syscall(c_long(number), *args)
    elif sys.platform == "darwin":
        result = library.renamex_np(source, target, _RENAME_EXCL)
    else:
        raise NotImplementedError("Exclusive checkpoint rename requires Linux or macOS")
    if result != 0:
        code = get_errno()
        if code not in _NO_RENAME_FLAGS:
            raise OSError(code, os.strerror(code), destination)
        _claim_then_rename(staged, destination)


def _claim_then_rename(staged: Path, destination: Path) -> None:
    """Publish at an unused path where the filesystem rejects rename flags, as CephFS does.

    A hard link or an empty directory claims the name and fails with EEXIST if it is used.
    A directory then replaces its empty claim, which POSIX rename does in one step.
    """
    if staged.is_symlink() or not staged.is_dir():
        os.link(staged, destination, follow_symlinks=False)
        os.unlink(staged)
        return
    os.mkdir(destination)
    try:
        os.rename(staged, destination)
    except BaseException:
        with contextlib.suppress(OSError):
            os.rmdir(destination)
        raise


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _ordered_chunks(path: Path) -> Iterator[bytearray]:
    with path.open("rb") as source:
        descriptor = source.fileno()
        before = os.fstat(descriptor)

        def read_chunk(offset: int) -> bytearray:
            length = min(_CHUNK_BYTES, before.st_size - offset)
            result = bytearray()
            while len(result) < length:
                chunk = os.pread(descriptor, length - len(result), offset + len(result))
                if not chunk:
                    raise CheckpointFileChangedError(
                        f"Checkpoint source changed while reading: {path}"
                    )
                result.extend(chunk)
            return result

        offsets = iter(range(0, before.st_size, _CHUNK_BYTES))
        with ThreadPoolExecutor(max_workers=_READERS) as readers:
            pending = deque(
                readers.submit(read_chunk, offset) for offset in islice(offsets, _READERS)
            )
            while pending:
                yield pending.popleft().result()
                offset = next(offsets, None)
                if offset is not None:
                    pending.append(readers.submit(read_chunk, offset))
        if _identity(before) != _identity(path.stat()):
            raise CheckpointFileChangedError(
                f"Checkpoint source changed while reading: {path}"
            )


def digest(path: Path) -> str:
    """Hash a stable checkpoint with bounded parallel reads in file order."""
    checksum = sha256()
    for chunk in _ordered_chunks(path):
        checksum.update(chunk)
    return checksum.hexdigest()


def _require_no_sidecars(path: Path) -> None:
    for suffix in _SQLITE_SIDECARS:
        sidecar = path.with_name(path.name + suffix)
        if os.path.lexists(sidecar):
            raise FileExistsError(sidecar)


def sync_directory(path: Path) -> None:
    """Sync directory entries after a checkpoint publication."""
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _check_database(database: sqlite3.Connection) -> None:
    if database.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValueError("Checkpoint database failed its integrity check")


def snapshot(source: Path, destination: Path) -> dict[str, int]:
    """Save a committed SQLite snapshot at an unused destination."""
    source = source.resolve(strict=True)
    destination.parent.mkdir(exist_ok=True, parents=True)
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    _require_no_sidecars(destination)
    with tempfile.TemporaryDirectory(
        prefix=".colmap-checkpoint-", dir=destination.parent
    ) as tmp:
        pending = Path(tmp) / "snapshot.db"
        with (
            closing(sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)) as original,
            closing(sqlite3.connect(pending)) as saved,
        ):
            _check_database(original)
            original.backup(saved)
            _check_database(saved)
            counts = {
                table: int(saved.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
                for table in _CHECKPOINT_TABLES
            }
            if not counts["images"] == counts["keypoints"] == counts["descriptors"]:
                raise ValueError("Checkpoint database has incomplete feature rows")
        with pending.open("rb") as staged:
            os.fsync(staged.fileno())
        _require_no_sidecars(destination)
        os.link(pending, destination)
        sync_directory(destination.parent)
    return counts


def copy_verified(source: Path, destination: Path, expected: str | None = None) -> FileReceipt:
    """Verify a stable source file and atomically replace its staged destination.

    The caller owns the destination. Keep raw SQLite source and destination paths
    closed to other SQLite clients for the duration of the copy.
    """
    resolved_source = source.resolve(strict=True)
    source_is_database = ".db" in (source.suffix, resolved_source.suffix)
    source = resolved_source
    if source_is_database:
        _require_no_sidecars(source)
    destination.parent.mkdir(exist_ok=True, parents=True)
    if destination.suffix == ".db":
        _require_no_sidecars(destination)
    checksum = sha256()
    size = 0
    with tempfile.TemporaryDirectory(
        prefix=".colmap-checkpoint-", dir=destination.parent
    ) as tmp:
        pending = Path(tmp) / "file"
        with pending.open("xb") as output:
            for chunk in _ordered_chunks(source):
                checksum.update(chunk)
                size += output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        value = checksum.hexdigest()
        if (expected is not None and value != expected) or digest(pending) != value:
            raise ValueError(f"Checkpoint SHA-256 mismatch for {source}")
        if source_is_database:
            _require_no_sidecars(source)
        if destination.suffix == ".db":
            _require_no_sidecars(destination)
        pending.replace(destination)
        sync_directory(destination.parent)
    return {"sha256": value, "bytes": size}


def _release_cache(paths: tuple[Path, ...]) -> dict[str, object]:
    advise = getattr(os, "posix_fadvise", None)
    released: list[str] = []
    errors: dict[str, int | None] = {}
    if advise is not None:
        hint = getattr(os, "POSIX_FADV_DONTNEED")
        for path in paths:
            try:
                with path.open("rb") as file:
                    advise(file.fileno(), 0, 0, hint)
                released.append(str(path))
            except OSError as error:
                errors[str(path)] = error.errno
    return {"supported": advise is not None, "released": released, "errors": errors}


def main() -> None:
    """Run the archived snapshot, publish or stage command with its receipt fields."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("snapshot", "publish", "stage"))
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--expected")
    args = parser.parse_args()
    start = time.monotonic()
    result: dict[str, object]
    if args.command == "snapshot":
        result = {"counts": snapshot(args.source, args.destination)}
    else:
        result = {**copy_verified(args.source, args.destination, args.expected)}
    if (
        args.command == "publish"
        and os.environ.get("CHECKPOINT_RELEASE_PAGE_CACHE", "1") == "1"
    ):
        result["page_cache"] = _release_cache((args.source, args.destination))
    result.update(command=args.command, elapsed_seconds=time.monotonic() - start)
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
