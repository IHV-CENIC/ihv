"""Exercise archive isolation and conflicts across concurrent uploader processes."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tests.support.shell_script_test_support import copy_executable, write_executable


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def uploader(tmp_path: Path) -> tuple[list[str], dict[str, str], Path]:
    """Stage the real uploader with a create-only file-backed Kubernetes boundary."""
    for name in (
        "upload_buildctx_from_archive.sh",
        "kubectl_runtime.sh",
        "manifest_rendering.sh",
        "kubernetes_manifest_jobs.sh",
        "load_yaml_env.sh",
    ):
        copy_executable(ROOT / "splat/scripts" / name, tmp_path / "splat/scripts" / name)
    copy_executable(
        ROOT / "k8s/runtime/k8s_secret_values.sh",
        tmp_path / "k8s/runtime/k8s_secret_values.sh",
    )
    for name in (
        "configs/build_context.yaml",
        "configs/build_context_archive.yaml",
        "k8s/jobs/upload-buildctx.job.yaml",
    ):
        target = tmp_path / "splat" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / "splat" / name).read_bytes())
    state = tmp_path / "state"
    state.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    write_executable(
        bin_dir / "kubectl",
        f"#!{sys.executable}\n"
        + """import hashlib, json, os, sys, time
from pathlib import Path
import yaml
args = sys.argv[1:]
state = Path(os.environ['STATE'])
with (state / ('calls-' + str(os.getpid()))).open('w') as log:
    json.dump(args, log)
args = args[2:]
if args[0] == 'create':
    obj = yaml.safe_load(sys.stdin.read())
    path = state / (obj['kind'] + '-' + obj['metadata']['name'])
    try:
        with path.open('x') as output:
            json.dump(obj, output)
    except FileExistsError:
        raise SystemExit('AlreadyExists')
elif args[0] == 'wait' and 'ready' in args[1]:
    (state / ('waiting-' + os.environ['RUN'])).touch()
    end = time.monotonic() + 5
    while len(list(state.glob('waiting-*'))) < int(os.environ.get('CONCURRENT', '1')):
        if time.monotonic() > end:
            sys.exit(8)
        time.sleep(.01)
elif args[0] == 'attach':
    assert args[1] == '-i' and args[3:] == ['-c', 'upload'], args
    name = args[2].split('/')[-1]
    job = json.loads((state / ('Job-' + name)).read_text())
    (container,) = job['spec']['template']['spec']['containers']
    env = {item['name']: item['value'] for item in container['env']}
    data = sys.stdin.buffer.read()
    if hashlib.sha256(data).hexdigest() != env['BUILD_CONTEXT_SHA256']:
        sys.exit(9)
    (state / ('Attached-' + name)).write_bytes(data)
elif args[0] == 'wait':
    if not (state / ('Attached-' + args[-1].split('/')[-1])).exists():
        sys.exit(10)
elif args[0] == 'logs':
    print('upload complete')
else:
    raise SystemExit('unsupported kubectl command')
""",
    )
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("BUILD_CONTEXT_") and key != "JOB_NAME"
    }
    env.update(
        PATH=f"{bin_dir}:{env['PATH']}",
        PYTHON_BIN=sys.executable,
        BUILD_CONTEXT_UPLOAD_MODE="k8s",
        STATE=str(state),
        RUN="single",
    )
    return (
        ["bash", str(tmp_path / "splat/scripts/upload_buildctx_from_archive.sh")],
        env,
        state,
    )


def test_default_uploads_keep_each_archive_during_overlap(
    uploader: tuple[list[str], dict[str, str], Path], tmp_path: Path
) -> None:
    """Retain an old Job and stream each overlapping archive to its own new Job."""
    command, env, state = uploader
    prior = b'{"retained": true}'
    (state / "Job-upload-buildctx").write_bytes(prior)
    archives = []
    processes = []
    for index in range(4):
        archive = tmp_path / f"archive-{index}.tgz"
        archive.write_bytes(b"first archive\x00" if index < 2 else b"second archive\xff")
        archives.append(archive)
        processes.append(
            subprocess.Popen(
                command,
                env=env | {"ARCHIVE_PATH": str(archive), "RUN": str(index), "CONCURRENT": "4"},
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
        )
    results = [(p.communicate(timeout=15), p.returncode) for p in processes]
    assert all(code == 0 for _, code in results), results
    jobs = [p for p in state.glob("Job-*") if p.read_bytes() != prior]
    assert len(jobs) == 4
    assert (state / "Job-upload-buildctx").read_bytes() == prior
    received = sorted(p.read_bytes() for p in state.glob("Attached-*"))
    assert received == sorted(archive.read_bytes() for archive in archives)
    calls = [json.loads(p.read_text()) for p in state.glob("calls-*")]
    assert not any("configmap" in call or "apply" in call for call in calls)


@pytest.mark.parametrize("legacy", [False, True])
def test_custom_name_conflict_preserves_existing_resource(
    uploader: tuple[list[str], dict[str, str], Path],
    tmp_path: Path,
    legacy: bool,
) -> None:
    """Reject a conflicting caller-selected Job name without replacing it or attaching."""
    command, env, state = uploader
    archive = tmp_path / "archive.tgz"
    archive.write_bytes(b"new context")
    prior = b'{"retained": true}'
    existing = state / "Job-chosen"
    existing.write_bytes(prior)
    names = {"JOB_NAME": "chosen"} if legacy else {"BUILD_CONTEXT_JOB_NAME": "chosen"}
    proc = subprocess.run(
        command,
        env=env | names | {"ARCHIVE_PATH": str(archive)},
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode != 0
    assert "AlreadyExists" in proc.stderr
    assert existing.read_bytes() == prior
    assert not list(state.glob("waiting-*")) and not list(state.glob("Attached-*"))
