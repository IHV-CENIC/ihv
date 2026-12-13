"""Exercise local and image-owned regional backup entrypoints without services."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from storage.recovery.protection import cvat_backend_backup as backup
from tests.support.cvat_backup_packaging_support import (
    render_backup_jobs,
    source_tree,
)

from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.native_image_context import unpack_native_context

ROOT = Path(__file__).resolve().parents[4]


def test_all_regional_commands_restore_from_the_image_context(tmp_path, monkeypatch):
    """Restore an archive through each regional program using only the image context."""
    jobs = render_backup_jobs(
        tmp_path,
        monkeypatch,
        "storage/recovery/protection/deploy_cvat_backend_backup.sh",
        "--suspended",
    )
    context = unpack_native_context(tmp_path, "alert-audit-backup") / "runtime"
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
        pod = pod_spec_of(job)
        container = pod["containers"][0]
        assert "scripts" not in {v["name"] for v in pod["volumes"]}
        # The failure-logging wrapper runs the regional program as its child command.
        wrapper, program = container["command"][:3], container["command"][3:]
        assert wrapper == ["python3", "/failure-code/failure-logging.pyz", "--"]
        command = [sys.executable, *program[1:-1]]
        restored = tmp_path / (job["metadata"]["name"] + "-restored")
        command += ["restore", str(archive), str(restored)]
        environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        environment.pop("PYTHONPATH", None)
        for item in container["env"]:
            if item["name"] == "PYTHONPATH":
                assert item["value"] == "/workspace"
                environment["PYTHONPATH"] = str(context)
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
        command += [str(ROOT / "storage/recovery/protection/cvat_backend_backup.py")]
        directory = tmp_path
    else:
        command += ["-m", "storage.recovery.protection.cvat_backend_backup"]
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
