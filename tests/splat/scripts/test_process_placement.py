"""Keep observed GPU allocation faults scoped away from CPU scene stages."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).parents[3]
REGISTRY = json.loads((ROOT / "k8s/config/cluster-node-exclusions.json").read_text())
# A node that the registry holds only from Splat GPU work serves as the faulty example. A node
# of a class that dagster-runs avoids is off CPU stages too.
FAULTY = next(
    rule["hostname"]
    for rule in REGISTRY["process_policies"]["video-splat-gpu"]["exclusions"]
    if rule["hostname"] not in REGISTRY["profiles"]["dagster-runs"]
)


@pytest.mark.parametrize("declared_gpus", [None, "0", "2"])
@pytest.mark.parametrize(
    ("stage", "gpus"), [("colmap", 1), ("colmap", 0), ("train", 1), ("train", 0), ("build", 0)]
)
def test_scene_placement_keeps_gpu_faults_out_of_cpu_and_build_policies(
    stage, gpus, declared_gpus
):
    """Exclude GPU-fault nodes only from Jobs that request a GPU, not CPU or build Jobs."""
    payload = {
        "kind": "Job",
        "spec": {
            "template": {
                "spec": {
                    "containers": [{"resources": {"requests": {"nvidia.com/gpu": str(gpus)}}}]
                }
            }
        },
    }
    env = {**os.environ, "PYTHON_BIN": sys.executable}
    for prefix in ["COLMAP", "TRAIN", "BUILD"]:
        env[prefix + "_ELIGIBLE_NODES"] = FAULTY + ",healthy.example"
        env[prefix + "_AVOID_NODES"] = ""
        env.pop(prefix + "_GPU_COUNT", None)
        if declared_gpus is not None:
            env[prefix + "_GPU_COUNT"] = declared_gpus
    result = subprocess.run(
        [
            "/bin/bash",
            "-c",
            'set -euo pipefail; source "$1"; constrain_scene_job_nodes "$2"',
            "policy",
            str(ROOT / "splat/scripts/scene_node_policy.sh"),
            stage,
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    pod = pod_spec_of(yaml.safe_load(result.stdout))
    terms = pod["affinity"]["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][
        "nodeSelectorTerms"
    ]
    for term in terms:
        pool = next(
            rule["values"] for rule in term["matchExpressions"] if rule["operator"] == "In"
        )
        assert (FAULTY in pool) == (gpus == 0)


@pytest.mark.parametrize(
    ("stage", "expected"),
    [
        ("colmap", ["--gpu-process", "video-splat-gpu", "--phase", "colmap"]),
        ("train", ["--gpu-process", "video-splat-gpu", "--phase", "train"]),
        ("build", []),
    ],
)
def test_scene_stage_selects_its_process_phase(tmp_path, stage, expected):
    """Each GPU scene stage names its own phase, so one phase's limit spares the other."""
    assert _policy_args(tmp_path, stage, {}) == expected


def _policy_args(tmp_path, stage, extra_env):
    """Return the process arguments that the scene policy passes after its host pools."""
    log = tmp_path / "args.json"
    stub = tmp_path / "python"
    write_executable(
        stub,
        "#!/bin/sh\n"
        f'"{sys.executable}" -c "import json, sys; '
        f"json.dump(sys.argv[1:], open('{log}', 'w'))\" \"$@\"\n",
    )
    env = {**os.environ, "PYTHON_BIN": str(stub)}
    env.pop("TRAIN_GPU_MEMORY_MIB", None)
    env.update(extra_env)
    subprocess.run(
        [
            "/bin/bash",
            "-c",
            'set -euo pipefail; source "$1"; constrain_scene_job_nodes "$2"',
            "policy",
            str(ROOT / "splat/scripts/scene_node_policy.sh"),
            stage,
        ],
        input="{}",
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    args = json.loads(log.read_text())
    assert "--phase" not in args or "--gpu-process" in args
    return args[args.index("--avoid-nodes") + 2 :]


@pytest.mark.parametrize(
    ("stage", "need", "expected"),
    [
        ("train", "12000", ["--gpu-memory-mib", "12000"]),
        ("train", "", []),
        ("colmap", "12000", []),
        ("build", "12000", []),
    ],
)
def test_scene_train_stage_passes_its_gpu_memory_need(tmp_path, stage, need, expected):
    """Only the train stage turns TRAIN_GPU_MEMORY_MIB into a GPU memory need."""
    args = _policy_args(tmp_path, stage, {"TRAIN_GPU_MEMORY_MIB": need})
    process = (
        ["--gpu-process", "video-splat-gpu", "--phase", stage] if stage != "build" else []
    )
    assert args == process + expected


@pytest.mark.parametrize(
    ("profile", "need"),
    [
        ("scene.yaml", "12000"),
        ("scenes/h4-20260107.yaml", "12000"),
        ("scenes/h4-20260107-multisource.yaml", "12000"),
        ("scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml", "12000"),
        ("scenes/p-2026-07-24-mini-cross-grid.yaml", "12000"),
        ("scenes/example-scene.yaml", "12000"),
    ],
)
def test_scene_profiles_resolve_a_train_gpu_memory_need(profile, need):
    """Each profile sets or inherits its need, 12,000 MiB from the v7 peak of 8,941 MiB."""
    env = {**os.environ, "PYTHON_BIN": sys.executable}
    env.pop("TRAIN_GPU_MEMORY_MIB", None)
    env["SCENE_CONFIG_PATH"] = str(ROOT / "splat/configs" / profile)
    result = subprocess.run(
        [
            "/bin/bash",
            "-c",
            'source "$1"; printf %s "$TRAIN_GPU_MEMORY_MIB"',
            "env",
            str(ROOT / "splat/scripts/scene_env.sh"),
        ],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    assert result.stdout == need
