"""Validate the self-contained sensor notebook profile payload."""

import os
from pathlib import Path
import shutil
import subprocess
import sys

import yaml


def test_sensor_image_payload_imports_without_the_checkout(tmp_path):
    for source in Path("notebooks/sensor-image-sources.list").read_text().splitlines():
        target = tmp_path / source
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from dashboard.influxdb.sensor_export import sensor_catalog; "
            "assert not sensor_catalog().empty",
        ],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_sensor_profile_uses_the_packaged_notebook_without_a_gpu():
    config = yaml.safe_load(Path("notebooks/config.yaml").read_text())
    profile = next(
        p for p in config["singleuser"]["profileList"] if p.get("slug") == "sensor-data"
    )
    override = profile["kubespawner_override"]
    assert profile["profile_group"] == "IHV"
    assert "/ihv-sensor-jupyterhub" in override["image_spec"]
    assert override["default_url"] == "/lab/tree/sensor-data-export.ipynb"
    assert override["uid"] == 1000
    assert not override.get("extra_resource_limits")
    assert override["node_selector"] == {"kubernetes.io/arch": "amd64"}
