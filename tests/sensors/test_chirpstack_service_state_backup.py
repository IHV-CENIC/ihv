"""Safety contracts for the Mac Studio Redis and Mosquitto backup."""

import plistlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "storage/macos/run-chirpstack-service-state-backup.sh"
PLIST = ROOT / "storage/macos/com.ihv.chirpstack-service-state-backup.plist.tpl"


def test_state_backup_captures_and_verifies_all_three_sources() -> None:
    """Keep each live state file stable, encrypted, and private."""

    script = SCRIPT.read_text()
    assert "components=(redis mosquitto mosquitto_archive)" in script
    assert "redis-cli BGSAVE" in script
    assert "rdb_last_bgsave_status:ok" in script
    assert "docker kill --signal=SIGUSR1" in script
    assert "raw_sha_before" in script and "raw_sha_after" in script
    assert 'docker exec "$container" cat "$source" | age -R "$recipient"' in script
    assert "rclone copyto --immutable --s3-acl private" in script
    assert "rclone cat --bwlimit 4M" in script
    assert '[[ "$status" == 403 ]]' in script
    assert '"status": "failing"' in script


def test_state_backup_has_its_own_daily_schedule() -> None:
    """Run after the archive and core database backup schedules."""

    manifest = plistlib.loads(PLIST.read_bytes())
    assert manifest["Label"] == "com.ihv.chirpstack-service-state-backup"
    assert manifest["StartCalendarInterval"] == {"Hour": 1, "Minute": 20}
    assert manifest["ProgramArguments"] == [
        "@@SCRIPTS_DIR@@/run-chirpstack-service-state-backup.sh"
    ]
