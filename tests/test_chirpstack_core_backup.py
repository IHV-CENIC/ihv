"""Safety contracts for the Mac Studio ChirpStack core database backup."""

import plistlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "storage/macos/run-chirpstack-core-backup.sh"
PLIST = ROOT / "storage/macos/com.ihv.chirpstack-core-backup.plist.tpl"


def test_core_backup_is_encrypted_and_verified_before_success() -> None:
    """Keep the core dump encrypted before it leaves the Studio."""

    script = SCRIPT.read_text()
    assert "database=chirpstack\n" in script
    assert (
        "sh -c 'exec pg_dump -U \"$POSTGRES_USER\" -d chirpstack -Fc --no-owner --no-acl'"
        in script
    )
    assert 'age -R "${recipient}" -o "${part_file}"' in script
    assert "rclone copyto --immutable --s3-acl private" in script
    assert "rclone cat --bwlimit 2M" in script
    assert 'if [[ "${remote_sha}" != "${local_sha}" ]]' in script
    assert 'if [[ "${anonymous_status}" != "403" ]]' in script


def test_core_backup_runs_after_archive_backup() -> None:
    """Use a distinct daily schedule and state receipt for the core dump."""

    manifest = plistlib.loads(PLIST.read_bytes())
    script = SCRIPT.read_text()
    assert manifest["Label"] == "com.ihv.chirpstack-core-backup"
    assert manifest["StartCalendarInterval"] == {"Hour": 1, "Minute": 10}
    assert manifest["ProgramArguments"] == ["@@SCRIPTS_DIR@@/run-chirpstack-core-backup.sh"]
    assert "chirpstack-core-backup-state.json" in script
    assert "chirpstack-core-backup.lock" in script
