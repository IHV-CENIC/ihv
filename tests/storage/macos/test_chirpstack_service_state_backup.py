"""Safety and receipt contracts for the Mac Studio Redis and Mosquitto backup."""

from __future__ import annotations

import hashlib
import plistlib
import re
import subprocess
import sys
from pathlib import Path

from tests.support.chirpstack_studio_test_support import ROOT, Studio


SCRIPT = ROOT / "storage/macos/run-chirpstack-service-state-backup.sh"
PLIST = ROOT / "storage/macos/com.ihv.chirpstack-service-state-backup.plist.tpl"
WRITER = ROOT / "storage/macos/write-chirpstack-backup-state.py"
TODAY = "20261209"
TODAYS_FILES = {
    "redis": f"redis/redis-{TODAY}T081500Z.rdb.age",
    "mosquitto": f"mosquitto/mosquitto-{TODAY}T081501Z.db.age",
    "mosquitto_archive": f"mosquitto/mosquitto_archive-{TODAY}T081502Z.db.age",
}
PRUNE_CALLS = (
    "python3 prune-chirpstack-local-backups.py --apply\n"
    "python3 prune-chirpstack-west-s3.py --apply\n"
)


def studio_with_todays_files(tmp_path: Path) -> tuple[Studio, dict[str, Path]]:
    """Seed one encrypted file per component, so the runner skips capture.

    Args:
        tmp_path: Temporary directory for the Studio home.

    Returns:
        The Studio and the seeded local file for each component.
    """

    studio = Studio(tmp_path, SCRIPT)
    files = {}
    for component, relative in TODAYS_FILES.items():
        path = studio.support / "service-state-backups" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"age:{component}")
        files[component] = path
    return studio, files


def test_state_backup_captures_and_verifies_all_three_sources() -> None:
    """Keep each live state file stable, encrypted, and private."""

    script = SCRIPT.read_text()
    assert "components=(redis mosquitto mosquitto_archive)" in script
    assert "redis-cli BGSAVE" in script
    assert "rdb_last_bgsave_status:ok" in script
    assert "docker kill --signal=SIGUSR1" in script
    assert "raw_sha_before" in script and "raw_sha_after" in script
    assert 'docker exec "$container" cat "$source" | age -R "$recipient"' in script
    assert "rclone cat --bwlimit 4M" in script


def test_state_backup_records_each_verified_private_copy(tmp_path: Path) -> None:
    """Copy each daily file to West, verify it, record all three, then prune."""

    studio, files = studio_with_todays_files(tmp_path)

    result = studio.run(STUB_TODAY=TODAY)

    assert result.returncode == 0, result.stderr
    state = studio.state("service-state")
    assert state.pop("completed_at")
    assert state == {
        "backups": {
            component: {
                "backup_file": path.name,
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            for component, path in files.items()
        },
        "status": "ok",
    }
    calls = studio.calls.read_text()
    assert "docker" not in calls
    assert (
        f"lockf -t 0 {studio.support}/chirpstack-service-state-backup.lock {SCRIPT}\n" in calls
    )
    for path in files.values():
        remote = studio.bucket / "ihv-cenic/_backups/chirpstack_state" / path.name
        assert remote.read_bytes() == path.read_bytes()
        assert (
            "--head https://s3-west.nrp-nautilus.io/ihv-cenic/_backups/"
            f"chirpstack_state/{path.name}\n" in calls
        )
    assert "rclone copyto --immutable --s3-acl private " in calls
    assert calls.endswith(PRUNE_CALLS)
    assert re.fullmatch(
        r"ChirpStack service-state backup started at \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\.\n"
        r"Encrypted ChirpStack Redis and MQTT state backups verified\.\n",
        result.stdout,
    )


# Answers the Docker calls of one Mosquitto capture. STUB_SHAS lists the source hashes
# that successive ``sha256sum`` calls print, so a test can change the file during a read.
BROKER_STUBS = r"""
next_count() {
    local file="$STUB_COUNTS.$1" n
    n="$(cat "$file" 2>/dev/null || echo 0)"
    echo $((n + 1)) >"$file"
    echo "$n"
}
docker() {
    printf 'docker %s\n' "$*" >>"$STUB_CALLS"
    local shas
    case "$1 ${3:-}" in
    "exec stat") printf 'mtime-%s\n' "$(next_count mtime)" ;;
    "exec test") return 1 ;;
    "exec sha256sum") shas=($STUB_SHAS); printf '%s  %s\n' "${shas[$(next_count sha)]}" "$4" ;;
    "exec cat") printf 'mqtt-state' ;;
    kill*) ;;
    inspect*) printf 'true\n' ;;
    esac
}
sleep() { printf 'sleep %s\n' "$*" >>"$STUB_CALLS"; }
"""


def studio_missing_archive_broker(tmp_path: Path) -> Studio:
    """Seed today's Redis and primary broker files, so the run captures the archive broker.

    Args:
        tmp_path: Temporary directory for the Studio home.

    Returns:
        The Studio, with Docker stubs for one Mosquitto capture.
    """

    studio, files = studio_with_todays_files(tmp_path)
    files["mosquitto_archive"].unlink()
    with (tmp_path / "stubs.bash").open("a") as stubs:
        stubs.write(BROKER_STUBS)
    return studio


def test_capture_reads_again_when_an_autosave_replaces_the_source(tmp_path: Path) -> None:
    """Read a broker file again after its hash changes during a read, as on December 21.

    The primary broker saves after every 60 changes, and its 1.4 GB file takes long to read.
    """

    studio = studio_missing_archive_broker(tmp_path)

    result = studio.run(STUB_TODAY=TODAY, STUB_SHAS="a b c c", STUB_COUNTS=str(tmp_path / "n"))

    assert result.returncode == 0, result.stderr
    assert "chirpstack-docker-mosquitto-archive-1 changed during read 1 of 3." in result.stderr
    assert "sleep 10\n" in studio.calls.read_text()
    state = studio.state("service-state")
    archive = state["backups"]["mosquitto_archive"]
    path = studio.support / "service-state-backups/mosquitto" / archive["backup_file"]
    assert path.read_text() == "age:mqtt-state"
    assert not list(path.parent.glob("*.part"))


def test_capture_fails_after_three_changed_reads(tmp_path: Path) -> None:
    """Record a failure and keep no partial file when every read sees a new source file."""

    studio = studio_missing_archive_broker(tmp_path)

    result = studio.run(
        STUB_TODAY=TODAY, STUB_SHAS="a b c d e f", STUB_COUNTS=str(tmp_path / "n")
    )

    assert result.returncode == 1
    assert "changed during read 3 of 3." in result.stderr
    assert "Source persistence file changed during capture." in result.stderr
    assert re.search(r"failed with exit code 1 at \d{4}-\d\d-\d\dT", result.stderr)
    state = studio.state("service-state")
    assert state.pop("failed_at")
    assert state == {"exit_code": 1, "status": "failing"}
    mosquitto = studio.support / "service-state-backups/mosquitto"
    assert not list(mosquitto.glob("mosquitto_archive-*"))
    assert "prune-chirpstack" not in studio.calls.read_text()


def test_unconfirmed_private_copy_records_failure(tmp_path: Path) -> None:
    """Record a failing receipt and skip pruning when West answers anonymously."""

    studio, _files = studio_with_todays_files(tmp_path)

    result = studio.run(STUB_TODAY=TODAY, STUB_HTTP_STATUS="200")

    assert result.returncode == 1
    assert "is not confirmed private (HTTP 200)" in result.stderr
    state = studio.state("service-state")
    assert state.pop("failed_at")
    assert state == {"exit_code": 1, "status": "failing"}
    assert "prune-chirpstack" not in studio.calls.read_text()


def test_receipt_writer_requires_all_three_components(tmp_path: Path) -> None:
    """Refuse a service-state receipt that the retention script could not read."""

    state_file = tmp_path / "state.json"

    result = subprocess.run(
        [sys.executable, str(WRITER), "service-state", str(state_file)]
        + ["--backup", "redis", "redis-x.rdb.age", "1", "a" * 64],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "redis, mosquitto, mosquitto_archive" in result.stderr
    assert not state_file.exists()


def test_state_backup_has_its_own_daily_schedule() -> None:
    """Run after the archive and core database backup schedules."""

    manifest = plistlib.loads(PLIST.read_bytes())
    assert manifest["Label"] == "com.ihv.chirpstack-service-state-backup"
    assert manifest["StartCalendarInterval"] == {"Hour": 1, "Minute": 20}
    assert manifest["ProgramArguments"] == [
        "@@SCRIPTS_DIR@@/run-chirpstack-service-state-backup.sh"
    ]
