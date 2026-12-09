"""Safety and receipt contracts for the Mac Studio Redis and Mosquitto backup."""

from __future__ import annotations

import hashlib
import plistlib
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
    assert result.stdout == "Encrypted ChirpStack Redis and MQTT state backups verified.\n"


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
