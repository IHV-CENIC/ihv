"""Keep the s3-mirror commands runnable from the package layout that the image copies."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
SOURCES = REPOSITORY_ROOT / "storage/k8s/s3-mirror-sources.list"


@pytest.mark.parametrize(
    "module",
    [
        "storage.recovery.mirror.shared_media_mirror",
        "storage.recovery.mirror.regional_s3_artifact_repair",
    ],
)
def test_mirror_command_runs_from_the_image_package_layout(tmp_path, module):
    """Run each image command from the listed files at their package paths only."""
    for relative in SOURCES.read_text(encoding="utf-8").splitlines():
        if relative.endswith(".py"):
            destination = tmp_path / "opt" / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPOSITORY_ROOT / relative, destination)
    outside = tmp_path / "outside"
    outside.mkdir()

    result = subprocess.run(
        [sys.executable, "-P", "-m", module, "--help"],
        cwd=outside,
        env={**os.environ, "PYTHONPATH": str(tmp_path / "opt")},
        capture_output=True,
        text=True,
        timeout=20,
    )

    assert result.returncode == 0, result.stderr
    assert "usage:" in result.stdout
