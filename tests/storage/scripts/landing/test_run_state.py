"""Tests for the run state that the Mac media agents publish for the watchdog."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

import pytest

from storage.scripts.landing import run_state

STARTED = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
PREVIOUS_SUCCESS = "2026-12-17T12:00:00+00:00"


@pytest.mark.parametrize(
    ("errors", "skipped", "status", "reason"),
    [
        ([], "", "ok", ""),
        ([], "lock is held by nightly-upload", "skipped", "lock is held by nightly-upload"),
        (
            ["copy failed", "walk failed"],
            "lock is held",
            "failing",
            "copy failed; walk failed; lock is held",
        ),
    ],
)
def test_finish_run_sets_the_status_and_moves_the_last_success_only_on_success(
    tmp_path: Path, errors: list[str], skipped: str, status: str, reason: str
) -> None:
    """An error fails the run, a skip reason alone skips it, and success moves the mark."""

    path = tmp_path / "state/agent-state.json"

    state = run_state.finish_run(
        path,
        {"last_success_at": PREVIOUS_SUCCESS},
        started=STARTED,
        errors=errors,
        skipped=skipped,
        fields={"landed_files": 3},
    )

    assert (state["status"], state["reason"]) == (status, reason)
    assert state["last_success_at"] == (
        STARTED.isoformat() if status == "ok" else PREVIOUS_SUCCESS
    )
    assert list(state) == [
        "version",
        "status",
        "reason",
        "run_started_at",
        "updated_at",
        "last_success_at",
        "landed_files",
    ]
    assert json.loads(path.read_text(encoding="utf-8")) == state
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700


def test_finish_run_without_write_returns_the_state_and_creates_nothing(
    tmp_path: Path,
) -> None:
    """A dry run reports its state but leaves the state file and its folder absent."""

    path = tmp_path / "state/agent-state.json"

    state = run_state.finish_run(path, {}, started=STARTED, errors=[], fields={}, write=False)

    assert state["status"] == "ok"
    assert not path.parent.exists()
