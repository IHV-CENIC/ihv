"""Behavior contracts for the Mac Studio ChirpStack database backup runner."""

from __future__ import annotations

import hashlib
import plistlib
from pathlib import Path

import pytest

from tests.support.chirpstack_studio_test_support import ROOT, Studio


SCRIPT = ROOT / "storage/macos/run-chirpstack-database-backup.sh"
DATABASES = {"archive": "chirpstack_integration", "core": "chirpstack"}
TITLES = {"archive": "archive backup", "core": "ChirpStack core backup"}
SCHEDULES = {"archive": {"Hour": 1, "Minute": 0}, "core": {"Hour": 1, "Minute": 10}}


def dumps(studio: Studio, database: str) -> list[Path]:
    """Return every local file in one database backup folder.

    Args:
        studio: Temporary Studio home that ran the runner.
        database: PostgreSQL database name.

    Returns:
        The sorted local backup files, or an empty list.
    """

    folder = studio.support / "archive-backups" / database
    return sorted(folder.iterdir()) if folder.exists() else []


@pytest.mark.parametrize("label", sorted(DATABASES))
def test_backup_records_one_verified_private_copy(tmp_path: Path, label: str) -> None:
    """Dump the selected database once, copy it to West, and record its receipt."""

    studio = Studio(tmp_path, SCRIPT)
    database = DATABASES[label]

    result = studio.run(label)

    assert result.returncode == 0, result.stderr
    [dump] = dumps(studio, database)
    assert dump.name.startswith(f"{database}-") and dump.name.endswith(".dump.age")
    assert dump.read_text() == f"age:dump:-U ihv -d {database} -Fc --no-owner --no-acl"
    remote = studio.bucket / "ihv-cenic/_backups" / database / dump.name
    assert remote.read_bytes() == dump.read_bytes()
    state = studio.state(label)
    assert state["status"] == "ok"
    assert state["backup_file"] == dump.name
    assert state["bytes"] == dump.stat().st_size
    assert state["sha256"] == hashlib.sha256(dump.read_bytes()).hexdigest()
    calls = studio.calls.read_text()
    assert (
        f"lockf -t 0 {studio.support}/chirpstack-{label}-backup.lock {SCRIPT} {label}\n"
        in calls
    )
    assert "rclone copyto --immutable --s3-acl private " in calls
    assert (
        "--head https://s3-west.nrp-nautilus.io/ihv-cenic/_backups/"
        f"{database}/{dump.name}\n" in calls
    )
    assert result.stdout == (
        f"Encrypted {TITLES[label]} verified: {dump.name} ({dump.stat().st_size} bytes).\n"
    )


def test_second_run_on_one_day_reuses_the_dump(tmp_path: Path) -> None:
    """Retry the West copy without a second database dump on the same UTC day."""

    studio = Studio(tmp_path, SCRIPT)

    assert studio.run("core").returncode == 0
    assert studio.run("core").returncode == 0

    assert len(dumps(studio, "chirpstack")) == 1
    assert studio.calls.read_text().count("docker compose") == 1


@pytest.mark.parametrize(
    ("stub_env", "message"),
    [
        ({"STUB_READBACK": "other"}, "S3 readback differs from the local copy"),
        ({"STUB_HTTP_STATUS": "200"}, "is not confirmed private (HTTP 200)"),
    ],
)
def test_unverified_west_copy_records_failure(
    tmp_path: Path, stub_env: dict[str, str], message: str
) -> None:
    """Record a failing receipt when the West copy cannot be confirmed."""

    studio = Studio(tmp_path, SCRIPT)

    result = studio.run("archive", **stub_env)

    assert result.returncode == 1
    assert message in result.stderr
    assert studio.state("archive")["status"] == "failing"
    assert studio.state("archive")["exit_code"] == 1


def test_failed_dump_leaves_no_partial_file(tmp_path: Path) -> None:
    """Remove the partial ciphertext and keep the dump's exit code."""

    studio = Studio(tmp_path, SCRIPT)

    result = studio.run("core", STUB_PG_DUMP_EXIT="3")

    assert result.returncode == 3
    assert dumps(studio, "chirpstack") == []
    state = studio.state("core")
    assert (state["status"], state["exit_code"]) == ("failing", 3)
    assert "rclone" not in studio.calls.read_text()


@pytest.mark.parametrize("args", [(), ("other",), ("core", "extra")])
def test_runner_requires_exactly_one_known_label(
    tmp_path: Path, args: tuple[str, ...]
) -> None:
    """Stop before the lock or any receipt when the label is missing or unknown."""

    studio = Studio(tmp_path, SCRIPT)

    result = studio.run(*args)

    assert result.returncode == 2
    assert "Usage:" in result.stderr and "archive|core" in result.stderr
    assert studio.calls.read_text() == ""
    assert not studio.support.exists()


@pytest.mark.parametrize("label", sorted(DATABASES))
def test_each_launch_agent_passes_its_label(label: str) -> None:
    """Keep each label, schedule, and log while both agents share one runner."""

    plist = ROOT / f"storage/macos/com.ihv.chirpstack-{label}-backup.plist.tpl"
    manifest = plistlib.loads(plist.read_bytes())

    assert manifest["Label"] == f"com.ihv.chirpstack-{label}-backup"
    assert manifest["ProgramArguments"] == [
        "@@SCRIPTS_DIR@@/run-chirpstack-database-backup.sh",
        label,
    ]
    assert manifest["StartCalendarInterval"] == SCHEDULES[label]
    log = f"@@LOGS_DIR@@/ihv-chirpstack-{label}-backup.log"
    assert (manifest["StandardOutPath"], manifest["StandardErrorPath"]) == (log, log)
