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
            "from sensors.influxdb.sensor_export import sensor_catalog; "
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
    assert config["singleuser"]["storage"]["capacity"] == "20Gi"
    assert not override.get("extra_resource_limits")
    assert override["node_selector"] == {"kubernetes.io/arch": "amd64"}


def test_sensor_home_refreshes_notebook_and_repairs_checkpoints(tmp_path):
    from sensors.influxdb.sensor_notebook_home import RELEASE_NOTEBOOK, prepare_home

    source = tmp_path / "source.ipynb"
    source.write_text('{"cells": []}')
    home = tmp_path / "home"
    home.mkdir()
    legacy = home / "sensor-data-export.ipynb"
    legacy.write_text("user edits")
    checkpoints = home / ".ipynb_checkpoints"
    checkpoints.mkdir()
    (checkpoints / "saved.ipynb").write_text("saved checkpoint")
    checkpoints.chmod(0o555)
    release = prepare_home(source, home)
    assert release.name == RELEASE_NOTEBOOK
    assert release.read_bytes() == source.read_bytes()
    assert legacy.read_bytes() == source.read_bytes()
    assert os.access(checkpoints, os.W_OK)
    assert (checkpoints / "saved.ipynb").read_text() == "saved checkpoint"
    backups = list(home.glob(".ipynb_checkpoints.backup-*"))
    assert len(backups) == 1
    assert (backups[0] / "saved.ipynb").read_text() == "saved checkpoint"
    release.write_text("release edits")
    prepare_home(source, home)
    assert release.read_bytes() == source.read_bytes()
    assert len(list(home.glob(".ipynb_checkpoints.backup-*"))) == 1
    backups[0].chmod(0o755)


def test_sensor_home_first_launch_seeds_current_notebook(tmp_path):
    from sensors.influxdb.sensor_notebook_home import prepare_home

    source = tmp_path / "source.ipynb"
    source.write_text('{"cells": []}')
    home = tmp_path / "home"
    home.mkdir()
    release = prepare_home(source, home)
    assert release.read_bytes() == source.read_bytes()
    assert (home / "sensor-data-export.ipynb").read_bytes() == source.read_bytes()
    assert not list(home.glob(".sensor-notebook-*"))
