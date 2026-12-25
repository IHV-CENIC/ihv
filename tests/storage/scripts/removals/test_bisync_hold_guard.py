"""The bisync hold guard reads only recent, real reconcile reports."""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil

import pytest

from storage.scripts.removals import bisync_hold_guard


def _report(root: Path, stamp: datetime, *, dry_run: bool, rows: list[dict[str, str]]) -> None:
    folder = root / stamp.strftime("%Y%m%dT%H%M%SZ")
    folder.mkdir(parents=True)
    (folder / bisync_hold_guard.REPORT_NAME).write_text(
        json.dumps({"dry_run": dry_run, "moves": rows})
    )


def test_reconcile_moves_skip_dry_runs_and_old_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only real reports of the window count, and a held duplicate points at its hold."""
    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is required for the guard's reads")
    monkeypatch.setenv("RCLONE_CONFIG", os.devnull)
    now = datetime(2026, 12, 25, 6, 0, tzinfo=timezone.utc)
    row = {"action": "moved", "source": "/t/a.mp4", "destination": "/s/a.mp4"}
    _report(tmp_path, now - timedelta(days=5), dry_run=False, rows=[row])
    _report(
        tmp_path,
        now - timedelta(hours=2),
        dry_run=True,
        rows=[{**row, "source": "/t/dry.mp4"}],
    )
    _report(
        tmp_path,
        now - timedelta(hours=1),
        dry_run=False,
        rows=[
            {
                "action": "duplicate_held",
                "source": "/t/b.mp4",
                "destination": "/s/b.mp4",
                "hold_path": "/h/b.mp4",
            },
            {"action": "missing", "source": "/t/c.mp4", "destination": "/s/c.mp4"},
        ],
    )
    (tmp_path / "not-a-stamp").mkdir()

    moves = bisync_hold_guard.reconcile_moves(
        bisync_hold_guard.Rclone(rclone), str(tmp_path), now - timedelta(days=3)
    )

    assert moves == {"/t/b.mp4": "/h/b.mp4"}
