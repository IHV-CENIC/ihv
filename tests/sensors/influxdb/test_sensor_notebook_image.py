"""Validate the self-contained sensor notebook profile payload."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest
import yaml

from sensors.influxdb.notebook_generation.sensor_export_notebook import (
    render_export_notebook,
    render_private_export_notebook,
)
from sensors.influxdb.notebook_generation.sensor_notebook_documents import (
    render_repo_root_lookup,
)


def _copy_image_sources(root: Path) -> Path:
    """Copy the files that the sensor image packages into one folder, as in /opt/ihv."""
    for source in Path("notebooks/images/sensor-image-sources.list").read_text().splitlines():
        target = root / source
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    return root


def test_sensor_image_payload_imports_without_the_checkout(tmp_path):
    """Import export, analysis, decoding, and cache owners from the packaged files."""
    _copy_image_sources(tmp_path)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from sensors.influxdb.sensor_export import sensor_catalog; "
            "assert not sensor_catalog().empty; "
            "from sensors.influxdb import sensor_csv_analysis; "
            "assert sensor_csv_analysis.CsvSelection().bounds(); "
            "from sensors.influxdb import sensor_csv_decoding; "
            "assert sensor_csv_decoding.decode_observations; "
            "from sensors.influxdb.sensor_csv_analysis_cache import AnalysisCache; "
            "assert AnalysisCache.prepare; "
            "from sensors.influxdb.sensor_analysis_worker import prepare_background; "
            "assert prepare_background; "
            "from sensors.influxdb.public_client import load_public_readings; "
            "assert load_public_readings",
        ],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_public_export_setup_cell_selects_the_image_helper_folder_from_the_hub_home(
    tmp_path, monkeypatch
):
    """Select the helper folder that the image names when the kernel starts in the home."""
    from sensors.influxdb import public_pages

    # The image must name the folder that holds its copy of the helpers.
    dockerfile = Path("notebooks/images/Dockerfile.sensor-jupyterhub").read_text().splitlines()
    assert "ENV NOTEBOOK_REPO_ROOT=/opt/ihv" in dockerfile
    assert "COPY sensors /opt/ihv/sensors" in dockerfile
    packaged = _copy_image_sources(tmp_path / "opt/ihv")
    home = tmp_path / "home/jovyan"
    home.mkdir(parents=True)
    monkeypatch.chdir(home)
    monkeypatch.setenv("NOTEBOOK_REPO_ROOT", str(packaged))
    monkeypatch.setattr(sys, "path", list(sys.path))
    # Replace only the HTTP request. The cell lists the measurements from this reply.
    monkeypatch.setattr(public_pages, "request_json", lambda *_: {"measurements": ["co2"]})
    setup = next(
        "".join(cell["source"])
        for cell in render_export_notebook()["cells"]
        if cell["cell_type"] == "code"
    )
    shown: list[object] = []
    namespace = {"display": shown.append}
    exec(compile(setup, "export-setup-cell", "exec"), namespace)
    assert namespace["repo_root"] == packaged
    assert shown == [["co2"]]


@pytest.mark.parametrize(
    ("render", "helper_path"),
    [
        (render_export_notebook, "sensors/influxdb/public_client.py"),
        (render_private_export_notebook, "sensors/influxdb/sensor_export.py"),
    ],
    ids=["public", "private"],
)
def test_export_setup_cells_name_the_root_variable_when_no_folder_holds_the_helpers(
    tmp_path, monkeypatch, render, helper_path
):
    """Stop each export setup cell with a message that names the variable to set."""
    # NOTEBOOK_REPO_ROOT names an empty folder. The test needs a folder outside a checkout.
    empty = tmp_path / "empty"
    empty.mkdir()
    assert not any((root / helper_path).is_file() for root in (empty, *empty.parents))
    monkeypatch.chdir(empty)
    monkeypatch.setenv("NOTEBOOK_REPO_ROOT", str(empty))
    monkeypatch.setattr(sys, "path", list(sys.path))
    setup = next(
        "".join(cell["source"]) for cell in render()["cells"] if cell["cell_type"] == "code"
    )
    # Both notebooks must take the search from the one shared renderer.
    assert render_repo_root_lookup(helper_path) in setup
    message = f"Set NOTEBOOK_REPO_ROOT to a folder that holds {helper_path}."
    with pytest.raises(RuntimeError, match=re.escape(message)):
        exec(compile(setup, "export-setup-cell", "exec"), {})


def test_sensor_profile_uses_the_packaged_notebook_without_a_gpu():
    """Start the sensor profile on its image notebook on amd64 with no GPU limits."""
    config = yaml.safe_load(Path("notebooks/k8s/config.yaml").read_text())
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
    """Refresh the notebook each launch and back up checkpoints once before repair."""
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
    """Seed both notebook names from the current source on first launch, with no temp files."""
    from sensors.influxdb.sensor_notebook_home import prepare_home

    source = tmp_path / "source.ipynb"
    source.write_text('{"cells": []}')
    home = tmp_path / "home"
    home.mkdir()
    release = prepare_home(source, home)
    assert release.read_bytes() == source.read_bytes()
    assert (home / "sensor-data-export.ipynb").read_bytes() == source.read_bytes()
    assert not list(home.glob(".sensor-notebook-*"))


@pytest.mark.parametrize("inaccessible", ["file", "directory", "root", "readonly-file"])
def test_sensor_home_preserves_inaccessible_originals_and_repairs_files(
    tmp_path, capsys, inaccessible
):
    """Back up inaccessible checkpoints with their modes once and leave a writable tree."""
    from sensors.influxdb.sensor_notebook_home import prepare_home

    source = tmp_path / "source.ipynb"
    source.write_text('{"cells": []}')
    home = tmp_path / "home"
    home.mkdir()
    checkpoints = home / ".ipynb_checkpoints"
    checkpoints.mkdir()
    (checkpoints / "readable.ipynb").write_text("readable checkpoint")
    directory = checkpoints / "nested"
    directory.mkdir()
    checkpoint = directory / "saved.ipynb"
    checkpoint.write_text("original checkpoint")
    restricted = (
        checkpoint
        if inaccessible in {"file", "readonly-file"}
        else directory
        if inaccessible == "directory"
        else checkpoints
    )
    mode = 0o444 if inaccessible == "readonly-file" else 0o000
    restricted.chmod(mode)
    backup = None
    try:
        prepare_home(source, home)
        backups = list(home.glob(".ipynb_checkpoints.backup-*"))
        assert len(backups) == 1
        backup = backups[0]
        old_restricted = backup / restricted.relative_to(checkpoints)
        assert old_restricted.stat().st_mode & 0o777 == mode
        assert os.access(checkpoints, os.R_OK | os.W_OK | os.X_OK)
        if inaccessible != "root":
            assert (checkpoints / "readable.ipynb").read_text() == "readable checkpoint"
        if inaccessible == "readonly-file":
            assert (checkpoints / "nested/saved.ipynb").read_text() == "original checkpoint"
            assert os.access(checkpoints / "nested/saved.ipynb", os.W_OK)
        else:
            assert not (checkpoints / "nested/saved.ipynb").exists()
            assert "retained inaccessible originals" in capsys.readouterr().err
        (checkpoints / "new.ipynb").write_text("new checkpoint")
        prepare_home(source, home)
        assert len(list(home.glob(".ipynb_checkpoints.backup-*"))) == 1
        old_restricted.chmod(0o755 if old_restricted.is_dir() else 0o644)
        assert (backup / "nested/saved.ipynb").read_text() == "original checkpoint"
    finally:
        if backup is not None:
            target = backup / restricted.relative_to(checkpoints)
            target.chmod(0o755 if target.is_dir() else 0o644)
        elif restricted.exists():
            restricted.chmod(0o755 if restricted.is_dir() else 0o644)


def test_sensor_home_rolls_back_when_replacement_publication_fails(tmp_path, monkeypatch):
    """Leave checkpoints unchanged and no backup when the repaired tree fails to publish."""
    from sensors.influxdb.sensor_notebook_home import prepare_home

    source = tmp_path / "source.ipynb"
    source.write_text('{"cells": []}')
    home = tmp_path / "home"
    home.mkdir()
    checkpoints = home / ".ipynb_checkpoints"
    checkpoints.mkdir()
    saved = checkpoints / "saved.ipynb"
    saved.write_text("original checkpoint")
    saved.chmod(0o444)
    rename = Path.rename

    def fail_replacement(path, target):
        if path.name == "checkpoints":
            raise OSError("publication failed")
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", fail_replacement)
    with pytest.raises(OSError, match="publication failed"):
        prepare_home(source, home)
    assert saved.read_text() == "original checkpoint"
    assert saved.stat().st_mode & 0o777 == 0o444
    assert not list(home.glob(".ipynb_checkpoints.backup-*"))
    assert not list(home.glob(".checkpoint-repair-*"))


def test_sensor_home_does_not_hide_checkpoint_io_failures(tmp_path, monkeypatch):
    """Raise a checkpoint copy failure and leave the original checkpoints unchanged."""
    from sensors.influxdb.sensor_notebook_home import prepare_home

    source = tmp_path / "source.ipynb"
    source.write_text('{"cells": []}')
    home = tmp_path / "home"
    home.mkdir()
    checkpoints = home / ".ipynb_checkpoints"
    checkpoints.mkdir()
    saved = checkpoints / "saved.ipynb"
    saved.write_text("original checkpoint")
    saved.chmod(0o444)

    def fail_copy(*args, **kwargs):
        raise OSError("checkpoint storage failed")

    monkeypatch.setattr(shutil, "copyfile", fail_copy)
    with pytest.raises(shutil.Error, match="checkpoint storage failed"):
        prepare_home(source, home)
    assert saved.read_text() == "original checkpoint"
    assert saved.stat().st_mode & 0o777 == 0o444
    assert not list(home.glob(".ipynb_checkpoints.backup-*"))
    assert not list(home.glob(".checkpoint-repair-*"))


def test_analysis_home_seed_preserves_existing_edits(tmp_path):
    """Seed the analysis notebook once and never overwrite later user edits."""
    from sensors.influxdb.sensor_notebook_home import seed_analysis_notebook

    source = tmp_path / "source.ipynb"
    source.write_text('{"cells": []}')
    home = tmp_path / "home"
    home.mkdir()
    destination = seed_analysis_notebook(source, home)
    assert destination.read_bytes() == source.read_bytes()
    destination.write_text("saved notes and selection")
    seed_analysis_notebook(source, home)
    assert destination.read_text() == "saved notes and selection"
    assert not list(home.glob(".sensor-analysis-*"))


def test_analysis_home_seed_keeps_a_file_created_during_publication(tmp_path, monkeypatch):
    """Keep a notebook the user saves while seeding runs and leave no staged file."""
    from sensors.influxdb.sensor_notebook_home import seed_analysis_notebook

    source = tmp_path / "source.ipynb"
    source.write_text('{"cells": []}')
    home = tmp_path / "home"
    home.mkdir()
    link = os.link

    def concurrent_create(staged, destination):
        Path(destination).write_text("user saved this while startup was running")
        link(staged, destination)

    monkeypatch.setattr(os, "link", concurrent_create)
    destination = seed_analysis_notebook(source, home)
    assert destination.read_text() == "user saved this while startup was running"
    assert not list(home.glob(".sensor-analysis-*"))
