"""Behavior contracts for the Mac Studio ChirpStack database backup runner."""

from __future__ import annotations

import hashlib
import json
import os
import plistlib
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "storage/macos/run-chirpstack-database-backup.sh"
RECIPIENT = ROOT / "storage/recovery/chirpstack-archive-backup-recipient.txt"
DATABASES = {"archive": "chirpstack_integration", "core": "chirpstack"}
TITLES = {"archive": "archive backup", "core": "ChirpStack core backup"}
SCHEDULES = {"archive": {"Hour": 1, "Minute": 0}, "core": {"Hour": 1, "Minute": 10}}

# The runner puts Homebrew and Docker ahead of the inherited PATH, so PATH stubs
# would lose to installed tools. BASH_ENV defines these functions in every
# non-interactive bash, including the lockf re-exec.
STUBS = r"""
docker() {
    printf 'docker %s\n' "$*" >>"$STUB_CALLS"
    while [[ $# -gt 0 && "$1" != sh ]]; do shift; done
    POSTGRES_USER=ihv PATH="$STUB_BIN:$PATH" "$@"
}
age() {
    printf 'age %s\n' "$*" >>"$STUB_CALLS"
    local out="${@: -1}"
    { printf 'age:'; cat; } >"$out"
}
rclone() {
    printf 'rclone %s\n' "$*" >>"$STUB_CALLS"
    local remote="${@: -1}"
    case "$1" in
    copyto)
        local src="${@: -2:1}" dst="$STUB_BUCKET/${remote#nrp:}"
        mkdir -p "${dst%/*}"
        if [[ -e "$dst" ]]; then cmp -s "$src" "$dst"; else cp "$src" "$dst"; fi
        ;;
    cat)
        if [[ -n "${STUB_READBACK:-}" ]]; then printf '%s' "$STUB_READBACK"
        else cat "$STUB_BUCKET/${remote#nrp:}"; fi
        ;;
    esac
}
curl() { printf 'curl %s\n' "$*" >>"$STUB_CALLS"; printf '%s' "${STUB_HTTP_STATUS:-403}"; }
lockf() { printf 'lockf %s\n' "$*" >>"$STUB_CALLS"; shift 3; "$@"; }
stat() { wc -c <"${@: -1}" | tr -d ' '; }
"""


class Studio:
    """One temporary Studio home with stubbed Docker, age, rclone, curl, and lockf."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.home = root / "home"
        self.calls = root / "calls.log"
        self.bucket = root / "bucket"
        self.support = self.home / "Library/Application Support/IHV"
        recipient = self.home / ".config/ihv/archive-backup/recipient.txt"
        recipient.parent.mkdir(parents=True)
        shutil.copyfile(RECIPIENT, recipient)
        (self.home / "chirpstack-docker").mkdir()
        stub_bin = root / "bin"
        stub_bin.mkdir()
        pg_dump = stub_bin / "pg_dump"
        pg_dump.write_text(
            '#!/bin/sh\nprintf "dump:%s" "$*"\nexit "${STUB_PG_DUMP_EXIT:-0}"\n'
        )
        pg_dump.chmod(0o755)
        (root / "stubs.bash").write_text(STUBS)
        self.calls.write_text("")
        self.env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.home),
            "BASH_ENV": str(root / "stubs.bash"),
            "STUB_CALLS": str(self.calls),
            "STUB_BIN": str(stub_bin),
            "STUB_BUCKET": str(self.bucket),
            "RCLONE_CONFIG": os.devnull,
            "DOCKER_HOST": "unix:///nonexistent",
        }

    def run(self, *args: str, **stub_env: str) -> subprocess.CompletedProcess[str]:
        """Run the runner once with optional stub settings.

        Args:
            *args: Command-line arguments for the runner.
            **stub_env: Stub settings such as ``STUB_HTTP_STATUS``.

        Returns:
            The completed runner process with captured text output.
        """

        return subprocess.run(
            ["/bin/bash", str(SCRIPT), *args],
            env={**self.env, **stub_env},
            capture_output=True,
            text=True,
            check=False,
        )

    def state(self, label: str) -> dict[str, object]:
        """Return the runner's state receipt for one label.

        Args:
            label: Backup label, ``archive`` or ``core``.

        Returns:
            The decoded state receipt.
        """

        path = self.support / f"chirpstack-{label}-backup-state.json"
        return json.loads(path.read_text())

    def dumps(self, database: str) -> list[Path]:
        """Return every local file in the database backup folder.

        Args:
            database: PostgreSQL database name.

        Returns:
            The sorted local backup files, or an empty list.
        """

        folder = self.support / "archive-backups" / database
        return sorted(folder.iterdir()) if folder.exists() else []


@pytest.mark.parametrize("label", sorted(DATABASES))
def test_backup_records_one_verified_private_copy(tmp_path: Path, label: str) -> None:
    """Dump the selected database once, copy it to West, and record its receipt."""

    studio = Studio(tmp_path)
    database = DATABASES[label]

    result = studio.run(label)

    assert result.returncode == 0, result.stderr
    [dump] = studio.dumps(database)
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

    studio = Studio(tmp_path)

    assert studio.run("core").returncode == 0
    assert studio.run("core").returncode == 0

    assert len(studio.dumps("chirpstack")) == 1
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

    studio = Studio(tmp_path)

    result = studio.run("archive", **stub_env)

    assert result.returncode == 1
    assert message in result.stderr
    assert studio.state("archive")["status"] == "failing"
    assert studio.state("archive")["exit_code"] == 1


def test_failed_dump_leaves_no_partial_file(tmp_path: Path) -> None:
    """Remove the partial ciphertext and keep the dump's exit code."""

    studio = Studio(tmp_path)

    result = studio.run("core", STUB_PG_DUMP_EXIT="3")

    assert result.returncode == 3
    assert studio.dumps("chirpstack") == []
    state = studio.state("core")
    assert (state["status"], state["exit_code"]) == ("failing", 3)
    assert "rclone" not in studio.calls.read_text()


@pytest.mark.parametrize("args", [(), ("other",), ("core", "extra")])
def test_runner_requires_exactly_one_known_label(
    tmp_path: Path, args: tuple[str, ...]
) -> None:
    """Stop before the lock or any receipt when the label is missing or unknown."""

    studio = Studio(tmp_path)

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
