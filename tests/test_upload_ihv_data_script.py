"""Regression coverage for the backup machine's staged sorted-prefix upload."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess


SCRIPT = Path(__file__).parents[1] / "storage/scripts/upload_ihv_data.sh"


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
    for pattern in (".DS_Store", "**/.DS_Store", "._*", "*/._*"):
        assert result.stderr.count(f"--exclude {pattern}") == 2


def test_uploader_rejects_missing_canonical_sorted_directory(
    tmp_path: Path,
) -> None:
    """An incomplete local migration cannot start just the raw-intake sync."""

    upload_root = tmp_path / "IHV-UPLOAD"
    upload_root.mkdir()
    result = _run_uploader(upload_root, tmp_path / "IHV/SORTED")

    assert result.returncode == 2
    assert "Canonical sorted directory not found" in result.stderr
    assert "before deploying this synchronized upload change" in result.stderr


def _run_uploader(
    upload_root: Path,
    sorted_root: Path,
) -> subprocess.CompletedProcess[str]:
    """Run the uploader's safe dry-run mode with an isolated AWS command shim."""

    fake_bin = upload_root.parent / "bin"
    fake_bin.mkdir()
    aws = fake_bin / "aws"
    aws.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    aws.chmod(0o755)
    env = os.environ | {
        "AWS_ACCESS_KEY_ID": "test-key",
        "AWS_SECRET_ACCESS_KEY": "test-secret",
        "DRY_RUN": "1",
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
