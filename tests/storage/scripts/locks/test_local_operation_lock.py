"""Contracts for crash-safe backup-Mac local operation coordination."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import time


REPO_ROOT = Path(__file__).parents[4]
LOCK_COMMAND = (sys.executable, "-m", "storage.scripts.locks.local_operation_lock")


def test_local_operation_lock_serializes_execed_commands(tmp_path: Path) -> None:
    """Keep the kernel lock across exec and release it automatically on process exit."""

    lock_file = tmp_path / "media-tree-operation.lock"
    release_file = tmp_path / "release-holder"
    holder = subprocess.Popen(
        [
            *LOCK_COMMAND,
            "--lock-file",
            str(lock_file),
            "--operation",
            "nightly-upload",
            "--wait-seconds",
            "2",
            "--poll-seconds",
            "0.02",
            "--",
            sys.executable,
            "-c",
            (
                "from pathlib import Path\n"
                "import sys\n"
                "import time\n"
                "release = Path(sys.argv[1])\n"
                "while not release.exists():\n"
                "    time.sleep(0.02)\n"
            ),
            str(release_file),
        ],
        cwd=REPO_ROOT,
    )
    try:
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            try:
                payload = json.loads(lock_file.read_text(encoding="utf-8"))
            except (FileNotFoundError, json.JSONDecodeError):
                time.sleep(0.02)
                continue
            if payload.get("operation") == "nightly-upload":
                break
        else:
            raise AssertionError("holder did not publish lock metadata")

        blocked = subprocess.run(
            [
                *LOCK_COMMAND,
                "--lock-file",
                str(lock_file),
                "--operation",
                "ihv-upload-bisync",
                "--wait-seconds",
                "0.1",
                "--poll-seconds",
                "0.02",
                "--",
                sys.executable,
                "-c",
                "raise SystemExit(99)",
            ],
            check=False,
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )
        assert blocked.returncode == 1
        assert "nightly-upload" in blocked.stderr
    finally:
        release_file.touch()
        holder.wait(timeout=3)

    acquired = subprocess.run(
        [
            *LOCK_COMMAND,
            "--lock-file",
            str(lock_file),
            "--operation",
            "ihv-upload-bisync",
            "--wait-seconds",
            "1",
            "--poll-seconds",
            "0.02",
            "--",
            sys.executable,
            "-c",
            "raise SystemExit(0)",
        ],
        check=False,
        cwd=REPO_ROOT,
    )
    assert acquired.returncode == 0


def test_hold_lock_excludes_other_operations_inside_one_process(tmp_path: Path) -> None:
    """Hold the lock for a ``with`` block, name the holder, and release it on exit."""

    from storage.scripts.locks.local_operation_lock import hold_lock

    lock_file = tmp_path / "media-tree-operation.lock"
    with hold_lock(lock_file, operation="media-landing", wait_seconds=1, poll_seconds=0.02):
        assert (
            json.loads(lock_file.read_text(encoding="utf-8"))["operation"] == "media-landing"
        )
        blocked = subprocess.run(
            [
                *LOCK_COMMAND,
                "--lock-file",
                str(lock_file),
                "--operation",
                "nightly-upload",
                "--wait-seconds",
                "0.1",
                "--poll-seconds",
                "0.02",
                "--",
                sys.executable,
                "-c",
                "raise SystemExit(0)",
            ],
            check=False,
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )
        assert blocked.returncode == 1
        assert "media-landing" in blocked.stderr

    with hold_lock(lock_file, operation="nightly-upload", wait_seconds=1, poll_seconds=0.02):
        assert (
            json.loads(lock_file.read_text(encoding="utf-8"))["operation"] == "nightly-upload"
        )


def test_hold_lock_reports_the_holder_when_the_wait_ends(tmp_path: Path) -> None:
    """Raise ``TimeoutError`` with the holder summary, so a caller can record the holder."""

    from storage.scripts.locks.local_operation_lock import hold_lock

    lock_file = tmp_path / "media-tree-operation.lock"
    with hold_lock(
        lock_file, operation="ihv-upload-bisync", wait_seconds=1, poll_seconds=0.02
    ):
        try:
            with hold_lock(
                lock_file, operation="media-landing", wait_seconds=0.05, poll_seconds=0.01
            ):
                raise AssertionError("a second holder entered the locked block")
        except TimeoutError as exc:
            assert "ihv-upload-bisync" in str(exc)
        else:
            raise AssertionError("the busy lock did not raise TimeoutError")
