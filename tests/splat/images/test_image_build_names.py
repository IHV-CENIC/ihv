"""Exercise configured Splat image and Job names through public build submission."""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys

import pytest
import yaml

from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).resolve().parents[3]
NAME_DEFAULTS = {
    "COLMAP_IMAGE_NAME": "colmap-runner",
    "TRAIN_BASE_IMAGE_NAME": "splat-trainer-base",
    "TRAIN_IMAGE_NAME": "splat-trainer",
    "COLMAP_JOB_PREFIX": "build-colmap",
    "TRAIN_BASE_JOB_PREFIX": "build-train-base",
    "TRAIN_JOB_PREFIX": "build-train",
}


def _submit(tmp_path, profile_values, overrides, *, run_id="20261017-123456"):
    """Capture public submissions without permitting a native cluster operation."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir(parents=True)
    capture = tmp_path / "capture"
    capture.mkdir()
    write_executable(
        fake_bin / "kubectl",
        f"#!{sys.executable}\n"
        "import os, pathlib, shutil, sys\n"
        "args = sys.argv[1:]\n"
        "with open(os.environ['BUILD_EVENTS'], 'a') as log:\n"
        "    log.write(' '.join(args) + '\\n')\n"
        "if args[2] == 'wait':\n"
        "    failure = os.environ.get('QUALIFY_BASE_FAILURE') == '1'\n"
        "    if '--for=condition=failed' in args and failure: print('failed:0')\n"
        "    if '--for=condition=complete' in args and not failure: print('complete:0')\n"
        "    raise SystemExit(0 if not failure else 1)\n"
        "if args[2] in {'logs', 'describe'}: raise SystemExit(0)\n"
        "if len(sys.argv) != 7 or sys.argv[1:5] != "
        "['-n', 'tenant-build', 'apply', '--validate=false']:\n"
        "    raise SystemExit('Unexpected Kubernetes call: ' + repr(sys.argv[1:]))\n"
        "target = pathlib.Path(os.environ['CAPTURE_DIRECTORY'])\n"
        "shutil.copyfile(sys.argv[-1], "
        "target / f'{len(list(target.glob(\"*.yaml\")))}.yaml')\n",
    )
    write_executable(
        fake_bin / "date",
        f'#!/bin/sh\n[ "$*" = "+%Y%m%d-%H%M%S" ] || exit 98\nprintf \'%s\\n\' {run_id}\n',
    )
    profile = tmp_path / "profile.yaml"
    profile.write_text(yaml.safe_dump({"env": profile_values}))
    env = os.environ.copy()
    for key in set(NAME_DEFAULTS) | {
        "BUILD_TRAIN_BASE",
        "BUILD_TRAIN_FINAL",
        "GIT_CLONE_SSH_SECRET_NAME",
        "S3_CONTEXT_BUCKET",
        "S3_CONTEXT_KEY",
        "COLMAP_S3_CONTEXT_KEY",
        "IMAGE_TAR_PVC_NAME",
    }:
        env.pop(key, None)
    env.update(
        PATH=f"{fake_bin}:{env['PATH']}",
        PYTHON_BIN=sys.executable,
        CAPTURE_DIRECTORY=str(capture),
        BUILD_EVENTS=str(tmp_path / "events.log"),
        PERSIST_FAILURE_LOGS="0",
        SPLAT_IMAGE_BUILD_CONFIG_PATH=str(profile),
        K8S_NAMESPACE="tenant-build",
        REGISTRY_REPO="registry.example/tenant",
        BUILD_CONTEXT_SOURCE="git",
        GIT_CLONE_SECRET_NAME="tenant-git",
        BUILD_COLMAP="1",
        BUILD_TRAIN="1",
        WAIT_FOR_COMPLETION="0",
        KUBECTL_VALIDATE="false",
        TAG="release",
    )
    env.update(overrides)
    proc = subprocess.run(
        ["bash", str(ROOT / "splat/images/build_images_in_k8s.sh")],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return proc, capture


@pytest.mark.parametrize("tenant", [None, "alpha", "beta"])
@pytest.mark.parametrize("override_env", [False, True])
def test_splat_image_names_follow_profile_and_exported_overrides(
    tmp_path, tenant, override_env
):
    """Keep all three stages and their base-image links in the selected naming scope."""
    values = NAME_DEFAULTS.copy()
    if tenant:
        values = {key: f"{tenant}-{value}" for key, value in values.items()}
    profile_values = values.copy() if tenant else {}
    overrides = {}
    if override_env:
        values = {key: f"override-{value}" for key, value in values.items()}
        overrides = values.copy()
    proc, capture = _submit(tmp_path, profile_values, overrides)
    assert proc.returncode == 0, proc.stderr
    assert len(list(capture.glob("*.yaml"))) == 3
    destinations = []
    for index, stage in enumerate(["COLMAP", "TRAIN_BASE", "TRAIN"]):
        manifest = yaml.safe_load((capture / f"{index}.yaml").read_text())
        name = f"{values[stage + '_JOB_PREFIX']}-20261017-123456"
        assert manifest["metadata"]["name"] == name
        destination = f"registry.example/tenant/{values[stage + '_IMAGE_NAME']}:release"
        destinations.append(destination)
        spec = pod_spec_of(manifest)
        builder = next(c for c in spec["initContainers"] if c["name"] == "kaniko-build")
        assert f"--destination={destination}" in builder["args"]
        if stage == "TRAIN":
            assert f"--build-arg=BASE_TRAIN_IMAGE={destinations[1]}" in builder["args"]
        publisher = next(c for c in spec["containers"] if c["name"] == "image-publish")
        publisher_env = {v["name"]: v.get("value") for v in publisher["env"]}
        prepare = next(c for c in spec["initContainers"] if c["name"] == "prepare-image-tar")
        assert f"/image-tar/{name}/image.tar" in prepare["args"][0]
        assert publisher_env["IMAGE_ARCHIVE_REFERENCE"] == destination
        assert publisher_env["DESTINATION_IMAGE"] == destination
        assert f"export {stage}_IMAGE={destination}" in proc.stdout


@pytest.mark.parametrize(
    "left,right", [("COLMAP", "TRAIN_BASE"), ("COLMAP", "TRAIN"), ("TRAIN_BASE", "TRAIN")]
)
def test_splat_duplicate_enabled_job_names_fail_before_submission(tmp_path, left, right):
    """Reject colliding enabled Job names before any manifest reaches Kubernetes."""
    values = {left + "_JOB_PREFIX": "Shared_Build", right + "_JOB_PREFIX": "shared-build"}
    proc, capture = _submit(tmp_path, values, {})
    assert proc.returncode == 2, proc.stderr
    assert "Enabled image build Job names must be distinct." in proc.stderr
    assert not list(capture.glob("*.yaml"))


def test_splat_disabled_job_name_does_not_block_active_stages(tmp_path):
    """Keep stage selection authoritative when an inactive name matches an active name."""
    values = {"COLMAP_JOB_PREFIX": "shared-build", "TRAIN_BASE_JOB_PREFIX": "shared-build"}
    proc, capture = _submit(tmp_path, values, {"BUILD_TRAIN_BASE": "0"})
    assert proc.returncode == 0, proc.stderr
    assert len(list(capture.glob("*.yaml"))) == 2
    names = [
        yaml.safe_load((capture / f"{index}.yaml").read_text())["metadata"]["name"]
        for index in range(2)
    ]
    assert names == ["shared-build-20261017-123456", "build-train-20261017-123456"]


def test_splat_long_prefixes_preserve_distinct_stage_and_run_identities(tmp_path):
    """Retain complete run identity when long configured prefixes need normalization."""
    values = {
        stage + "_JOB_PREFIX": stage.lower() + "-" + "x" * 80
        for stage in ["COLMAP", "TRAIN_BASE", "TRAIN"]
    }
    runs = []
    for run_id in ["20261017-123456", "20261018-123456"]:
        proc, capture = _submit(tmp_path / run_id, values, {}, run_id=run_id)
        assert proc.returncode == 0, proc.stderr
        assert len(list(capture.glob("*.yaml"))) == 3
        names = [
            yaml.safe_load((capture / f"{index}.yaml").read_text())["metadata"]["name"]
            for index in range(3)
        ]
        assert len(set(names)) == 3
        assert all(len(name) <= 63 and name.endswith("-123456") for name in names)
        assert all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", name) for name in names)
        runs.append(set(names))
    assert runs[0].isdisjoint(runs[1])


def test_async_image_build_waits_for_base_before_final_layer(tmp_path):
    """Prevent final-layer publication from racing its required base image."""
    proc, capture = _submit(tmp_path, {}, {})
    assert proc.returncode == 0, proc.stderr
    events = (tmp_path / "events.log").read_text().splitlines()
    apply_indices = [i for i, event in enumerate(events) if " apply " in event]
    base_wait = next(
        i for i, event in enumerate(events) if "--for=condition=complete" in event
    )
    assert len(apply_indices) == 3
    assert apply_indices[1] < base_wait < apply_indices[2]
    assert len(list(capture.glob("*.yaml"))) == 3


def test_async_image_build_stops_when_base_fails(tmp_path):
    """Keep a failed base build from submitting a final image with a missing prerequisite."""
    proc, capture = _submit(tmp_path, {}, {"QUALIFY_BASE_FAILURE": "1"})
    assert proc.returncode != 0
    assert len(list(capture.glob("*.yaml"))) == 2
    assert "export TRAIN_IMAGE=" not in proc.stdout
