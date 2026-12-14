"""Regression coverage for the backup machine's staged sorted-prefix upload."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
from tests.support.shell_script_test_support import write_executable


SCRIPT = Path(__file__).parents[4] / "storage/scripts/nightly_upload/upload_ihv_data.sh"


def test_dry_run_syncs_raw_and_canonical_sorted_prefixes(tmp_path: Path) -> None:
    """The staged uploader keeps raw and canonical local trees separate."""

    upload_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED"
    upload_root.mkdir()
    sorted_root.mkdir(parents=True)
    result = _run_uploader(upload_root, sorted_root)

    assert result.returncode == 0
    assert "Target:  s3://ihv-cenic/IHV_UPLOAD/" in result.stderr
    assert "Sorted target: s3://ihv-cenic/IHV/SORTED/" in result.stderr
    assert "--exclude SORTED/*" not in result.stderr
    assert result.stderr.count("[DRY RUN] Would run:") == 2
    for pattern in (".DS_Store", "**/.DS_Store", "._*", "**/._*"):
        assert result.stderr.count(f"--exclude {pattern}") == 2
    assert result.stderr.count("upload_metadata.py") == 2
    assert result.stderr.count("--workers 32 --transfers 8") == 2
    assert "--exclude **/derivatives/**" in result.stderr
    assert "--exclude MISSIONS/**" in result.stderr
    assert "--exclude **/_COMBINED SET - continues *.txt" in result.stderr
    assert "--exclude **/_SPLIT SET - from set *.txt" in result.stderr
    assert "--checksum" not in result.stderr
    assert "--check-first" not in result.stderr
    assert "--ignore-checksum" not in result.stderr
    assert "--s3-disable-checksum" not in result.stderr
    assert "--track-renames" not in result.stderr
    assert result.stderr.count("--exclude _dagster_artifacts/**") == 1
    assert result.stderr.count("--exclude _watch/**") == 1
    assert result.stderr.count("--exclude _coordination/**") == 1
    assert result.stderr.count("--exclude *-chunking-*-*-*") == 2
    assert result.stderr.count("--exclude **/*-chunking-*-*-*") == 2


def test_delete_mode_requires_versioning_and_tracks_hash_renames(tmp_path: Path) -> None:
    """Delete-enabled uploads fail closed and optimize only content-verified moves."""

    upload_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED"
    upload_root.mkdir()
    sorted_root.mkdir(parents=True)
    result = _run_uploader(
        upload_root,
        sorted_root,
        delete_removed="1",
        versioning_status="Enabled",
    )

    assert result.returncode == 0, result.stderr
    assert "Versioning guard passed" in result.stderr
    assert result.stderr.count("rclone sync") == 2
    assert result.stderr.count("--track-renames --track-renames-strategy hash") == 2
    assert result.stderr.count("--checksum") == 2
    assert result.stderr.count("--exclude _dagster_artifacts/**") == 1
    assert result.stderr.count("--exclude _watch/**") == 1
    assert result.stderr.count("--exclude _coordination/**") == 1
    assert result.stderr.count("--exclude *-chunking-*-*-*") == 2
    assert result.stderr.count("--exclude **/*-chunking-*-*-*") == 2


def test_delete_mode_rejects_a_bucket_without_enabled_versioning(tmp_path: Path) -> None:
    """A mirror run cannot turn missing local paths into permanent S3 deletions."""

    upload_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED"
    upload_root.mkdir()
    sorted_root.mkdir(parents=True)
    result = _run_uploader(
        upload_root,
        sorted_root,
        delete_removed="1",
        versioning_status="Suspended",
    )

    assert result.returncode == 2
    assert "Refusing delete-enabled upload" in result.stderr
    assert "versioning is Suspended" in result.stderr
    assert "[DRY RUN] Would run:" not in result.stderr


def test_uploader_rejects_missing_canonical_sorted_directory(
    tmp_path: Path,
) -> None:
    """The uploader requires the canonical sorted tree before syncing raw intake."""

    upload_root = tmp_path / "IHV-UPLOAD"
    upload_root.mkdir()
    result = _run_uploader(upload_root, tmp_path / "IHV/SORTED")

    assert result.returncode == 2
    assert "Canonical sorted directory not found" in result.stderr
    assert "SORTED_LOCAL_DIR must identify the mounted canonical sorted tree" in result.stderr


def test_uploader_source_has_no_retired_sorted_tree_contract() -> None:
    """The active uploader must not inspect the superseded intake-local sorted tree."""

    source = SCRIPT.read_text(encoding="utf-8")

    assert "_sorted_data" not in source
    assert "legacy_sorted_dir" not in source


def _run_uploader(
    upload_root: Path,
    sorted_root: Path,
    *,
    delete_removed: str = "0",
    versioning_status: str = "Enabled",
    mode: str = "copy",
    dry_run: str = "1",
    audit_failure: str = "0",
) -> subprocess.CompletedProcess[str]:
    """Run the uploader's safe dry-run mode with an isolated AWS command shim."""

    fake_bin = upload_root.parent / "bin"
    fake_bin.mkdir()
    aws = fake_bin / "aws"
    write_executable(
        aws,
        "#!/usr/bin/env bash\n"
        'if [[ "$*" == *"get-bucket-versioning"* ]]; then\n'
        "    printf '%s\\n' \"${FAKE_VERSIONING_STATUS:-Enabled}\"\n"
        "fi\n",
    )
    rclone = fake_bin / "rclone"
    write_executable(
        rclone,
        "#!/usr/bin/env bash\n"
        'printf "%s\\n" "$*" >> "$FAKE_CALLS"\n'
        'if [[ "$1" == check && "$*" == *IHV_UPLOAD* ]]; then\n'
        '  exit "$FAKE_AUDIT_FAILURE"\nfi\n',
    )
    env = os.environ | {
        "AWS_ACCESS_KEY_ID": "test-key",
        "AWS_SECRET_ACCESS_KEY": "test-secret",
        "DRY_RUN": dry_run,
        "UPLOAD_MODE": mode,
        "UPLOAD_AUDIT_REPORT_DIR": str(upload_root.parent / "audit"),
        "FAKE_AUDIT_FAILURE": audit_failure,
        "FAKE_CALLS": str(upload_root.parent / "calls.txt"),
        "DELETE_REMOVED": delete_removed,
        "FAKE_VERSIONING_STATUS": versioning_status,
        "LOCAL_DIR": str(upload_root),
        "SORTED_LOCAL_DIR": str(sorted_root),
        "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
        "S3_BUCKET": "ihv-cenic",
        "SKIP_VOLUME_CHECK": "1",
    }
    return subprocess.run(
        ["bash", str(SCRIPT)],
        check=False,
        capture_output=True,
        env=env,
        text=True,
    )


def test_audit_reads_both_trees_without_copy_or_delete(tmp_path: Path) -> None:
    """The audit uses complete contents, including sources with no stored remote hash."""
    raw = tmp_path / "raw"
    sorted_root = tmp_path / "sorted"
    raw.mkdir()
    sorted_root.mkdir()
    result = _run_uploader(raw, sorted_root, mode="audit", delete_removed="1")
    assert result.returncode == 0, result.stderr
    assert result.stderr.count("rclone check --download --one-way") == 2
    assert "rclone copy" not in result.stderr
    assert "rclone sync" not in result.stderr
    assert "--combined" in result.stderr
    assert not (tmp_path / "audit").exists()


def test_audit_failure_still_checks_second_tree_and_returns_failure(tmp_path: Path) -> None:
    """A raw-tree mismatch does not hide sorted-tree audit results."""
    raw = tmp_path / "raw"
    sorted_root = tmp_path / "sorted"
    raw.mkdir()
    sorted_root.mkdir()
    result = _run_uploader(raw, sorted_root, mode="audit", dry_run="0", audit_failure="1")
    assert result.returncode == 1, result.stderr
    calls = (tmp_path / "calls.txt").read_text().splitlines()
    assert len(calls) == 2
    assert all(line.startswith("check --download --one-way") for line in calls)
    assert "Content audit failed" in result.stderr
