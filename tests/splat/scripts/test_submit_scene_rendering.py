"""Regression tests for submit_scene.sh manifest rendering helpers."""

from __future__ import annotations

import os
import textwrap
from pathlib import Path

import pytest
import yaml

from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import run_shell, write_executable


REPO_ROOT = Path(__file__).resolve().parents[3]
SUBMIT_SCENE = REPO_ROOT / "splat" / "scripts" / "submit_scene.sh"
COLMAP_TEMPLATE = REPO_ROOT / "splat" / "k8s" / "jobs" / "colmap-sfm.job.yaml"
TRAIN_TEMPLATE = REPO_ROOT / "splat" / "k8s" / "jobs" / "train-3dgs.job.yaml"
RUNNER_TEMPLATE = REPO_ROOT / "splat" / "k8s" / "jobs" / "scene-runner.job.yaml"


def render_submit_scene_templates(
    tmp_path: Path,
    placement: dict[str, str] | None = None,
) -> tuple[str, str, str]:
    """Render local and server submit_scene templates through the live shell helpers."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(fake_bin / "kubectl", "#!/bin/bash\nexit 0\n")

    serviceaccount_dir = tmp_path / "serviceaccount"
    serviceaccount_dir.mkdir()
    (serviceaccount_dir / "namespace").write_text("demo-ns\n", encoding="utf-8")

    scene_config = tmp_path / "scene.yaml"
    scene_config.write_text("env: {}\n", encoding="utf-8")
    storage_config = tmp_path / "storage.yaml"
    storage_config.write_text("{}\n", encoding="utf-8")

    train_output = tmp_path / "train.yaml"
    colmap_output = tmp_path / "colmap.yaml"
    runner_output = tmp_path / "runner.yaml"
    prefix_file = REPO_ROOT / "splat" / "scripts" / f".submit_scene_prefix_{tmp_path.name}.sh"

    command = textwrap.dedent(
        f"""
        set -euo pipefail
        trap 'rm -f "{prefix_file}"' EXIT
        sed '/^tmpdir=/,$d' "{SUBMIT_SCENE}" >"{prefix_file}"
        source "{prefix_file}"
        render_scene_manifest_for_mode local "{TRAIN_TEMPLATE}" >"{train_output}"
        render_scene_manifest_for_mode local "{COLMAP_TEMPLATE}" >"{colmap_output}"
        tmpdir="{tmp_path}"
        stage_submit_scene_manifests_for_mode server
        """
    ).strip()

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "KUBERNETES_SERVICEACCOUNT_DIR": str(serviceaccount_dir),
            "SCENE_CONFIG_PATH": str(scene_config),
            "STORAGE_CONFIG_PATH": str(storage_config),
            "K8S_NAMESPACE": "demo-ns",
            "PVC_NAME": "demo-pvc",
            "SCENE_ID": "demo-scene",
            "RUN_ID": "run-42",
            "S3_BUCKET": "demo-bucket",
            "S3_PREFIX_IN": "inputs/source/",
            "S3_PREFIX_OUT": "outputs/demo-scene/run-42/",
            "S3_SECRET_NAME": "s3-secret",
            "COLMAP_IMAGE": "ghcr.io/example/colmap:latest",
            "TRAIN_IMAGE": "ghcr.io/example/train:latest",
            "COLMAP_PRESET": "sequential",
            "COLMAP_MATCHING": "exhaustive",
            "S3_SYNC_INCLUDE": "*.JPG&keep|*.png",
            "S3_SYNC_EXCLUDE": "*.SRT|*.log&",
            "IMAGE_PULL_SECRET_NAME": "registry-creds",
            "TRAIN_UPLOAD_S3": "0",
            "NS_PROCESS_ARGS": "--downscale alpha&beta|gamma",
            "NS_TRAIN_ARGS": "--pipeline foo&bar|baz",
            "KUBECTL_IMAGE": "bitnami/kubectl:1.31.0",
        }
    )

    env.update(placement or {})
    proc = run_shell(command, env, cwd=REPO_ROOT)

    assert proc.returncode == 0, proc.stderr
    assert train_output.exists(), f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert colmap_output.exists(), f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert runner_output.exists(), f"stdout={proc.stdout}\nstderr={proc.stderr}"
    return (
        train_output.read_text(encoding="utf-8"),
        colmap_output.read_text(encoding="utf-8"),
        runner_output.read_text(encoding="utf-8"),
    )


def test_submit_scene_rendering_keeps_local_and_server_placeholders_in_sync(
    tmp_path: Path,
) -> None:
    """Render both mode-specific template paths and preserve escaped placeholder values."""
    train_output, colmap_output, runner_output = render_submit_scene_templates(tmp_path)

    train = pod_spec_of(yaml.safe_load(train_output))
    colmap = pod_spec_of(yaml.safe_load(colmap_output))
    runner = pod_spec_of(yaml.safe_load(runner_output))
    assert train["containers"][0]["image"] == "ghcr.io/example/train:latest"
    assert train["imagePullSecrets"] == [{"name": "registry-creds"}]
    train_env = {item["name"]: item.get("value") for item in train["containers"][0]["env"]}
    colmap_env = {item["name"]: item.get("value") for item in colmap["containers"][0]["env"]}
    runner_env = {item["name"]: item.get("value") for item in runner["containers"][0]["env"]}
    assert train_env["UPLOAD_S3"] == "0"
    assert train_env["NS_PROCESS_ARGS"] == "--downscale alpha&beta|gamma"
    assert train_env["NS_TRAIN_ARGS"] == "--pipeline foo&bar|baz"
    assert colmap_env["S3_SYNC_INCLUDE"] == "*.JPG&keep|*.png"
    assert colmap_env["S3_SYNC_EXCLUDE"] == "*.SRT|*.log&"
    assert runner["containers"][0]["image"] == "bitnami/kubectl:1.31.0"
    assert runner_env["K8S_NAMESPACE"] == "demo-ns"
    assert not any("__" in output for output in (train_output, colmap_output, runner_output))


@pytest.mark.parametrize(
    ("namespace", "capture", "run_colmap", "run_train", "expected"),
    [
        ("ihv-cenic", "1", "1", "1", True),
        ("ihv-cenic", "0", "1", "1", False),
        ("ihv-cenic", "", "1", "1", False),
        ("ihv-cenic", "1", "0", "0", False),
        ("demo-ns", "1", "1", "1", False),
    ],
)
def test_delegated_archive_mount_is_scoped(
    tmp_path, namespace, capture, run_colmap, run_train, expected
):
    """Carry only the package and optional archive keys for monitored submissions."""
    _, _, runner_text = render_submit_scene_templates(
        tmp_path,
        placement={
            "K8S_NAMESPACE": namespace,
            "PERSIST_FAILURE_LOGS": capture,
            "RUN_COLMAP": run_colmap,
            "RUN_TRAIN": run_train,
        },
    )
    assert "__SUBMISSION_ARCHIVE_" not in runner_text
    spec = pod_spec_of(yaml.safe_load(runner_text))
    (runner,) = spec["containers"]
    environment = {item["name"]: item for item in runner["env"]}
    archive_keys = {
        "AWS_ACCESS_KEY_ID": "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY": "AWS_SECRET_ACCESS_KEY",
        "LOG_S3_ENDPOINT_URL": "S3_ENDPOINT_URL",
    }
    credentials = {
        item["name"]: item["valueFrom"]["secretKeyRef"]
        for item in runner["env"]
        if item["name"] in archive_keys
    }
    if expected:
        (installer,) = spec["initContainers"]
        assert installer["image"].startswith(
            "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:"
        )
        assert (
            "cp /opt/ihv-runtime/failure-logging.pyz /submission-archive/"
            in installer["args"][0]
        )
        assert spec["volumes"] == [{"name": "submission-archive", "emptyDir": {}}]
        assert runner["volumeMounts"] == [
            {
                "name": "submission-archive",
                "mountPath": "/submission-archive",
                "readOnly": True,
            }
        ]
        assert environment["SUBMISSION_ARCHIVE_ENABLED"]["value"] == "1"
        assert credentials == {
            name: {"name": "s3-secret", "key": key, "optional": True}
            for name, key in archive_keys.items()
        }
    else:
        assert "initContainers" not in spec and "volumes" not in spec
        assert "volumeMounts" not in runner and credentials == {}
        assert "SUBMISSION_ARCHIVE_ENABLED" not in environment


def test_scene_mapping_image_selection_reaches_worker(tmp_path: Path) -> None:
    """Preserve the optional selection path through public scene rendering."""
    selected = "/work/direction comparisons/parallel.txt"
    _, colmap_text, _ = render_submit_scene_templates(
        tmp_path, placement={"COLMAP_MAPPER_IMAGE_LIST": selected}
    )
    pod = pod_spec_of(yaml.safe_load(colmap_text))
    env = {item["name"]: item.get("value") for item in pod["containers"][0]["env"]}
    assert env["COLMAP_MAPPER_IMAGE_LIST"] == selected


def _host_pool(expressions: list[dict]) -> list[str]:
    """Return the eligible host pool, wherever capability rules place it."""
    return next(
        item["values"]
        for item in expressions
        if item["key"] == "kubernetes.io/hostname" and item["operator"] == "In"
    )


def _work_mount(pod: dict) -> dict:
    """Return the work volume mount of the first container."""
    mounts = pod["containers"][0]["volumeMounts"]
    return next(mount for mount in mounts if mount["name"] == "work")


def test_scene_jobs_mount_the_claim_root_by_default(tmp_path: Path) -> None:
    """An unset sub-path keeps the whole claim at the work directory."""
    train_text, colmap_text, _ = render_submit_scene_templates(tmp_path)
    for text in (train_text, colmap_text):
        assert _work_mount(pod_spec_of(yaml.safe_load(text))).get("subPath", "") == ""


def test_scene_jobs_mount_an_isolated_claim_folder(tmp_path: Path) -> None:
    """Both stages, local and delegated, mount only the selected claim folder."""
    import base64

    folder = "splat-scene/p-run-42"
    train_text, colmap_text, runner_text = render_submit_scene_templates(
        tmp_path, placement={"PVC_SUB_PATH": folder}
    )
    runner = pod_spec_of(yaml.safe_load(runner_text))["containers"][0]
    env = {item["name"]: item.get("value") for item in runner["env"]}
    embedded = [
        base64.b64decode(env[key]).decode("utf-8")
        for key in ("TRAIN_JOB_MANIFEST", "COLMAP_JOB_MANIFEST")
    ]
    for text in (train_text, colmap_text, *embedded):
        pod = pod_spec_of(yaml.safe_load(text))
        assert _work_mount(pod)["subPath"] == folder
        assert _work_mount(pod)["mountPath"] == "/work"


def test_scene_stage_pools_keep_shared_exclusions(tmp_path: Path) -> None:
    """Changing pools leaves independent selectors and mandatory exclusions in place."""
    from k8s.nodes.cluster_node_exclusions import MANIFEST, load_manifest

    train_text, colmap_text, _ = render_submit_scene_templates(
        tmp_path,
        placement={
            "TRAIN_ELIGIBLE_NODES": "new-trainer,another-trainer",
            "COLMAP_ELIGIBLE_NODES": "mapping-host",
            "TRAIN_AVOID_NODES": "temporary-failure",
            "TRAIN_NODE_SELECTOR": "topology.kubernetes.io/region=us-west",
        },
    )
    # The gsplat wheel has code for compute capability 7.0 to 9.0, and the COLMAP
    # binary has code for 7.5 to 9.0. The GPU family label marks 7.5 and newer.
    train_capability = {
        "key": "nvidia.com/gpu.compute.major",
        "operator": "In",
        "values": ["7", "8", "9"],
    }
    colmap_capability = {
        "key": "nvidia.com/gpu.family",
        "operator": "In",
        "values": ["turing", "ampere", "ada-lovelace", "hopper"],
    }
    # The default scene need of 12,000 MiB applies to the train stage only.
    train_memory = {"key": "nvidia.com/gpu.memory", "operator": "Gt", "values": ["11999"]}
    for text, pool, extra, selectors in [
        (
            train_text,
            ["another-trainer", "new-trainer"],
            {"temporary-failure"},
            [train_capability, train_memory],
        ),
        (colmap_text, ["mapping-host"], set(), [colmap_capability]),
    ]:
        pod = pod_spec_of(yaml.safe_load(text))
        expressions = pod["affinity"]["nodeAffinity"][
            "requiredDuringSchedulingIgnoredDuringExecution"
        ]["nodeSelectorTerms"][0]["matchExpressions"]
        assert expressions[0]["operator"] == "NotIn"
        assert (
            set(expressions[0]["values"])
            == set(load_manifest(MANIFEST)["profiles"]["dagster-runs"])
            | {
                rule["hostname"]
                for rule in load_manifest(MANIFEST)["process_policies"]["video-splat-gpu"][
                    "exclusions"
                ]
            }
            | extra
        )
        assert _host_pool(expressions) == pool
        assert [
            item for item in expressions if item["key"] != "kubernetes.io/hostname"
        ] == selectors
    assert (
        pod_spec_of(yaml.safe_load(train_text))["nodeSelector"][
            "topology.kubernetes.io/region"
        ]
        == "us-west"
    )


def test_server_embedded_jobs_retain_stage_pools(tmp_path: Path) -> None:
    """The delegated runner submits the same constrained workers as local mode."""
    import base64

    _, _, runner_text = render_submit_scene_templates(
        tmp_path,
        placement={
            "TRAIN_ELIGIBLE_NODES": "train-pool-host",
            "COLMAP_ELIGIBLE_NODES": "colmap-pool-host",
        },
    )
    runner = pod_spec_of(yaml.safe_load(runner_text))["containers"][0]
    env = {item["name"]: item.get("value") for item in runner["env"]}
    for key, host in [
        ("TRAIN_JOB_MANIFEST", "train-pool-host"),
        ("COLMAP_JOB_MANIFEST", "colmap-pool-host"),
    ]:
        job = yaml.safe_load(base64.b64decode(env[key]))
        expressions = pod_spec_of(job)["affinity"]["nodeAffinity"][
            "requiredDuringSchedulingIgnoredDuringExecution"
        ]["nodeSelectorTerms"][0]["matchExpressions"]
        assert _host_pool(expressions) == [host]
        assert expressions[0]["operator"] == "NotIn" and len(expressions[0]["values"]) > 1
