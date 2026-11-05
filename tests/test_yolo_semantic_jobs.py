"""Protect semantic stage manifests and controller submission without live clients."""

from __future__ import annotations

from copy import deepcopy
import importlib
import json
import subprocess
import sys

from kubernetes import config
import pytest


@pytest.fixture
def launcher(monkeypatch):
    """Load the launcher with local configuration discovery disabled."""
    monkeypatch.setenv("SEMANTIC_LAUNCHER_IMAGE", "test-launcher")
    monkeypatch.setattr(config, "load_kube_config", lambda: None)
    monkeypatch.setattr(config, "load_incluster_config", lambda: None)
    return importlib.import_module("yolo.semantic_launcher.controller")


@pytest.fixture
def run_spec():
    """Return a fresh persisted specification with pinned input identities."""
    return {
        "id": "a" * 20,
        "streams": [0, 1],
        "source": {"key": "IHV/SORTED/clip.mp4"},
        "launcher_image": "launcher@sha256:pinned",
        "gpu_image": "gpu@sha256:pinned",
        "model_etag": '"model"',
        "runtime_etag": '"runtime"',
    }


@pytest.mark.parametrize("stage", ["prepare", "gpu", "dirt", "import"])
def test_reconcile_submits_the_eligible_stage(launcher, run_spec, stage, monkeypatch):
    """Preserve stage ordering, pinned images, and original worker specification."""
    stages = ("prepare", "gpu", "dirt", "import")
    controls = {
        "attempts": dict.fromkeys(stages, 3),
        "paused": False,
        "parallelism": 2,
    }
    captured = []
    monkeypatch.setattr(launcher, "load_run", lambda _: (deepcopy(run_spec), controls, None))
    monkeypatch.setattr(launcher, "result_manifest", lambda _: None)
    monkeypatch.setattr(
        launcher,
        "run_manifest",
        lambda _: None if stage == "prepare" else {"streams": [{"segments": [{}] * 9}] * 2},
    )
    monkeypatch.setattr(
        launcher,
        "_durable_stage_state",
        lambda _, current, __: {
            "state": "complete" if stages.index(current) < stages.index(stage) else "queued"
        },
    )
    monkeypatch.setattr(launcher.kube, "create_job", captured.append)
    launcher.reconcile(run_spec["id"])
    assert len(captured) == 1
    job = captured[0]
    assert job["metadata"]["name"] == f"semantic-{stage}-{run_spec['id']}-a3"
    container = job["spec"]["template"]["spec"]["containers"][0]
    assert container["image"] == run_spec["gpu_image" if stage == "gpu" else "launcher_image"]
    env = {entry["name"]: entry.get("value") for entry in container["env"]}
    if stage != "gpu":
        assert env["RUN_SPEC_JSON"] == json.dumps(run_spec)
    else:
        assert json.loads(env["SHARDS_JSON"]) == [
            {"stream": stream, "start": start, "end": end, "count": 9}
            for stream in (0, 1)
            for start, end in ((0, 4), (4, 8), (8, 9))
        ]
        assert job["spec"]["completions"] == 6
        assert job["spec"]["parallelism"] == 2
        assert container["resources"]["requests"] == container["resources"]["limits"]


def test_dirt_command_selects_each_indexed_coordinate(launcher, run_spec):
    """Execute the coordinate selector and parse the generated shell command."""
    job = launcher.jobs.dirt_job("dirt", run_spec, [2, 1])
    container = job["spec"]["template"]["spec"]["containers"][0]
    env = {entry["name"]: entry.get("value") for entry in container["env"]}
    assert env["SEGMENT_COORDS_JSON"] == '["0:0", "0:1", "1:0"]'
    command = container["command"][2]
    subprocess.run(["sh", "-n"], input=command, text=True, check=True)
    selector = command.split("python -c '", 1)[1].split("')", 1)[0]
    for index, expected in enumerate(("0:0", "0:1", "1:0")):
        result = subprocess.run(
            [sys.executable, "-c", selector],
            env={
                "SEGMENT_COORDS_JSON": env["SEGMENT_COORDS_JSON"],
                "JOB_COMPLETION_INDEX": str(index),
            },
            text=True,
            capture_output=True,
            check=True,
        )
        assert result.stdout == expected + "\n"


def test_manifests_do_not_share_mutable_values(launcher, run_spec):
    """Keep repeated manifest builds independent of caller and output mutation."""
    original = deepcopy(run_spec)
    first = launcher.jobs.import_job("import", run_spec, "selected-run")
    second = launcher.jobs.import_job("import", run_spec, "selected-run")
    first["spec"]["template"]["spec"]["containers"][0]["env"].clear()
    assert second["spec"]["template"]["spec"]["containers"][0]["env"]
    assert run_spec == original
    assert second["spec"]["template"]["spec"]["volumes"] == [
        {"name": "labels", "configMap": {"name": "semantic-profile-selected-run"}}
    ]


@pytest.mark.parametrize("state,paused", [("failed", False), ("queued", True)])
def test_gpu_hold_does_not_submit_work(launcher, run_spec, monkeypatch, state, paused):
    """Retain failed-attempt and pause holds before GPU Job submission."""
    monkeypatch.setattr(
        launcher,
        "load_run",
        lambda _: (run_spec, {"attempts": {"gpu": 1}, "paused": paused}, None),
    )
    monkeypatch.setattr(launcher, "result_manifest", lambda _: None)
    monkeypatch.setattr(
        launcher, "run_manifest", lambda _: {"streams": [{"segments": [{}]}] * 2}
    )
    monkeypatch.setattr(launcher, "_durable_stage_state", lambda *args: {"state": state})
    monkeypatch.setattr(
        launcher.kube, "create_job", lambda _: pytest.fail("held GPU stage submitted")
    )
    launcher.reconcile(run_spec["id"])


def test_inspection_uses_the_current_image_and_scratch_claim(launcher, monkeypatch):
    """Submit inspection work while keeping source identity and current image."""
    captured = []
    monkeypatch.setattr(launcher, "inspection_manifest", lambda _: None)
    monkeypatch.setattr(launcher.kube, "job_state", lambda _: {"state": "queued"})
    monkeypatch.setattr(launcher.kube, "create_job", captured.append)
    identity = {"key": "IHV/SORTED/é.mp4", "etag": '"source"', "bytes": 42}
    launcher.create_inspection(identity, "inspection")
    pod = captured[0]["spec"]["template"]["spec"]
    env = {entry["name"]: entry.get("value") for entry in pod["containers"][0]["env"]}
    assert env["SOURCE_IDENTITY_JSON"] == json.dumps(identity)
    assert pod["containers"][0]["image"] == launcher.jobs.IMAGE
    assert pod["volumes"] == [
        {"name": "scratch", "persistentVolumeClaim": {"claimName": "map-direct-odm-scratch"}}
    ]
