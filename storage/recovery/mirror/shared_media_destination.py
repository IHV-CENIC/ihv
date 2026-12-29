"""Lock the shared-media mirror and compare its files with SHA-256 checksum lists.

The writer and the independent readback both use this module. A checksum list has one
`sha256sum` line for each file. The writer passes the file names it expects. The readback
passes `StagedChecksums`, so the names of a large receipt stay on disk until rclone ends.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator
from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import subprocess
from typing import Any, NamedTuple, TextIO


from storage.recovery.mirror.shared_media_records import CONTROL


@contextmanager
def destination_lock(destination: Path, *, shared: bool) -> Iterator[TextIO]:
    """Keep writer ownership across inherited native children and independent readers."""
    if destination.is_symlink():
        raise ValueError("The destination must not be a symbolic link.")
    if not shared:
        destination.mkdir(parents=True, exist_ok=True)
    control = destination / CONTROL
    if control.is_symlink():
        raise ValueError("The mirror control directory must not be a symbolic link.")
    if not shared:
        control.mkdir(exist_ok=True)
    path = control / ".copy.lock"
    if path.is_symlink():
        raise ValueError("The mirror lock must not be a symbolic link.")
    with path.open("r" if shared else "a+") as lock:
        fcntl.flock(lock, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
        # Closing this descriptor preserves an inherited child's lock. Explicit unlock
        # would release the shared open-file description while that child still writes.
        yield lock


def run_rclone(command: list[str], *, lock_fd: int) -> None:
    """Run the installed transfer tool while preserving exclusive file ownership."""
    subprocess.run(
        [
            "rclone",
            *command,
            "--config",
            os.devnull,
            "--stats",
            "60s",
            "--stats-one-line",
            # rclone prints its stats at INFO unless told otherwise, below the NOTICE floor.
            "--stats-log-level",
            "NOTICE",
            "--log-level",
            "NOTICE",
        ],
        check=True,
        pass_fds=(lock_fd,),
    )


def write_file_list(path: Path, files: Collection[str]) -> None:
    """Write the paths, one on each line in path order, for `--files-from-raw`."""
    with path.open("w") as output:
        for name in sorted(files):
            output.write(name + "\n")


class StagedChecksums(NamedTuple):
    """Identity of the checksum manifest written from an authenticated receipt."""

    file_count: int
    digest: bytes


def _checksum_lines(files: dict[str, Any]) -> Iterator[str]:
    for name in sorted(files):
        yield files[name]["sha256"] + "  " + name + "\n"


def write_checksums(path: Path, files: dict[str, Any]) -> None:
    """Write one SHA-256 checksum line for each file, in path order."""
    with path.open("w") as output:
        output.writelines(_checksum_lines(files))


def stage_checksums(path: Path, files: dict[str, Any]) -> StagedChecksums:
    """Write the checksum lines of a receipt and return their count and digest."""
    checksum = hashlib.sha256()
    with path.open("wb") as output:
        for line in _checksum_lines(files):
            encoded = line.encode("utf-8")
            output.write(encoded)
            checksum.update(encoded)
    return StagedChecksums(len(files), checksum.digest())


def _read_staged_paths(path: Path, staged: StagedChecksums) -> set[str]:
    checksum = hashlib.sha256()
    paths = set()
    with path.open("rb") as stream:
        for line in stream:
            checksum.update(line)
            paths.add(line[66:].removesuffix(b"\n").decode("utf-8"))
    if len(paths) != staged.file_count or checksum.digest() != staged.digest:
        raise RuntimeError("The destination comparison is incomplete.")
    return paths


def compare_checksums(
    current: Path,
    hashes: Path,
    expected_paths: Collection[str] | StagedChecksums,
    workspace: Path,
    lock_fd: int,
    *,
    allow_repair: bool = False,
) -> list[str]:
    report = workspace / "comparison.txt"
    report.unlink(missing_ok=True)
    command = [
        "checksum",
        "SHA256",
        str(hashes),
        str(current),
        "--one-way",
        "--download",
        "--combined",
        str(report),
    ]
    if isinstance(expected_paths, StagedChecksums):
        # The readback runs on an East node and writes no list. Its staged paths stay out of
        # memory, and there one listing for each directory costs less than one lookup for each
        # file.
        command += ["--checkers", "8"]
    else:
        # The West writer reads East across the country. List only the directories that hold
        # batch paths, because each directory costs one round trip. One stream reads about
        # 5 MB/s, and 32 checkers read 1.4 to 2 times faster than 8.
        listing = workspace / "comparison-files.txt"
        write_file_list(listing, expected_paths)
        command += ["--checkers", "32", "--files-from-raw", str(listing)]
    failed = False
    try:
        run_rclone(command, lock_fd=lock_fd)
    except subprocess.CalledProcessError:
        if not allow_repair:
            raise
        failed = True
    if not report.is_file():
        raise RuntimeError("The destination comparison is incomplete.")
    report_encoding = None
    if isinstance(expected_paths, StagedChecksums):
        expected_paths = _read_staged_paths(hashes, expected_paths)
        report_encoding = "utf-8"
    seen = set()
    repairs = []
    with report.open(encoding=report_encoding) as stream:
        for line in stream:
            status, name = line[:2], line[2:].removesuffix("\n")
            if status not in {"= ", "* ", "+ "} or name not in expected_paths or name in seen:
                raise RuntimeError("The destination comparison is incomplete.")
            seen.add(name)
            if status != "= ":
                repairs.append(name)
    if len(seen) != len(expected_paths):
        raise RuntimeError("The destination comparison is incomplete.")
    if (failed and not repairs) or (repairs and not allow_repair):
        raise RuntimeError("The destination comparison failed.")
    return repairs
