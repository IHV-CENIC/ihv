#!/usr/bin/env python3
"""Run one backup-Mac media-tree operation under a crash-safe local file lock."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
import fcntl
import json
import os
from pathlib import Path
import sys
import time
from typing import TextIO

from common.values.time_helpers import utc_now_iso_offset as _utc_now_iso_offset


DEFAULT_LOCK_FILE = Path.home() / "Library/Application Support/IHV/media-tree-operation.lock"
DEFAULT_WAIT_SECONDS = 21_600.0
DEFAULT_POLL_SECONDS = 15.0
LOCK_HELD_ENV = "IHV_LOCAL_MEDIA_OPERATION_LOCK_HELD"


def wait_for_lock(
    handle: TextIO,
    *,
    wait_seconds: float,
    poll_seconds: float,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Wait for an exclusive advisory lock on an already-open internal-disk file."""

    if wait_seconds <= 0 or poll_seconds <= 0:
        raise ValueError("local operation lock timing values must be positive")
    deadline = monotonic() + wait_seconds
    while True:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError(_holder_summary(handle)) from None
            sleep(min(poll_seconds, remaining))


def run_under_lock(
    lock_file: Path,
    *,
    operation: str,
    command: Sequence[str],
    wait_seconds: float = DEFAULT_WAIT_SECONDS,
    poll_seconds: float = DEFAULT_POLL_SECONDS,
) -> None:
    """Acquire the local lock and replace this process while retaining its lock descriptor."""

    if not operation.strip():
        raise ValueError("operation must not be empty")
    if not command:
        raise ValueError("a command is required")
    lock_file = lock_file.expanduser()
    lock_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle = lock_file.open("a+", encoding="utf-8")
    wait_for_lock(
        handle,
        wait_seconds=wait_seconds,
        poll_seconds=poll_seconds,
    )
    metadata = {
        "version": 1,
        "operation": operation,
        "pid": os.getpid(),
        "acquired_at": _utc_now_iso_offset(),
        "command": list(command),
    }
    handle.seek(0)
    handle.truncate()
    json.dump(metadata, handle, sort_keys=True)
    handle.write("\n")
    handle.flush()
    os.fsync(handle.fileno())
    os.set_inheritable(handle.fileno(), True)
    environment = dict(os.environ)
    environment[LOCK_HELD_ENV] = "1"
    os.execvpe(command[0], list(command), environment)


def _holder_summary(handle: TextIO) -> str:
    """Describe whoever holds the lock, for the waiting caller's diagnostics.

    An unreadable or malformed lock file still reports something, because the caller
    needs a message even when the holder wrote a bad record.
    """

    try:
        handle.seek(0)
        payload = json.load(handle)
    except (OSError, ValueError):
        return "unknown local media-tree operation"
    return (
        f"{payload.get('operation', 'unknown')} "
        f"pid={payload.get('pid', 'unknown')} "
        f"since={payload.get('acquired_at', 'unknown')}"
    )


def _parser() -> argparse.ArgumentParser:
    """Build the local media-tree lock command parser."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock-file", type=Path, default=DEFAULT_LOCK_FILE)
    parser.add_argument("--operation", required=True)
    parser.add_argument("--wait-seconds", type=float, default=DEFAULT_WAIT_SECONDS)
    parser.add_argument("--poll-seconds", type=float, default=DEFAULT_POLL_SECONDS)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Acquire the lock and exec the requested operation."""

    args = _parser().parse_args(argv)
    command = list(args.command)
    if command[:1] == ["--"]:
        command.pop(0)
    try:
        run_under_lock(
            args.lock_file,
            operation=args.operation,
            command=command,
            wait_seconds=args.wait_seconds,
            poll_seconds=args.poll_seconds,
        )
    except (TimeoutError, ValueError) as exc:
        print(f"local media-tree operation lock failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["LOCK_HELD_ENV", "run_under_lock", "wait_for_lock"]
