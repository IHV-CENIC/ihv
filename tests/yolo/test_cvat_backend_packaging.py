"""Exercise existing local and projected regional backup entrypoints without services."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from storage.recovery import cvat_backend_backup as backup
from tests.support.cvat_backup_packaging_support import (
    project_backup_code,
    render_backup_code,
    source_tree,
)

ROOT = Path(__file__).resolve().parents[2]


def test_all_regional_commands_restore_from_their_projected_code(tmp_path, monkeypatch):
    """Restore an archive through each regional program using only its projected files."""
    configmap, *jobs = render_backup_code(
        tmp_path, monkeypatch, "storage/recovery/deploy_cvat_backend_backup.sh", "--suspended"
    )
    assert configmap["immutable"] is True
    assert {job["metadata"]["name"] for job in jobs} == {
        "cvat-backend-backup-west",
        "cvat-backend-backup-central",
        "cvat-backend-backup-east",
    }
    archive = tmp_path / "backend.tar.gz"
    rows = backup.capture(source_tree(tmp_path), archive)
    outside = tmp_path / "outside"
    outside.mkdir()
    for job in jobs:
        assert job["spec"]["suspend"] is True
        pod = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        container = pod["containers"][0]
        projection = next(v["configMap"] for v in pod["volumes"] if v["name"] == "scripts")
        assert projection["name"] == configmap["metadata"]["name"]
        mounted = tmp_path / job["metadata"]["name"]
        project_backup_code(configmap, projection, mounted)
        command = [sys.executable, *container["command"][1:-1]]
        command = [
            str(mounted / arg.removeprefix("/scripts/"))
            if arg.startswith("/scripts/")
            else arg
            for arg in command
        ]
        restored = tmp_path / (job["metadata"]["name"] + "-restored")
        command += ["restore", str(archive), str(restored)]
        environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        environment.pop("PYTHONPATH", None)
        for item in container["env"]:
            if item["name"] == "PYTHONPATH":
                assert item["value"] == "/scripts"
                environment["PYTHONPATH"] = str(mounted)
        result = subprocess.run(
            command, cwd=outside, env=environment, capture_output=True, text=True, timeout=20
        )
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == {"restoredFiles": 2, "ownership": False}
        actual = backup.inventory(restored)
        assert [
            {k: v for k, v in row.items() if k not in {"uid", "gid"}} for row in actual
        ] == [{k: v for k, v in row.items() if k not in {"uid", "gid"}} for row in rows]


@pytest.mark.parametrize("mode", ["file", "module"])
def test_source_backup_entrypoints_keep_invalid_region_failure(tmp_path, mode):
    """Reject an invalid region before client creation in both supported entrypoint forms."""
    command = [sys.executable]
    if mode == "file":
        command += [str(ROOT / "storage/recovery/cvat_backend_backup.py")]
        directory = tmp_path
    else:
        command += ["-m", "storage.recovery.cvat_backend_backup"]
        directory = ROOT
    command += ["backup"]
    environment = {**os.environ, "BACKUP_REGION": "invalid", "PYTHONDONTWRITEBYTECODE": "1"}
    environment.pop("PYTHONPATH", None)
    result = subprocess.run(
        command, cwd=directory, env=environment, capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 1
    assert json.loads(result.stdout) == {"status": "failed", "errorType": "ValueError"}
    assert result.stderr == ""
