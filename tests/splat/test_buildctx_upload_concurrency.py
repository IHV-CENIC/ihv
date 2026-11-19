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
        + """import base64, json, os, sys, time
from pathlib import Path
import yaml
args = sys.argv[1:]
state = Path(os.environ['STATE'])
with (state / ('calls-' + str(os.getpid()))).open('w') as log:
    json.dump(args, log)
args = args[2:]
if args[:2] == ['create', 'configmap']:
    source = next(a.split('=', 1)[1] for a in args if a.startswith('--from-file='))
    key, filename = source.split('=', 1)
    obj = {'apiVersion': 'v1', 'kind': 'ConfigMap', 'metadata': {'name': args[2]},
           'binaryData': {key: base64.b64encode(Path(filename).read_bytes()).decode()}}
    if '--dry-run=client' in args:
        print(yaml.safe_dump(obj))
        sys.exit(0)
elif args[0] in ('create', 'apply'):
    filename = args[args.index('-f') + 1]
    obj = yaml.safe_load(sys.stdin.read() if filename == '-' else Path(filename).read_text())
elif args[0] == 'delete':
    assert args[1] == 'configmap'
    (state / ('ConfigMap-' + args[2])).unlink(missing_ok=True)
    sys.exit(0)
elif args[0] == 'wait':
    (state / ('waiting-' + os.environ['RUN'])).touch()
    end = time.monotonic() + 5
    while len(list(state.glob('waiting-*'))) < int(os.environ.get('CONCURRENT', '1')):
        if time.monotonic() > end:
            sys.exit(8)
        time.sleep(.01)
    job = json.loads((state / ('Job-' + args[-1].split('/')[-1])).read_text())
    name = job['spec']['template']['spec']['volumes'][0]['configMap']['name']
    cm = json.loads((state / ('ConfigMap-' + name)).read_text())
    actual = base64.b64decode(next(iter(cm['binaryData'].values())))
    if actual != Path(os.environ['ARCHIVE_PATH']).read_bytes():
        sys.exit(9)
    sys.exit(0)
elif args[0] == 'logs':
    print('upload complete')
    sys.exit(0)
else:
    raise SystemExit('unsupported kubectl command')
path = state / (obj['kind'] + '-' + obj['metadata']['name'])
try:
    with path.open('w' if args[0] == 'apply' else 'x') as output:
        json.dump(obj, output)
except FileExistsError:
    raise SystemExit('AlreadyExists')
""",
    )
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("BUILD_CONTEXT_") and key not in ("JOB_NAME", "CONFIGMAP_NAME")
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
    """Retain old resources and isolate different archives and repeated archives."""
    command, env, state = uploader
    prior = b'{"retained": true}'
    for kind, name in (("Job", "upload-buildctx"), ("ConfigMap", "buildctx-latest")):
        (state / f"{kind}-{name}").write_bytes(prior)
    processes = []
    for index in range(4):
        archive = tmp_path / f"archive-{index}.tgz"
        archive.write_bytes(b"first archive\x00" if index < 2 else b"second archive\xff")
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
    jobs = [json.loads(p.read_text()) for p in state.glob("Job-*") if p.read_bytes() != prior]
    assert len(jobs) == 4
    names = [
        job["spec"]["template"]["spec"]["volumes"][0]["configMap"]["name"] for job in jobs
    ]
    assert len(set(names)) == 4
    assert all(not (state / f"ConfigMap-{name}").exists() for name in names)
    for kind, name in (("Job", "upload-buildctx"), ("ConfigMap", "buildctx-latest")):
        assert (state / f"{kind}-{name}").read_bytes() == prior
    calls = [json.loads(p.read_text()) for p in state.glob("calls-*")]
    assert sorted(call[4] for call in calls if call[2:4] == ["delete", "configmap"]) == sorted(
        names
    )
    assert not any("apply" in call for call in calls)


@pytest.mark.parametrize("conflict", ["ConfigMap", "Job"])
@pytest.mark.parametrize("legacy", [False, True])
def test_custom_name_conflict_preserves_existing_resource(
    uploader: tuple[list[str], dict[str, str], Path],
    tmp_path: Path,
    conflict: str,
    legacy: bool,
) -> None:
    """Reject a conflicting caller-selected name without replacing it or waiting."""
    command, env, state = uploader
    archive = tmp_path / "archive.tgz"
    archive.write_bytes(b"new context")
    prior = b'{"retained": true}'
    existing = state / f"{conflict}-chosen"
    existing.write_bytes(prior)
    names = (
        {"JOB_NAME": "chosen", "CONFIGMAP_NAME": "chosen"}
        if legacy
        else {"BUILD_CONTEXT_JOB_NAME": "chosen", "BUILD_CONTEXT_CONFIGMAP_NAME": "chosen"}
    )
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
    assert not list(state.glob("waiting-*"))
