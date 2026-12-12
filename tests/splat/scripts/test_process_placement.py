"""Keep observed GPU allocation faults scoped away from CPU scene stages."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from tests.support.k8s_manifest_support import pod_spec_of

ROOT = Path(__file__).parents[3]
REGISTRY = json.loads((ROOT / "k8s/config/cluster-node-exclusions.json").read_text())
# Any node that the registry holds from Splat GPU work serves as the faulty example.
FAULTY = REGISTRY["process_policies"]["video-splat-gpu"]["exclusions"][0]["hostname"]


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
    log = tmp_path / "args.json"
    stub = tmp_path / "python"
    stub.write_text(
        "#!/bin/sh\n"
        f'"{sys.executable}" -c "import json, sys; '
        f"json.dump(sys.argv[1:], open('{log}', 'w'))\" \"$@\"\n"
    )
    stub.chmod(0o755)
    env = {**os.environ, "PYTHON_BIN": str(stub)}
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
    process_args = args[args.index("--avoid-nodes") + 2 :]
    assert process_args == expected
    assert "--phase" not in args or "--gpu-process" in args
