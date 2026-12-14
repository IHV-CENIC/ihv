"""Regression tests for the splat GPU preflight shell helpers."""

from __future__ import annotations

import os
from pathlib import Path

import yaml

from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import (
    read_lines,
    run_shell,
    write_arg_logger_executable,
    write_executable,
)


REPO_ROOT = Path(__file__).resolve().parents[3]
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
    pod_spec = pod_spec_of(manifest)
    assert pod_spec["imagePullSecrets"] == [{"name": "registry-key"}]
    assert pod_spec["nodeSelector"] == {
        "gpu.vendor/model": "A100",
        "topology.kubernetes.io/zone": "zone-a",
    }
    assert pod_spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"][0]["values"] == ["bad-node"]
    assert "cudaGetDeviceCount" in pod_spec["containers"][0]["args"][0]


def _preflight_check(tmp_path: Path, require_solver: str) -> str:
    """Render one preflight Job and return the check script of its container."""
    script = (
        "set -euo pipefail\n"
        f"source '{GPU_PREFLIGHT_MANIFEST_SH}'\n"
        "build_gpu_preflight_manifest demo-job demo/image:tag 1 '' '' colmap ''"
        f" {require_solver} | expand -t 2\n"
    )
    proc = run_shell(script)
    assert proc.returncode == 0, proc.stderr
    return pod_spec_of(yaml.safe_load(proc.stdout))["containers"][0]["args"][0]


def test_gpu_preflight_checks_the_gpu_solver_only_when_asked(tmp_path: Path) -> None:
    """Fail the preflight in an image without the GPU solver probe, as the mapper would."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(fake_bin / "nvidia-smi", "#!/bin/bash\necho 'Tesla V100, 535, 32768'\n")
    write_executable(fake_bin / "python3", "#!/bin/bash\necho 'cudaGetDeviceCount rc=0'\n")
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin"}

    assert "gpu_solver_capabilities" not in _preflight_check(tmp_path, "0")
    check = _preflight_check(tmp_path, "1")
    missing = run_shell(check, env)
    write_executable(
        fake_bin / "gpu_solver_capabilities", "#!/bin/bash\necho '{\"cuda_sparse\":true}'\n"
    )
    present = run_shell(check, env)
    write_executable(fake_bin / "gpu_solver_capabilities", "#!/bin/bash\nexit 1\n")
    unsupported = run_shell(check, env)

    assert missing.returncode != 0
    assert "gpu_solver_capabilities is missing" in missing.stderr
    assert present.returncode == 0, present.stderr
    assert '"cuda_sparse":true' in present.stdout
    assert unsupported.returncode != 0


def test_colmap_preflight_requires_the_gpu_solver_for_gpu_mapping(tmp_path: Path) -> None:
    """Ask for the solver probe in the COLMAP preflight only when the mapper uses the GPU."""
    script = f"""set -euo pipefail
source '{GPU_PREFLIGHT_MANIFEST_SH}'
source '{GPU_PREFLIGHT_EXECUTION_SH}'
SCENE_ID=scene
RUN_ID=run
make_k8s_job_name() {{ echo "job-$2"; }}
apply_staged_k8s_manifest() {{ :; }}
wait_for_gpu_preflight_job_completion() {{ :; }}
for case in colmap:1 colmap:0 train:1; do
  mkdir -p "{tmp_path}/$case"
  tmpdir="{tmp_path}/$case"
  stage="${{case%:*}}"
  COLMAP_MAPPER_USE_GPU="${{case#*:}}" run_gpu_driver_preflight "$stage" demo/image 1 '' demo
done
"""
    proc = run_shell(script)
    assert proc.returncode == 0, proc.stderr

    def check(case: str, stage: str) -> str:
        job = yaml.safe_load((tmp_path / case / f"gpu-preflight-{stage}-1.yaml").read_text())
        return pod_spec_of(job)["containers"][0]["args"][0]

    assert "gpu_solver_capabilities" in check("colmap:1", "colmap")
    assert "gpu_solver_capabilities" not in check("colmap:0", "colmap")
    assert "gpu_solver_capabilities" not in check("train:1", "train")


def test_preflight_deadline_covers_a_cold_image_pull(tmp_path: Path) -> None:
    """Give each attempt 900 run seconds from its Pod start, since a cold pull took 445."""
    script = f"""set -euo pipefail
source '{GPU_PREFLIGHT_MANIFEST_SH}'
source '{GPU_PREFLIGHT_EXECUTION_SH}'
SCENE_ID=scene
RUN_ID=run
make_k8s_job_name() {{ echo "job-$2"; }}
apply_staged_k8s_manifest() {{ :; }}
wait_for_gpu_preflight_job_completion() {{ echo "$3" > "$tmpdir/waited"; }}
train() {{
  GPU_PREFLIGHT_DEADLINE_SECONDS="$1" GPU_PREFLIGHT_SCHEDULING_WAIT_SECONDS="$2" \\
    run_gpu_driver_preflight train demo/image 1 '' demo
}}
for case in default:: set:1200:0 queue:600:3000; do
  name="${{case%%:*}}"; rest="${{case#*:}}"
  mkdir -p "{tmp_path}/$name"
  tmpdir="{tmp_path}/$name"
  train "${{rest%%:*}}" "${{rest#*:}}"
done
train soon '' || echo "rc=$?"
train 900 later || echo "rc=$?"
"""
    proc = run_shell(script)
    assert proc.returncode == 0, proc.stderr

    deadlines = [("default", 900, 2700), ("set", 1200, 1200), ("queue", 600, 3600)]
    for case, run, total in deadlines:
        job = yaml.safe_load((tmp_path / case / "gpu-preflight-train-1.yaml").read_text())
        assert job["spec"]["activeDeadlineSeconds"] == total
        assert pod_spec_of(job)["activeDeadlineSeconds"] == run
        assert (tmp_path / case / "waited").read_text().strip() == str(total)
    assert proc.stdout.count("rc=2") == 2
    assert (
        "GPU_PREFLIGHT_DEADLINE_SECONDS must be a positive integer (got: soon)" in proc.stderr
    )
    assert (
        "GPU_PREFLIGHT_SCHEDULING_WAIT_SECONDS must be a nonnegative integer (got: later)"
        in proc.stderr
    )


def test_gpu_preflight_manifest_keeps_one_deadline_without_a_wait() -> None:
    """Leave the Pod without its own deadline when the caller gives no scheduling wait."""
    script = (
        "set -euo pipefail\n"
        f"source '{GPU_PREFLIGHT_MANIFEST_SH}'\n"
        "build_gpu_preflight_manifest demo-job demo/image:tag 1 '' '' train '' 0 700"
        " | expand -t 2\n"
    )

    proc = run_shell(script)

    assert proc.returncode == 0, proc.stderr
    job = yaml.safe_load(proc.stdout)
    assert job["spec"]["activeDeadlineSeconds"] == 700
    assert "activeDeadlineSeconds" not in pod_spec_of(job)


def test_wait_for_gpu_preflight_job_completion_waits_out_the_deadline(tmp_path: Path) -> None:
    """Stop polling a running Job by the clock, 60 seconds after its own deadline."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        'if [[ "$*" == *" get job "* ]]; then\n'
        '  echo x >> "$POLLS"; n=$(wc -l < "$POLLS")\n'
        '  if (( n >= SUCCEED_AT )); then printf "1|0"; else printf "0|0"; fi\n'
        "fi\n",
    )
    # Each simulated two-second sleep moves the bash clock 20 seconds instead of waiting.
    clock = "sleep() { SECONDS=$((SECONDS + 10 * $1)); }\n"

    def wait(deadline: int, succeed_at: int) -> tuple[int, str, int]:
        polls = tmp_path / f"polls-{deadline}-{succeed_at}"
        env = os.environ.copy()
        env.update(
            {
                "PATH": f"{fake_bin}:/usr/bin:/bin",
                "POLLS": str(polls),
                "SUCCEED_AT": str(succeed_at),
            }
        )
        proc = run_shell(
            clock + f"wait_for_gpu_preflight_job_completion demo-job demo-ns {deadline}\n",
            env,
            sources=[GPU_PREFLIGHT_EXECUTION_SH],
        )
        return proc.returncode, proc.stderr, len(read_lines(polls))

    # A Job that passes 880 seconds after its start, as after a cold pull, still counts.
    assert wait(900, 45)[0] == 0
    rc, stderr, polls = wait(900, 1000)
    assert rc == 1
    assert "Timed out waiting for GPU preflight job: demo-job" in stderr
    assert polls == 49
    assert wait(100, 1000)[2] == 9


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
        "print_gpu_preflight_job_diagnostics demo-job demo-ns 1\n"
        "print_gpu_preflight_job_diagnostics demo-job demo-ns 0\n",
        env,
        sources=[GPU_PREFLIGHT_EXECUTION_SH],
    )

    assert proc.returncode == 0, proc.stderr
    assert read_lines(kubectl_log) == [
        "-n demo-ns describe job demo-job",
        "-n demo-ns describe pods -l job-name=demo-job",
        "-n demo-ns logs -l job-name=demo-job --all-containers --tail=80 --timestamps",
        "-n demo-ns describe job demo-job",
        "-n demo-ns describe pods -l job-name=demo-job",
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
        "wait_for_gpu_preflight_job_completion demo-job demo-ns\n",
        env,
        sources=[GPU_PREFLIGHT_EXECUTION_SH],
    )

    assert proc.returncode == 1
    assert "GPU preflight failed: demo-job" in proc.stderr
    assert read_lines(kubectl_log) == [
        '-n demo-ns get job demo-job -o jsonpath={.status.succeeded}{"|"}{.status.failed}',
        "-n demo-ns describe job demo-job",
        "-n demo-ns describe pods -l job-name=demo-job",
        "-n demo-ns logs -l job-name=demo-job --all-containers --tail=80 --timestamps",
    ]


def test_preflight_retries_keep_registry_pool_and_all_failed_hosts(tmp_path: Path) -> None:
    """Three attempts must not return to either previously failed worker."""
    from k8s.nodes.cluster_node_exclusions import MANIFEST, load_manifest

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(
        fake_bin / "kubectl",
        '#!/bin/bash\ncase "$*" in *" get pods "*) case "$*" in '
        "*attempt-1*) echo failed-one;; *) echo failed-two;; esac;; esac\n",
    )
    script = f"""set -euo pipefail
source '{GPU_PREFLIGHT_MANIFEST_SH}'
source '{GPU_PREFLIGHT_EXECUTION_SH}'
SCENE_ID=scene
RUN_ID=run
tmpdir='{tmp_path}'
TRAIN_ELIGIBLE_NODES=failed-one,failed-two,healthy
make_k8s_job_name() {{ echo "attempt-${{3##*-}}"; }}
apply_staged_k8s_manifest() {{ :; }}
wait_for_gpu_preflight_job_completion() {{ [[ "$1" == attempt-3 ]]; }}
run_gpu_driver_preflight train example/image 1 '' demo
printf '%s' "$TRAIN_AVOID_NODES" > '{tmp_path}/avoided'
"""
    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:" + env["PATH"]
    proc = run_shell(script, env)
    assert proc.returncode == 0, proc.stderr
    policy = load_manifest(MANIFEST)
    registry = set(policy["profiles"]["dagster-runs"]) | {
        rule["hostname"]
        for rule in policy["process_policies"]["video-splat-gpu"]["exclusions"]
    }
    for attempt, failures in [
        (1, set()),
        (2, {"failed-one"}),
        (3, {"failed-one", "failed-two"}),
    ]:
        job = yaml.safe_load((tmp_path / f"gpu-preflight-train-{attempt}.yaml").read_text())
        expressions = pod_spec_of(job)["affinity"]["nodeAffinity"][
            "requiredDuringSchedulingIgnoredDuringExecution"
        ]["nodeSelectorTerms"][0]["matchExpressions"]
        assert set(expressions[0]["values"]) == registry | failures
        assert (
            set(
                next(
                    item["values"]
                    for item in expressions
                    if item["key"] == "kubernetes.io/hostname" and item["operator"] == "In"
                )
            )
            == {"failed-one", "failed-two", "healthy"} - failures
        )
    assert set((tmp_path / "avoided").read_text().strip(",").split(",")) == {
        "failed-one",
        "failed-two",
    }


def test_passed_preflight_reports_its_node_and_checks(tmp_path: Path) -> None:
    """A passing attempt leaves its node and GPU name in the submit log.

    Runs v5 and v6 passed the COLMAP preflight and then failed SIFT. The submit log did not
    say which GPU the preflight had checked.
    """
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(
        fake_bin / "kubectl",
        '#!/bin/bash\ncase "$*" in\n'
        '  *" get pods "*) echo gpu-node-7;;\n'
        '  *" logs "*) printf "== colmap nvidia-smi ==\\nTesla V100-SXM2-32GB\\nOK\\n";;\n'
        "esac\n",
    )
    script = f"""set -euo pipefail
source '{GPU_PREFLIGHT_MANIFEST_SH}'
source '{GPU_PREFLIGHT_EXECUTION_SH}'
SCENE_ID=scene
RUN_ID=run
tmpdir='{tmp_path}'
make_k8s_job_name() {{ echo "attempt-${{3##*-}}"; }}
apply_staged_k8s_manifest() {{ :; }}
wait_for_gpu_preflight_job_completion() {{ :; }}
run_gpu_driver_preflight colmap example/image 1 '' demo
"""
    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:" + env["PATH"]
    proc = run_shell(script, env)
    assert proc.returncode == 0, proc.stderr
    assert "GPU preflight passed for colmap on attempt 1 on gpu-node-7" in proc.stderr
    assert "Tesla V100-SXM2-32GB" in proc.stderr
