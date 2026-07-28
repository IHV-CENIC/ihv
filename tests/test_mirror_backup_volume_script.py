"""Regression coverage for the whole-volume backup mirror entrypoint."""

from pathlib import Path
import subprocess


SCRIPT = Path(__file__).parents[1] / "storage/macos/mirror_backup_volume.sh"


def test_mirror_script_is_syntax_valid_and_source_authoritative() -> None:
    """The migration mirror stays explicit, guarded, and free of boot-disk backups."""

    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    script = SCRIPT.read_text(encoding="utf-8")
    assert 'readonly SOURCE_VOLUME="/Volumes/ihv-cenic-nvme"' in script
    assert 'readonly DESTINATION_VOLUME="/Volumes/ihv-studio-ext"' in script
    assert 'readonly SOURCE_VOLUME_NAME="ihv-cenic-nvme"' in script
    assert 'readonly DESTINATION_VOLUME_NAME="ihv-studio-ext"' in script
    assert "-aE" not in script
    assert '"${FULL_CHECKSUM:-0}" == "1"' in script
    assert "rsync_args+=(--checksum)" in script
    assert "--delete-delay" in script
    assert "--delete-excluded" not in script
    assert "--partial" in script
    assert "--dry-run" in script
    assert '"${APPLY:-0}" != "1"' in script
    assert "--backup" not in script
    assert "--exclude='.DS_Store'" in script
    assert "--exclude='._*'" in script
    assert "--exclude='**/._*'" in script
    assert "--exclude='.ArchiveServiceTemp*'" in script
    assert "--exclude='.sync_*.db*'" in script
    assert "--exclude='**/.sync_*.db*'" in script
    assert "grape-leaf-disease-augmented-dataset/.git/lfs/incomplete/***" in script
    assert "grape-leaf-disease-augmented-dataset/.git/lfs/tmp/***" in script
    assert "grape-leaf-disease-augmented-dataset/.git/objects/info/***" in script
    assert "grape-leaf-disease-augmented-dataset/.git/refs/tags/***" in script
    assert "/.DocumentRevisions-V100/***" in script
    assert "--exclude='/.backup-quarantine-*'" in script
    assert "--exclude='/.backup-quarantine-*/***'" in script
    assert "--exclude='/.Trashes'" in script
    assert "/.Trashes/***" in script
    assert "[FAST CHECK]" in script
    assert "Phase 1/2: populate and fast-check" in script
    assert "Phase 2/2: fast-check and prune" in script
    assert '"${PRUNE_ONLY:-0}" == "1"' in script
    assert "PRUNE_ONLY=1 requires APPLY=1" in script
