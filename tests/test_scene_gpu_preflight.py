"""Regression tests for the splat GPU preflight shell helpers."""

from __future__ import annotations

import os
from pathlib import Path

import yaml

from shell_script_test_support import (
    read_lines,
    run_shell,
    write_arg_logger_executable,
    write_executable,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
GPU_PREFLIGHT_MANIFEST_SH = REPO_ROOT / "splat" / "scripts" / "scene_gpu_preflight_manifest.sh"
GPU_PREFLIGHT_EXECUTION_SH = (
    REPO_ROOT / "splat" / "scripts" / "scene_gpu_preflight_execution.sh"
)
RETIRED_GPU_PREFLIGHT_SH = REPO_ROOT / "splat" / "scripts" / "scene_gpu_preflight.sh"
SUBMIT_SCENE_SH = REPO_ROOT / "splat" / "scripts" / "submit_scene.sh"


def test_gpu_preflight_owners_are_direct_and_disjoint() -> None:
    """Keep manifest rendering and Kubernetes execution out of a mixed helper facade."""
    manifest_source = GPU_PREFLIGHT_MANIFEST_SH.read_text(encoding="utf-8")
    execution_source = GPU_PREFLIGHT_EXECUTION_SH.read_text(encoding="utf-8")
    submit_source = SUBMIT_SCENE_SH.read_text(encoding="utf-8")
    owners = {
        GPU_PREFLIGHT_MANIFEST_SH: {
            "build_node_selector_block",
            "build_node_avoidance_affinity_block",
            "build_gpu_preflight_manifest",
        },
        GPU_PREFLIGHT_EXECUTION_SH: {
            "print_gpu_preflight_job_diagnostics",
            "wait_for_gpu_preflight_job_completion",
            "run_gpu_driver_preflight",
        },
    }
    owner_sources = {path: path.read_text(encoding="utf-8") for path in owners}

    assert not RETIRED_GPU_PREFLIGHT_SH.exists()
    assert 'source "${here}/scene_gpu_preflight_manifest.sh"' in submit_source
    assert 'source "${here}/scene_gpu_preflight_execution.sh"' in submit_source
    assert "kubectl -n" not in manifest_source
    assert "apiVersion: batch/v1" not in execution_source
    for owner, functions in owners.items():
        for function in functions:
            definition = f"\n{function}() {{"
            assert definition in owner_sources[owner]
            assert sum(definition in source for source in owner_sources.values()) == 1


def test_gpu_preflight_manifest_keeps_combined_placement_blocks_valid() -> None:
    """Separate multiple selectors, pull secrets, and failed-node affinity as valid YAML."""
    script = (
        "set -euo pipefail\n"
        f"source '{GPU_PREFLIGHT_MANIFEST_SH}'\n"
        "pull_secret=$'      imagePullSecrets:\\n        - name: registry-key\\n'\n"
        'selector="$(build_node_selector_block '
        "'gpu.vendor/model=A100,topology.kubernetes.io/zone:zone-a')\"\n"
        "avoid=\"$(build_node_avoidance_affinity_block 'bad-node')\"\n"
        "build_gpu_preflight_manifest demo-job demo/image:tag 2 "
        '"$selector" "$avoid" colmap "$pull_secret" | expand -t 2\n'
    )

    proc = run_shell(script)

    assert proc.returncode == 0, proc.stderr
    manifest = yaml.safe_load(proc.stdout)
    pod_spec = manifest["spec"]["template"]["spec"]
    assert pod_spec["imagePullSecrets"] == [{"name": "registry-key"}]
    assert pod_spec["nodeSelector"] == {
        "gpu.vendor/model": "A100",
        "topology.kubernetes.io/zone": "zone-a",
    }
    assert pod_spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"][0]["values"] == ["bad-node"]
    assert "cudaGetDeviceCount" in pod_spec["containers"][0]["args"][0]


def test_print_gpu_preflight_job_diagnostics_respects_log_flag(tmp_path: Path) -> None:
    """Emit logs only when the caller asks for the full GPU preflight diagnostics set."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"

    write_arg_logger_executable(fake_bin / "kubectl", "KUBECTL_LOG")

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "KUBECTL_LOG": str(kubectl_log),
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{GPU_PREFLIGHT_EXECUTION_SH}'\n"
        "print_gpu_preflight_job_diagnostics demo-job demo-ns 1\n"
        "print_gpu_preflight_job_diagnostics demo-job demo-ns 0\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert read_lines(kubectl_log) == [
        "-n demo-ns describe job demo-job",
        "-n demo-ns logs -l job-name=demo-job --all-containers --tail=80 --timestamps",
        "-n demo-ns describe job demo-job",
    ]


def test_wait_for_gpu_preflight_job_completion_reports_failure_diagnostics(
    tmp_path: Path,
) -> None:
    """On Job failure, poll once then emit both describe and log diagnostics."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"

    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        'printf \'%s\\n\' "$*" >>"$KUBECTL_LOG"\n'
        'if [[ "$*" == *" get job "* ]]; then\n'
        "  printf '0|1'\n"
        "fi\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "KUBECTL_LOG": str(kubectl_log),
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{GPU_PREFLIGHT_EXECUTION_SH}'\n"
        "wait_for_gpu_preflight_job_completion demo-job demo-ns\n",
        env,
    )

    assert proc.returncode == 1
    assert "GPU preflight failed: demo-job" in proc.stderr
    assert read_lines(kubectl_log) == [
        '-n demo-ns get job demo-job -o jsonpath={.status.succeeded}{"|"}{.status.failed}',
        "-n demo-ns describe job demo-job",
        "-n demo-ns logs -l job-name=demo-job --all-containers --tail=80 --timestamps",
    ]
