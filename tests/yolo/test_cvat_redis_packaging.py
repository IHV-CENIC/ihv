"""Load the CVAT programs from their native image and ConfigMap file layouts."""

import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile


from dev.images.image_push_pipeline import IMAGES, prepare
from tests.support.cvat_backup_packaging_support import project_backup_code, render_backup_code

ROOT = Path(__file__).resolve().parents[2]


def test_operations_context_loads_the_flat_autoscaler_entrypoint(tmp_path, monkeypatch):
    """Import the image's program with only its declared files and module search path."""
    commands = tmp_path / "bin"
    commands.mkdir()
    kubectl = commands / "kubectl"
    kubectl.write_text("#!/bin/sh\nexit 99\n")
    kubectl.chmod(0o755)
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


def test_recovery_configmap_contains_its_complete_import_closure(tmp_path, monkeypatch):
    """Render through a fake kubectl and load only files projected by the CronJob."""
    configmap, job = render_backup_code(
        tmp_path, monkeypatch, "storage/recovery/deploy_cvat_coordinated_backup.sh"
    )
    assert configmap["immutable"] is True
    assert job["spec"]["suspend"] is True
    pod = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    projection = next(
        volume["configMap"] for volume in pod["volumes"] if volume["name"] == "scripts"
    )
    assert projection["name"] == configmap["metadata"]["name"]
    mounted = tmp_path / "mounted"
    project_backup_code(configmap, projection, mounted)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from pathlib import Path; "
            "from storage.recovery import cvat_coordinated_backup as m; "
            "assert Path(m.__file__).resolve().is_relative_to(Path.cwd())",
        ],
        cwd=mounted,
        env={**os.environ, "PYTHONPATH": str(mounted), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr
