"""Regression coverage for statefulset triage bundles in the capture helper."""

from __future__ import annotations

import subprocess
from pathlib import Path

from failure_log_kubectl_test_support import (
    ControllerFailureLogKubectlFake,
    write_controller_failure_log_kubectl_fake,
)
from failure_log_s3_test_support import setup_fake_s3_failure_log_harness


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_persist_k8s_failure_logs_captures_statefulset_pod_logs(
    tmp_path: Path,
) -> None:
    """Persist one statefulset bundle with controller revisions and pod logs."""
    persist_logs = REPO_ROOT / "scripts" / "persist_k8s_failure_logs.sh"
    harness = setup_fake_s3_failure_log_harness(tmp_path)

    write_controller_failure_log_kubectl_fake(
        harness.fake_bin / "kubectl",
        ControllerFailureLogKubectlFake(
            resource_kind="statefulset",
            resource_name="demo-sts",
            selector="app=demo-sts,component=api",
            pod_name="demo-sts-0",
            pods_output="NAME STATUS\ndemo-sts-0 Running",
            describe_output="statefulset describe output",
            rollout_status_output="statefulset rollout complete",
            related_resource="controllerrevisions",
            related_output="NAME REVISION\ndemo-sts-7d95d4c9c7 3",
            pod_describe_output="pod describe output",
            pod_logs_output="pod logs output",
            previous_pod_logs_output="previous pod logs output",
        ),
    )

    proc = subprocess.run(
        [
            "bash",
            str(persist_logs),
            "statefulset",
            "demo-sts",
            "demo-ns",
            "--reason",
            "rollout failed",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=harness.env,
    )

    assert proc.returncode == 0, proc.stderr
    bundle_dir = harness.single_persisted_bundle("statefulset", "demo-ns", "demo-sts")
    harness.assert_bundle_contains(
        bundle_dir,
        {
            "metadata.txt": "rollout failed",
            "statefulset-describe.txt": "statefulset describe output",
            "controllerrevisions.txt": "demo-sts-7d95d4c9c7 3",
            "pods.txt": "demo-sts-0 Running",
            "demo-sts-0-describe.txt": "pod describe output",
            "demo-sts-0-logs.txt": "pod logs output",
            "demo-sts-0-previous-logs.txt": "previous pod logs output",
        },
    )
    harness.assert_persisted_uri_reported(proc.stderr, "statefulset", "demo-ns", "demo-sts")
