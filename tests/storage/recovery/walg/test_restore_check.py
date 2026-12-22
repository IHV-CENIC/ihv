"""Run restore_check.sh against a real PostgreSQL archive, with a wal-g stand-in for S3.

A source server archives its WAL with ``cp`` and takes a base backup with ``pg_basebackup``.
The stand-in ``wal-g`` serves that backup and that archive, so the script runs its real
fetch, replay, and queries on a real server.
"""

from __future__ import annotations

from collections.abc import Iterator
import os
from pathlib import Path
import subprocess
import tempfile
import time

import pytest

from storage.recovery.walg import walg_retention as retention
from tests.support.postgres_runtime_test_support import postgres_bin_dir

FAKE_WALG = """#!/bin/sh
# Stand-in for wal-g: serve one base backup and one WAL archive from local directories.
set -eu
case "$1" in
backup-fetch)
	test "$3" = "$FAKE_BACKUP_NAME"
	# A full backup needs an empty destination.
	if [ -d "$2" ] && [ -n "$(ls -A "$2")" ]; then
		echo "destination $2 is not empty" >&2
		exit 1
	fi
	mkdir -p "$2"
	cp -R "$FAKE_BACKUP_DIR"/. "$2"/
	;;
wal-fetch)
	test -f "$FAKE_ARCHIVE/$2" || exit 1
	cp "$FAKE_ARCHIVE/$2" "$3"
	;;
*)
	echo "unexpected wal-g command: $*" >&2
	exit 2
	;;
esac
"""


def _run(*command: str | Path, **kwargs) -> str:
    return subprocess.run(
        [str(part) for part in command],
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
        **kwargs,
    ).stdout


def _restore_env(archive: dict[str, object], backup: str) -> tuple[dict[str, str], Path, Path]:
    """Return the script environment and the work and scratch directories of one run."""
    root = Path(str(archive["root"]))
    walg = root / "wal-g"
    walg.write_text(FAKE_WALG)
    walg.chmod(0o755)
    work, scratch = root / "work", root / "scratch"
    work.mkdir(exist_ok=True)
    scratch.mkdir(exist_ok=True)
    (work / "check-backup").write_text(f"{backup}\n")
    env = {
        **os.environ,
        "RESTORE_WORK": str(work),
        "RESTORE_SCRATCH": str(scratch),
        "RESTORE_PG_BIN": str(archive["bindir"]),
        "RESTORE_WALG": str(walg),
        "FAKE_BACKUP_NAME": "base_000000010000000000000002",
        "FAKE_BACKUP_DIR": str(archive["backup"]),
        "FAKE_ARCHIVE": str(archive["wal"]),
    }
    return env, work, scratch


def _restore(env: dict[str, str], timeout: int = 180) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["sh", str(retention.RESTORE_SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _psql(bindir: Path, socket: Path, sql: str, database: str = "postgres") -> str:
    return _run(
        bindir / "psql", "-X", "-At", "-h", socket, "-U", "postgres", "-d", database, "-c", sql
    ).strip()


@pytest.fixture
def archive(request: pytest.FixtureRequest) -> Iterator[dict[str, object]]:
    """Archive a small database: a base backup, rows after it, and every WAL segment.

    With the parameter ``"broken-locale"``, the archive also holds a database whose collation
    names a locale that the operating system lacks, so the restored server refuses it.
    """
    broken_locale = getattr(request, "param", None) == "broken-locale"
    bindir = postgres_bin_dir()
    with tempfile.TemporaryDirectory(prefix="ihv-rc-", dir="/tmp") as root_name:
        root = Path(root_name)
        source, wal, backup, socket = (
            root / "source",
            root / "wal",
            root / "backup",
            root / "s",
        )
        wal.mkdir()
        socket.mkdir()
        _run(
            bindir / "initdb",
            "-D",
            source,
            "-A",
            "trust",
            "-U",
            "postgres",
            "--no-locale",
            "-E",
            "UTF8",
        )
        with (source / "postgresql.conf").open("a") as conf:
            conf.write("listen_addresses = ''\narchive_mode = on\n")
            conf.write(f"archive_command = 'cp %p {wal}/%f'\n")
        server = subprocess.Popen(
            [bindir / "postgres", "-D", source, "-k", socket],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(100):
                if (
                    subprocess.run(
                        [bindir / "pg_isready", "-q", "-h", socket], check=False
                    ).returncode
                    == 0
                ):
                    break
                time.sleep(0.1)
            _psql(bindir, socket, "CREATE DATABASE app")
            if broken_locale:
                _psql(bindir, socket, "CREATE DATABASE moved")
                _psql(
                    bindir,
                    socket,
                    "UPDATE pg_database SET datcollate = 'xx_XX.IHV-MISSING'"
                    " WHERE datname = 'moved'",
                )
            _psql(
                bindir,
                socket,
                "CREATE TABLE reading AS SELECT generate_series(1, 1000) AS id",
                "app",
            )
            _run(
                bindir / "pg_basebackup",
                "-h",
                socket,
                "-U",
                "postgres",
                "-D",
                backup,
                "-X",
                "none",
                "-c",
                "fast",
            )
            # Rows after the backup reach the restore only through the archived WAL.
            _psql(
                bindir, socket, "INSERT INTO reading SELECT generate_series(1001, 1500)", "app"
            )
            switched = _psql(bindir, socket, "SELECT pg_walfile_name(pg_switch_wal())")
            for _ in range(100):
                if (wal / switched).exists():
                    break
                time.sleep(0.1)
            stop_lsn = retention.parse_lsn(
                _psql(bindir, socket, "SELECT pg_current_wal_lsn()")
            )
        finally:
            server.terminate()
            server.wait(timeout=30)
        yield {
            "bindir": bindir,
            "root": root,
            "wal": wal,
            "backup": backup,
            "stop_lsn": stop_lsn,
        }


def test_restore_check_replays_the_archive_and_reports_the_restored_server(archive) -> None:
    """Replay past the backup, report the server, and leave the archive unchanged."""
    root = archive["root"]
    walg = root / "wal-g"
    walg.write_text(FAKE_WALG)
    walg.chmod(0o755)
    work, scratch = root / "work", root / "scratch"
    work.mkdir()
    scratch.mkdir()
    (work / "check-backup").write_text("base_000000010000000000000002\n")
    archived = sorted(path.name for path in archive["wal"].iterdir())
    env = {
        **os.environ,
        "RESTORE_WORK": str(work),
        "RESTORE_SCRATCH": str(scratch),
        "RESTORE_PG_BIN": str(archive["bindir"]),
        "RESTORE_WALG": str(walg),
        "FAKE_BACKUP_NAME": "base_000000010000000000000002",
        "FAKE_BACKUP_DIR": str(archive["backup"]),
        "FAKE_ARCHIVE": str(archive["wal"]),
    }

    completed = subprocess.run(
        ["sh", str(retention.RESTORE_SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
    result = retention.read_restore((work / "restore.txt").read_text())
    assert result["result"] == "ok"
    assert result["backup"] == "base_000000010000000000000002"
    assert result["in_recovery"] == "f"
    assert int(str(result["segments"])) >= 1
    # The replay reached the rows written after the backup.
    assert retention.parse_lsn(str(result["redo_done"])) >= archive["stop_lsn"] - 0x1000000
    assert any(line.startswith("app relations=") for line in result["databases"])
    # The restored server promoted to a new timeline but wrote nothing to the archive.
    assert sorted(path.name for path in archive["wal"].iterdir()) == archived
    assert not (scratch / "pgdata").exists()


def test_restore_check_fails_when_the_backup_cannot_be_fetched(archive) -> None:
    """Fail without a result file when the backup cannot be fetched."""
    root = archive["root"]
    walg = root / "wal-g"
    walg.write_text(FAKE_WALG)
    walg.chmod(0o755)
    work, scratch = root / "work", root / "scratch"
    work.mkdir()
    scratch.mkdir()
    (work / "check-backup").write_text("base_missing\n")
    env = {
        **os.environ,
        "RESTORE_WORK": str(work),
        "RESTORE_SCRATCH": str(scratch),
        "RESTORE_PG_BIN": str(archive["bindir"]),
        "RESTORE_WALG": str(walg),
        "FAKE_BACKUP_NAME": "base_000000010000000000000002",
        "FAKE_BACKUP_DIR": str(archive["backup"]),
        "FAKE_ARCHIVE": str(archive["wal"]),
    }

    completed = subprocess.run(
        ["sh", str(retention.RESTORE_SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert completed.returncode != 0
    assert not (work / "restore.txt").exists()


def test_restore_check_removes_the_files_of_an_earlier_run(archive) -> None:
    """Start from an empty data directory when a failed run left its files in the claim."""
    env, work, scratch = _restore_env(archive, "base_000000010000000000000002")
    for leftover in ("pgdata", "socket"):
        (scratch / leftover).mkdir()
        (scratch / leftover / "left-by-an-earlier-run").write_text("x\n")
    (scratch / "postgres.log").write_text("an earlier log\n")

    completed = _restore(env)

    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert retention.read_restore((work / "restore.txt").read_text())["result"] == "ok"
    assert "an earlier log" not in (scratch / "postgres.log").read_text()


@pytest.mark.parametrize("archive", ["broken-locale"], indirect=True)
def test_restore_check_fails_when_a_database_does_not_open(archive) -> None:
    """Fail with no result file, and stop the server, when a database refuses connections."""
    env, work, scratch = _restore_env(archive, "base_000000010000000000000002")

    completed = _restore(env)

    assert completed.returncode != 0, completed.stdout
    assert "database moved does not open" in completed.stdout + completed.stderr
    assert not (work / "restore.txt").exists()
    # The trap stopped the restored server, so its data directory has no lock file.
    assert not (scratch / "pgdata" / "postmaster.pid").exists()
