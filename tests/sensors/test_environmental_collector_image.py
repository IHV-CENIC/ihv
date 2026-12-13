"""Exercise the collector image source layout without repository imports."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("module", "option"),
    [
        ("sensors.purpleair.sync", "--dry-run"),
        ("sensors.purpleair.service", "--interval-seconds"),
        ("sensors.thingsboard.weather_gov.observation_sync", "--lookback-days"),
    ],
)
def test_image_sources_run_collectors(tmp_path: Path, module: str, option: str) -> None:
    """Import each command using only the files staged by the cluster builder."""
    sources = ROOT / "sensors/k8s/collector-sources.list"
    for relative in sources.read_text().splitlines():
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    result = subprocess.run(
        [sys.executable, "-m", module, "--help"],
        cwd=tmp_path,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    assert option in result.stdout
