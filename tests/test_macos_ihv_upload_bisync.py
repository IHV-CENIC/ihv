"""Regression coverage for the backup-Mac IHV-UPLOAD bidirectional sync agent."""

from pathlib import Path
import subprocess


SCRIPT = Path(__file__).parents[1] / "storage/macos/run-ihv-upload-bisync.sh"
PLIST = Path(__file__).parents[1] / "storage/macos/com.ihv.ihv-upload-bisync.plist.tpl"


def test_bisync_agent_is_guarded_and_quarantines_conflicts_on_external() -> None:
    """The scheduled two-way sync protects both mounted volumes and conflict losers."""

    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)], check=False, capture_output=True, text=True
    )

    assert result.returncode == 0, result.stderr
    script = SCRIPT.read_text(encoding="utf-8")
    assert 'readonly EXTERNAL_UPLOAD="${EXTERNAL_VOLUME}/IHV-UPLOAD"' in script
    assert 'readonly NVME_UPLOAD="${NVME_VOLUME}/IHV-UPLOAD"' in script
    assert (
        'readonly QUARANTINE_ROOT="${EXTERNAL_VOLUME}/IHV-UPLOAD-BISYNC-QUARANTINE"' in script
    )
    assert "--conflict-resolve path1" in script
    assert "--conflict-loser num" in script
    assert "--resilient" in script
    assert "--recover" in script
    assert "--max-delete" in script
    assert "--track-renames" in script
    assert (
        'rclone bisync "${EXTERNAL_UPLOAD}" "${NVME_UPLOAD}" "${bisync_args[@]}" \\\n'
        "        --track-renames"
    ) in script
    assert '--min-age "${FILE_SETTLE_AGE}"' in script
    assert 'readonly FILE_SETTLE_AGE="${IHV_UPLOAD_BISYNC_MIN_AGE:-30m}"' in script
    assert 'readonly CHECK_SYNC="${IHV_UPLOAD_BISYNC_CHECK_SYNC:-false}"' in script
    assert '--check-sync="${CHECK_SYNC}"' in script
    assert "--check-sync=true" not in script
    assert '"${INITIALIZE:-0}" == "1"' in script
    assert "--resync --resync-mode path1" in script
    assert "nvme-before-initialize" in script
    assert "quarantine_conflicts" in script
    assert 'rclone lsf "${source_root}"' in script
    assert '--include "*${marker}*"' in script
    assert 'rclone moveto "${source_root}/${relative_path}"' in script
    assert "--immutable" in script
    assert 'rclone mkdir "${STATE_ROOT}"' in script
    assert 'rclone mkdir "${QUARANTINE_ROOT}"' in script
    assert 'rclone touch "${INITIALIZED_MARKER}"' in script
    assert 'rclone_path_exists "${INITIALIZED_MARKER}"' in script
    assert 'mkdir -p "${STATE_ROOT}" "${QUARANTINE_ROOT}"' not in script
    assert 'find "${source_root}"' not in script
    assert 'mv "${conflict_path}"' not in script
    assert "rclone must be readable for macOS privacy attribution" in script
    assert "python3 is required for conflict quarantine parsing" in script


def test_bisync_launchagent_runs_on_a_bounded_interval() -> None:
    """launchd owns the recurring local-folder sync rather than an interactive shell."""

    plist = PLIST.read_text(encoding="utf-8")
    assert "com.ihv.ihv-upload-bisync" in plist
    assert "run-ihv-upload-bisync.sh" in plist
    assert "<integer>900</integer>" in plist
