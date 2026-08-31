"""Contracts for crash-safe backup-Mac local operation coordination."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import time


SCRIPT = Path(__file__).parents[1] / "storage/scripts/local_operation_lock.py"


def test_local_operation_lock_serializes_execed_commands(tmp_path: Path) -> None:
    """Keep the kernel lock across exec and release it automatically on process exit."""

    lock_file = tmp_path / "media-tree-operation.lock"
    release_file = tmp_path / "release-holder"
    holder = subprocess.Popen(
        [
            sys.executable,
            str(SCRIPT),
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
        ]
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
                sys.executable,
                str(SCRIPT),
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
        )
        assert blocked.returncode == 1
        assert "nightly-upload" in blocked.stderr
    finally:
        release_file.touch()
        holder.wait(timeout=3)

    acquired = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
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
    )
    assert acquired.returncode == 0
