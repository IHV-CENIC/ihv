"""Load the CVAT programs from their native image file layouts."""

import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile


from k8s.images.image_push_pipeline import IMAGES, prepare
from tests.support.cvat_backup_packaging_support import render_backup_jobs
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.native_image_context import unpack_native_context
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).resolve().parents[3]


def test_operations_context_loads_the_flat_autoscaler_entrypoint(tmp_path, monkeypatch):
    """Import the image's program with only its declared files and module search path."""
    commands = tmp_path / "bin"
    commands.mkdir()
    kubectl = commands / "kubectl"
    write_executable(kubectl, "#!/bin/sh\nexit 99\n")
    monkeypatch.setenv("PATH", str(commands) + os.pathsep + os.environ["PATH"])
    archive = tmp_path / "operations.tgz"
    prepare(ROOT, IMAGES["operations"], archive)
    context = tmp_path / "context"
    with tarfile.open(archive) as bundle:
        bundle.extractall(context, filter="data")
    image = tmp_path / "image"
    image.mkdir()
    environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    environment.pop("PYTHONPATH", None)
    for line in (context / "k8s/images/Dockerfile.operations").read_text().splitlines():
        if not line.startswith(("COPY ", "ENV ")):
            continue
        words = shlex.split(line)
        if words and words[0] == "COPY":
            destination = image / words[-1].lstrip("/")
            for source in words[1:-1]:
                path = context / source
                if path.is_dir():
                    shutil.copytree(path, destination, dirs_exist_ok=True)
                else:
                    target = (
                        destination / path.name if words[-1].endswith("/") else destination
                    )
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, target)
        elif words and words[0] == "ENV":
            for assignment in words[1:]:
                key, value = assignment.split("=", 1)
                if key == "PYTHONPATH":
                    environment[key] = os.pathsep.join(
                        str(image / part.lstrip("/")) for part in value.split(":")
                    )
    result = subprocess.run(
        [
            sys.executable,
            "-S",
            "-c",
            "import runpy,sys; runpy.run_path(sys.argv[1],run_name='image_check')",
            str(image / "opt/ihv/autoscaler.py"),
        ],
        cwd=image,
        env=environment,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr


def test_recovery_image_contains_its_complete_import_closure(tmp_path, monkeypatch):
    """Load the coordinated recovery command using the native image context."""
    (job,) = render_backup_jobs(
        tmp_path, monkeypatch, "storage/recovery/protection/deploy_cvat_coordinated_backup.sh"
    )
    assert job["spec"]["suspend"] is True
    pod = pod_spec_of(job)
    assert "scripts" not in {volume["name"] for volume in pod["volumes"]}
    mounted = unpack_native_context(tmp_path, "alert-audit-backup") / "runtime"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from pathlib import Path; "
            "from storage.recovery.protection import cvat_coordinated_backup as m; "
            "assert Path(m.__file__).resolve().is_relative_to(Path.cwd())",
        ],
        cwd=mounted,
        env={**os.environ, "PYTHONPATH": str(mounted), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr
