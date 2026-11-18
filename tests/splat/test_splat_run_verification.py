"""Regression coverage for direct Splat run-verification owners."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from tests.support.shell_script_test_support import read_lines, write_executable


REPO_ROOT = Path(__file__).resolve().parents[2]
VERIFY_RUN_SH = REPO_ROOT / "splat" / "scripts" / "verify_run.sh"
VERIFY_RUN_KUBERNETES_SH = REPO_ROOT / "splat" / "scripts" / "verify_run_kubernetes.sh"
VERIFY_RUN_STAGES_SH = REPO_ROOT / "splat" / "scripts" / "verify_run_stages.sh"


def _write_fake_kubectl(path: Path) -> None:
    """Write a deterministic read-only kubectl double for run-verification tests."""
    write_executable(
        path,
        """#!/usr/bin/env python3
import os
import sys
from pathlib import Path

args = sys.argv[1:]
with Path(os.environ["KUBECTL_LOG"]).open("a", encoding="utf-8") as handle:
    handle.write(" ".join(args) + "\\n")
if len(args) >= 4 and args[0] == "-n":
    args = args[2:]
if len(args) >= 2 and args[0] == "get" and args[1].startswith("job/"):
    if "-o" not in args:
        raise SystemExit(1 if args[1].startswith("job/scene-runner-") else 0)
    expected = 'jsonpath={.status.succeeded}{"|"}{.status.failed}{"|"}{.status.active}'
    if args[2:] == ["-o", expected]:
        print("1||")
        raise SystemExit(0)
if len(args) >= 4 and args[0] == "logs" and args[1] == "-l":
    job = args[2].removeprefix("job-name=")
    if job.startswith("colmap-sfm-"):
        print(os.environ.get("COLMAP_LOGS", ""))
        raise SystemExit(0)
    if job.startswith("train-3dgs-"):
        print(os.environ.get("TRAIN_LOGS", ""))
        raise SystemExit(0)
print(f"unhandled kubectl args: {args}", file=sys.stderr)
raise SystemExit(1)
""",
    )


def _run_verifier(
    tmp_path: Path,
    *,
    environment: dict[str, str],
    colmap_logs: str = "",
    train_logs: str = "",
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Run the public verifier against the fake cluster and return its kubectl trace."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    _write_fake_kubectl(fake_bin / "kubectl")

    env = os.environ.copy()
    env.update(
        {
            "COLMAP_LOGS": colmap_logs,
            "KUBECTL_LOG": str(kubectl_log),
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
            "SCENE_CONFIG_LOADED": "1",
            "TRAIN_LOGS": train_logs,
        }
    )
    env.update(environment)
    proc = subprocess.run(
        ["bash", str(VERIFY_RUN_SH), "demo-scene", "run-1", "demo-ns"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    return proc, read_lines(kubectl_log)


def test_run_verification_owners_are_direct_and_disjoint() -> None:
    """Keep Kubernetes transport and stage marker policy out of the public CLI root."""
    root_source = VERIFY_RUN_SH.read_text(encoding="utf-8")
    kubernetes_source = VERIFY_RUN_KUBERNETES_SH.read_text(encoding="utf-8")
    stages_source = VERIFY_RUN_STAGES_SH.read_text(encoding="utf-8")
    owners = {
        VERIFY_RUN_KUBERNETES_SH: {
            "verification_job_exists",
            "verification_job_succeeded",
            "verification_job_logs",
        },
        VERIFY_RUN_STAGES_SH: {
            "configure_run_verification",
            "verification_stage_enabled",
            "verify_optional_scene_runner_job",
            "verify_colmap_job",
            "verify_training_job",
            "verify_upload_job",
        },
    }
    sources = {root_source, kubernetes_source, stages_source}

    assert 'source "${here}/verify_run_stages.sh"' in root_source
    assert 'source "${VERIFY_RUN_STAGES_DIR}/verify_run_kubernetes.sh"' in stages_source
    assert "kubectl -n" not in root_source
    assert "kubectl -n" not in stages_source
    assert "COLMAP stage complete" not in root_source
    assert "COLMAP stage complete" not in kubernetes_source
    for owner, functions in owners.items():
        owner_source = owner.read_text(encoding="utf-8")
        for function in functions:
            definition = f"\n{function}() {{"
            assert definition in owner_source
            assert sum(definition in source for source in sources) == 1


def test_selected_stages_use_one_status_and_log_snapshot_per_job(tmp_path: Path) -> None:
    """Evaluate every requested marker from one immutable log snapshot per selected stage."""
    colmap_logs = "\n".join(
        (
            "COLMAP stage complete",
            "Running COLMAP exhaustive matching",
            "NVIDIA device detected",
            "COLMAP image: registry.example/colmap:test",
            "Downloading from source: s3://bucket/images",
            "Copying images to local scratch: /scratch/images",
            "Uploading COLMAP artifacts to s3://bucket/colmap",
        )
    )
    train_logs = "\n".join(
        (
            "Training stage complete",
            "Copying images to local scratch: /scratch/train",
            "Uploading outputs to s3://bucket/train",
        )
    )
    proc, kubectl_calls = _run_verifier(
        tmp_path,
        environment={
            "VERIFY_COLMAP_GPU": "1",
            "VERIFY_COLMAP_IMAGE": "registry.example/colmap:test",
            "VERIFY_COLMAP_LOCAL_SCRATCH": "1",
            "VERIFY_COLMAP_MATCHING": "exhaustive",
            "VERIFY_COLMAP_S3_DOWNLOAD": "1",
            "VERIFY_COLMAP_S3_UPLOAD": "1",
            "VERIFY_STAGES": "Colmap, Train, Upload",
            "VERIFY_TRAIN_LOCAL_SCRATCH": "1",
            "VERIFY_TRAIN_S3_UPLOAD": "1",
        },
        colmap_logs=colmap_logs,
        train_logs=train_logs,
    )

    assert proc.returncode == 0, proc.stderr
    assert "OK: verified splat e2e run" in proc.stderr
    log_calls = [call for call in kubectl_calls if " logs " in f" {call} "]
    status_calls = [call for call in kubectl_calls if "jsonpath=" in call]
    assert len(log_calls) == 2
    assert sum("job-name=colmap-sfm-" in call for call in log_calls) == 1
    assert sum("job-name=train-3dgs-" in call for call in log_calls) == 1
    assert len(status_calls) == 3
    assert any("job/upload-" in call for call in status_calls)


def test_colmap_policy_preserves_each_missing_marker_failure(tmp_path: Path) -> None:
    """Count every missing required COLMAP marker from the shared empty snapshot."""
    proc, kubectl_calls = _run_verifier(
        tmp_path,
        environment={
            "VERIFY_COLMAP_GPU": "1",
            "VERIFY_COLMAP_IMAGE": "registry.example/colmap:test",
            "VERIFY_COLMAP_LOCAL_SCRATCH": "1",
            "VERIFY_COLMAP_MATCHING": "exhaustive",
            "VERIFY_COLMAP_S3_DOWNLOAD": "1",
            "VERIFY_COLMAP_S3_UPLOAD": "1",
            "VERIFY_STAGES": "colmap",
        },
    )

    assert proc.returncode == 1
    assert "NOT OK: 7 verification failure(s)" in proc.stderr
    assert sum(" logs " in f" {call} " for call in kubectl_calls) == 1
