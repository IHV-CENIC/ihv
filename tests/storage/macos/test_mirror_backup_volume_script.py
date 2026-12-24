"""Regression coverage for the copy-only archive mirror entrypoint."""

import os
from pathlib import Path
import shutil
import subprocess

import pytest


SCRIPT = Path(__file__).parents[3] / "storage/macos/mirror_backup_volume.sh"
GUARDS = Path(__file__).parents[3] / "storage/macos/volume_guards.sh"


def test_mirror_script_is_syntax_valid_and_copy_only() -> None:
    """The archive mirror stays guarded, never deletes, and holds each replaced file."""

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
    assert "--delete" not in script
    assert "PRUNE_ONLY" not in script
    assert 'rsync_args+=(--backup "--backup-dir=${HOLD_DIR}")' in script
    assert 'HOLD_DIR="${DESTINATION_VOLUME}/IHV-ARCHIVE-HOLD/mirror/' in script
    assert "--partial" in script
    assert "--dry-run" in script
    assert '"${APPLY:-0}" != "1"' in script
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


def _run_mirror(root: Path, **env: str) -> subprocess.CompletedProcess[str]:
    """Run a copy of the mirror against ``root/Volumes`` with stub volume identities.

    Args:
        root: Scratch directory that holds the ``Volumes`` tree and the staged script.
        **env: Extra environment values for this run.

    Returns:
        The completed mirror process with text output.
    """
    scripts = root / "scripts"
    scripts.mkdir(exist_ok=True)
    staged = scripts / SCRIPT.name
    staged.write_text(
        # rsync reads a relative --backup-dir from the destination: keep the volumes absolute.
        SCRIPT.read_text(encoding="utf-8").replace('"/Volumes/', f'"{root}/Volumes/'),
        encoding="utf-8",
    )
    shutil.copyfile(GUARDS, scripts / GUARDS.name)
    return subprocess.run(
        [
            "bash",
            "-c",
            'diskutil() { printf "Volume Name: %s\\n" "${2##*/}"; }; source "$1"',
            "bash",
            str(staged),
        ],
        env={**os.environ, **env},
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=root,
    )


@pytest.mark.parametrize("apply", [False, True])
def test_mirror_keeps_archive_only_files_and_holds_replaced_ones(
    tmp_path: Path, apply: bool
) -> None:
    """An archive-only capture survives, and a replaced archive file moves to the hold."""
    if shutil.which("rsync") is None:
        pytest.skip("rsync is required for the local mirror test")
    nvme = tmp_path / "Volumes/ihv-cenic-nvme/IHV/SORTED/B"
    archive = tmp_path / "Volumes/ihv-studio-ext/IHV/SORTED/B"
    nvme.mkdir(parents=True)
    archive.mkdir(parents=True)
    (nvme / "new.JPG").write_text("new capture", encoding="utf-8")
    (nvme / "changed.SRT").write_text("nvme version", encoding="utf-8")
    (archive / "changed.SRT").write_text("archive version, longer", encoding="utf-8")
    (archive / "older.JPG").write_text("archive-only capture", encoding="utf-8")

    result = _run_mirror(tmp_path, **({"APPLY": "1"} if apply else {}))

    assert result.returncode == 0, result.stderr
    assert "No file is deleted." in result.stderr
    assert (archive / "older.JPG").read_text(encoding="utf-8") == "archive-only capture"
    holds = list((tmp_path / "Volumes/ihv-studio-ext/IHV-ARCHIVE-HOLD/mirror").glob("*"))
    if not apply:
        assert not (archive / "new.JPG").exists()
        assert (archive / "changed.SRT").read_text(encoding="utf-8") == (
            "archive version, longer"
        )
        assert holds == []
        return
    assert (archive / "new.JPG").read_text(encoding="utf-8") == "new capture"
    assert (archive / "changed.SRT").read_text(encoding="utf-8") == "nvme version"
    assert len(holds) == 1
    held = holds[0] / "IHV/SORTED/B/changed.SRT"
    assert held.read_text(encoding="utf-8") == "archive version, longer"
