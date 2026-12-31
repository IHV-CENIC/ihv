"""Behavior of the WAL-G retention steps that the monthly retention CronJobs run."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path

import pytest

from storage.recovery.walg import walg_retention as retention
from tests.support.shell_script_test_support import write_executable

NOW = datetime(2027, 2, 21, 10, 37, tzinfo=UTC)


def _entry(name: str, finished: datetime, finish_lsn: int) -> dict[str, object]:
    return {
        "backup_name": name,
        "time": finished.isoformat(),
        "finish_time": finished.isoformat(),
        "start_time": (finished - timedelta(minutes=10)).isoformat(),
        "finish_lsn": finish_lsn,
    }


def _weekly(count: int, last: datetime = NOW - timedelta(days=1)) -> list[dict[str, object]]:
    """Return ``count`` weekly backups, oldest first, the newest finished at ``last``."""
    return [
        _entry(
            f"base_0000000100000000000000{index:02X}",
            last - timedelta(weeks=count - 1 - index),
            0x1000000 * (index + 1),
        )
        for index in range(count)
    ]


class FakeWalg:
    """Answer ``wal-g`` commands from a backup listing, and apply ``delete before`` to it."""

    def __init__(self, entries: list[dict[str, object]]) -> None:
        self.entries = entries
        self.calls: list[list[str]] = []

    def __call__(self, command: Sequence[str]) -> str:
        self.calls.append(list(command))
        if list(command[:2]) == ["wal-g", "backup-list"]:
            return json.dumps(self.entries) if self.entries else ""
        if list(command[:3]) == ["wal-g", "delete", "before"]:
            assert command[4] == "--confirm"
            names = [entry["backup_name"] for entry in self.entries]
            self.entries = self.entries[names.index(command[3]) :]
            return ""
        raise AssertionError(f"unexpected command {command}")


def _restore(
    plan: retention.Plan, redo_done: str = "1/0", result: str = "ok"
) -> dict[str, object]:
    return retention.read_restore(
        f"backup={plan.check}\nredo_done={redo_done}\nin_recovery=f\n"
        "database=thingsboard relations=412\nresult=" + result + "\n"
    )


def test_the_boundary_is_the_newest_backup_older_than_the_window() -> None:
    """Keep the newest backup before the cutoff, so every point of the window stays."""
    backups = retention.parse_backups(json.dumps(_weekly(8)))
    plan = retention.make_plan(backups, NOW, 30)

    # Ages 50, 43, 36, 29, ... days: the 36-day backup is the newest before the cutoff.
    assert plan.boundary == backups[2].name
    assert backups[2].finished <= NOW - timedelta(days=30) < backups[3].finished
    assert plan.check == plan.boundary
    assert plan.older == [backup.name for backup in backups[:2]]
    assert plan.kept == 6
    assert plan.newest == backups[-1].name
    assert plan.newest_finish_lsn == backups[-1].finish_lsn


def test_a_young_archive_checks_its_oldest_backup_and_keeps_everything() -> None:
    """Before any backup is 30 days old, restore the oldest one and delete nothing."""
    backups = retention.parse_backups(json.dumps(_weekly(3)))
    plan = retention.make_plan(backups, NOW, 30)

    assert plan.boundary is None
    assert plan.check == backups[0].name
    assert plan.older == []
    assert plan.kept == 3


def test_an_empty_archive_has_no_plan() -> None:
    """Refuse to plan for an archive that holds no base backup."""
    with pytest.raises(retention.RetentionError, match="no base backup"):
        retention.make_plan(retention.parse_backups(""), NOW, 30)


def test_parse_lsn_reads_the_two_hexadecimal_halves() -> None:
    """Read a WAL position as the high and low 32-bit halves in hexadecimal."""
    assert retention.parse_lsn("8D/F6000000") == (0x8D << 32) + 0xF6000000
    assert retention.parse_lsn("0/23000028") == 0x23000028


def test_purge_deletes_before_the_checked_boundary_only() -> None:
    """Delete only the backups older than the boundary that the restore checked."""
    walg = FakeWalg(_weekly(8))
    plan = retention.make_plan(retention.parse_backups(json.dumps(walg.entries)), NOW, 30)

    result = retention.purge_step({}, walg, plan, _restore(plan))

    assert result["purge"] == "done"
    assert result["boundary"] == plan.boundary
    assert result["deleted"] == plan.older
    assert result["kept"][0] == plan.boundary
    assert ["wal-g", "delete", "before", plan.boundary, "--confirm"] in walg.calls


def test_purge_without_a_boundary_deletes_nothing() -> None:
    """Run no delete while no backup is older than the retention window."""
    walg = FakeWalg(_weekly(3))
    plan = retention.make_plan(retention.parse_backups(json.dumps(walg.entries)), NOW, 30)

    result = retention.purge_step({}, walg, plan, _restore(plan))

    assert result["purge"] == "none"
    assert not [call for call in walg.calls if call[1] == "delete"]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda plan: _restore(plan, result="failed"), "did not pass"),
        (
            lambda plan: retention.read_restore(
                "backup=base_other\nredo_done=1/0\nresult=ok\n"
            ),
            "not base_",
        ),
        (lambda plan: _restore(plan, redo_done=""), "no end of redo"),
        # A gap in the WAL ends the replay early, before the newest backup's stop point.
        (lambda plan: _restore(plan, redo_done="0/4000000"), "before the stop point"),
    ],
)
def test_purge_refuses_without_a_full_restore_check(change, reason: str) -> None:
    """Refuse unless the restore checked the boundary and replayed past the newest backup."""
    walg = FakeWalg(_weekly(8))
    plan = retention.make_plan(retention.parse_backups(json.dumps(walg.entries)), NOW, 30)

    with pytest.raises(retention.RetentionError, match=reason):
        retention.purge_step({}, walg, plan, change(plan))
    assert not [call for call in walg.calls if call[1] == "delete"]


def test_purge_refuses_when_too_few_backups_remain() -> None:
    """Fewer weekly backups than the window should hold means the backups stopped."""
    entries = _weekly(8)
    walg = FakeWalg(entries[:4] + entries[6:7])
    plan = retention.make_plan(retention.parse_backups(json.dumps(walg.entries)), NOW, 30)

    with pytest.raises(retention.RetentionError, match="only 3 backups remain"):
        retention.purge_step({}, walg, plan, _restore(plan))
    retention.purge_step({"WALG_RETAIN_MIN_BACKUPS": "3"}, walg, plan, _restore(plan))


def test_purge_refuses_when_the_boundary_is_gone() -> None:
    """Refuse the purge when the checked boundary is no longer in the listing."""
    walg = FakeWalg(_weekly(8))
    plan = retention.make_plan(retention.parse_backups(json.dumps(walg.entries)), NOW, 30)
    walg.entries = walg.entries[4:]

    with pytest.raises(retention.RetentionError, match="no longer listed"):
        retention.purge_step({}, walg, plan, _restore(plan))


def test_plan_step_writes_the_plan_and_copies_the_restore_tools(
    tmp_path: Path, monkeypatch
) -> None:
    """Write the plan and the backup name, and copy wal-g and the restore script."""
    fake = tmp_path / "bin" / "wal-g"
    fake.parent.mkdir()
    write_executable(fake, "#!/bin/sh\n")
    monkeypatch.setenv("PATH", str(fake.parent))
    walg = FakeWalg(_weekly(8))

    plan = retention.plan_step(
        {"WALG_RETAIN_DAYS": "30"},
        walg,
        NOW,
        tmp_path / "plan.json",
        tmp_path / "check-backup",
        tmp_path / "tools",
    )

    assert json.loads((tmp_path / "plan.json").read_text()) == asdict(plan)
    assert (tmp_path / "check-backup").read_text() == plan.check + "\n"
    for name in ("wal-g", "restore_check.sh"):
        assert (tmp_path / "tools" / name).stat().st_mode & 0o111
    assert (
        tmp_path / "tools" / "restore_check.sh"
    ).read_text() == retention.RESTORE_SCRIPT.read_text()


def test_main_prints_one_json_line_and_fails_a_refused_purge(
    tmp_path: Path, capsys, monkeypatch
) -> None:
    """Print one JSON line and exit 1 when a guard refuses the purge."""
    walg = FakeWalg(_weekly(8))
    plan = retention.make_plan(retention.parse_backups(json.dumps(walg.entries)), NOW, 30)
    (tmp_path / "plan.json").write_text(json.dumps(asdict(plan)))
    (tmp_path / "restore.txt").write_text("backup=x\nresult=failed\n")
    monkeypatch.setattr(retention, "_run", walg)

    code = retention.main(
        [
            "purge",
            "--plan",
            str(tmp_path / "plan.json"),
            "--restore",
            str(tmp_path / "restore.txt"),
        ],
        env={},
    )

    line = json.loads(capsys.readouterr().out)
    assert code == 1
    assert line["ok"] is False
    assert "purge refused" in line["error"]
