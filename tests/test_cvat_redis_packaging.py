"""Load the CVAT programs from their native image and ConfigMap file layouts."""

import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile

import yaml

from dev.image_push_pipeline import IMAGES, prepare

ROOT = Path(__file__).resolve().parents[1]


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
    commands = tmp_path / "bin"
    commands.mkdir()
    record = tmp_path / "applied.jsonl"
    kubectl = commands / "kubectl"
    kubectl.write_text(
        f"#!{sys.executable}\n"
        "import json,os,sys\nfrom pathlib import Path\n"
        "args=sys.argv[1:]\n"
        "if 'create' in args:\n"
        " data={}\n"
        " for arg in args:\n"
        "  if arg.startswith('--from-file='):\n"
        "   path=Path(arg.split('=',1)[1]); data[path.name]=path.read_text()\n"
        " name=args[args.index('configmap')+1]\n"
        " print(json.dumps({'metadata':{'name':name},'data':data}))\n"
        "else:\n"
        " with Path(os.environ['APPLY_RECORD']).open('a') as stream:\n"
        "  stream.write(json.dumps(sys.stdin.read())+'\\n')\n"
    )
    kubectl.chmod(0o755)
    monkeypatch.setenv("PATH", str(commands) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("APPLY_RECORD", str(record))
    result = subprocess.run(
        ["bash", str(ROOT / "storage/recovery/deploy_cvat_coordinated_backup.sh")],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr
    applied = [yaml.safe_load(json.loads(line)) for line in record.read_text().splitlines()]
    configmap, job = applied
    assert configmap["immutable"] is True
    assert job["spec"]["suspend"] is True
    pod = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    projection = next(
        volume["configMap"] for volume in pod["volumes"] if volume["name"] == "scripts"
    )
    assert projection["name"] == configmap["metadata"]["name"]
    mounted = tmp_path / "mounted"
    for item in projection["items"]:
        destination = mounted / item["path"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(configmap["data"][item["key"]])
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
