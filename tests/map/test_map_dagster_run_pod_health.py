"""Regression coverage for Dagster run-pod health policy."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from tests.support.dagster_run_pod_health_test_support import SCRIPT
from tests.support.dagster_run_pod_health_test_support import (
    run_health_script as _run_health_script,
)


def test_health_script_uses_busybox_compatible_mktemp_templates() -> None:
    """Keep the required trailing X run portable to Alpine's BusyBox mktemp."""
    script = SCRIPT.read_text(encoding="utf-8")
    assert "dagster-run-pods.json.XXXXXX" in script
    assert "dagster-run-events.json.XXXXXX" in script
    assert "dagster-run-pods.stderr.XXXXXX" in script
    assert "XXXXXX.json" not in script
    assert "XXXXXX.stderr" not in script


def _timestamp(epoch_seconds: int) -> str:
    """Return a Kubernetes-style UTC timestamp."""
    return (
        datetime.fromtimestamp(epoch_seconds, timezone.utc).isoformat().replace("+00:00", "Z")
    )


def test_dagster_run_pod_health_passes_for_running_and_young_pending_pods(
    tmp_path: Path,
) -> None:
    """Do not alert for healthy run pods or a newly created pending pod."""
    proc = _run_health_script(
        tmp_path,
        {
            "items": [
                {
                    "metadata": {
                        "name": "dagster-run-good",
                        "creationTimestamp": _timestamp(1699999800),
                    },
                    "status": {"phase": "Running", "containerStatuses": []},
                },
                {
                    "metadata": {
                        "name": "dagster-run-new",
                        "creationTimestamp": _timestamp(1699999600),
                    },
                    "status": {"phase": "Pending"},
                },
            ]
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert "Checked 2 Dagster run pod(s) at " in proc.stdout
    assert "--field-selector status.phase!=Succeeded,status.phase!=Failed" in (
        tmp_path / "kubectl.log"
    ).read_text(encoding="utf-8")
    assert "--request-timeout=30s" in (tmp_path / "kubectl.log").read_text(encoding="utf-8")
    assert "get events --field-selector type=Warning -o json" in (
        tmp_path / "kubectl.log"
    ).read_text(encoding="utf-8")


def test_dagster_run_pod_health_fails_for_image_pull_and_old_pending(
    tmp_path: Path,
) -> None:
    """Alert when run pods are stuck in image-pull or scheduling states."""
    proc = _run_health_script(
        tmp_path,
        {
            "items": [
                {
                    "metadata": {
                        "name": "dagster-run-image",
                        "creationTimestamp": _timestamp(1699999000),
                    },
                    "status": {
                        "phase": "Pending",
                        "containerStatuses": [
                            {
                                "name": "dagster",
                                "image": "registry.example/missing:tag",
                                "state": {
                                    "waiting": {
                                        "reason": "ImagePullBackOff",
                                        "message": "failed to pull image",
                                    }
                                },
                            }
                        ],
                    },
                },
                {
                    "metadata": {
                        "name": "dagster-run-unscheduled",
                        "creationTimestamp": _timestamp(1699998000),
                    },
                    "status": {
                        "phase": "Pending",
                        "conditions": [
                            {
                                "type": "PodScheduled",
                                "status": "False",
                                "reason": "Unschedulable",
                                "message": "0/3 nodes are available",
                            }
                        ],
                    },
                },
            ]
        },
    )

    assert proc.returncode == 1
    assert "Dagster run pod health check found 2 issue(s) at " in proc.stderr
    assert "pod/dagster-run-image container=dagster waiting=ImagePullBackOff" in proc.stderr
    assert "pod/dagster-run-unscheduled phase=Pending" in proc.stderr
    assert "reason=Unschedulable" in proc.stderr


def test_dagster_run_pod_health_allows_a_young_transient_image_pull(
    tmp_path: Path,
) -> None:
    """A short registry TLS retry should not page before the pending grace period."""

    proc = _run_health_script(
        tmp_path,
        {
            "items": [
                {
                    "metadata": {
                        "name": "dagster-run-retrying-image",
                        "creationTimestamp": _timestamp(1699999700),
                    },
                    "status": {
                        "phase": "Pending",
                        "containerStatuses": [
                            {
                                "name": "dagster",
                                "state": {
                                    "waiting": {
                                        "reason": "ImagePullBackOff",
                                        "message": "TLS handshake timeout",
                                    }
                                },
                            }
                        ],
                    },
                }
            ]
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert "no launcher pod health issues found" in proc.stdout


def test_dagster_run_pod_health_allows_an_old_transient_registry_failure(
    tmp_path: Path,
) -> None:
    """Do not page for a registry 503 that Kubernetes can recover by retrying."""

    proc = _run_health_script(
        tmp_path,
        {
            "items": [
                {
                    "metadata": {
                        "name": "dagster-run-registry-outage",
                        "creationTimestamp": _timestamp(1699990000),
                    },
                    "status": {
                        "phase": "Pending",
                        "containerStatuses": [
                            {
                                "name": "dagster",
                                "image": "registry.example/runtime@sha256:abc",
                                "state": {
                                    "waiting": {
                                        "reason": "ImagePullBackOff",
                                        "message": (
                                            "failed to resolve image: unexpected status "
                                            "from HEAD request: 503 Service Unavailable"
                                        ),
                                    }
                                },
                            }
                        ],
                    },
                }
            ]
        },
        event_payload={
            "items": [
                {
                    "metadata": {"creationTimestamp": _timestamp(1699999900)},
                    "involvedObject": {
                        "kind": "Pod",
                        "name": "dagster-run-registry-outage",
                    },
                    "type": "Warning",
                    "reason": "Failed",
                    "message": "failed to pull image: 503 Service Unavailable",
                }
            ]
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert "no launcher pod health issues found" in proc.stdout


def test_dagster_run_pod_health_allows_an_old_canceled_image_pull(
    tmp_path: Path,
) -> None:
    """Do not page while kubelet retries a pull whose request was canceled."""

    proc = _run_health_script(
        tmp_path,
        {
            "items": [
                {
                    "metadata": {
                        "name": "dagster-step-retrying-image",
                        "creationTimestamp": _timestamp(1699990000),
                    },
                    "status": {
                        "phase": "Pending",
                        "containerStatuses": [
                            {
                                "name": "dagster",
                                "image": "registry.example/runtime@sha256:abc",
                                "state": {
                                    "waiting": {
                                        "reason": "ImagePullBackOff",
                                        "message": (
                                            "ErrImagePull: rpc error: code = Canceled desc = "
                                            "failed to pull and unpack image: context canceled"
                                        ),
                                    }
                                },
                            }
                        ],
                    },
                }
            ]
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert "no launcher pod health issues found" in proc.stdout


def test_dagster_run_pod_health_allows_old_pending_without_failure_evidence(
    tmp_path: Path,
) -> None:
    """A queued pod with no failed condition or Warning event is not actionable."""

    proc = _run_health_script(
        tmp_path,
        {
            "items": [
                {
                    "metadata": {
                        "name": "dagster-run-capacity-queue",
                        "creationTimestamp": _timestamp(1699990000),
                    },
                    "status": {
                        "phase": "Pending",
                        "conditions": [{"type": "PodScheduled", "status": "True"}],
                    },
                }
            ]
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert "no launcher pod health issues found" in proc.stdout


def test_dagster_run_pod_health_reports_latest_warning_event_for_old_pending(
    tmp_path: Path,
) -> None:
    """Explain an old scheduled pod with its latest Kubernetes Warning event."""

    proc = _run_health_script(
        tmp_path,
        {
            "items": [
                {
                    "metadata": {
                        "name": "dagster-run-mount",
                        "uid": "pod-uid",
                        "creationTimestamp": _timestamp(1699998000),
                    },
                    "status": {
                        "phase": "Pending",
                        "conditions": [{"type": "PodScheduled", "status": "True"}],
                    },
                }
            ]
        },
        event_payload={
            "items": [
                {
                    "metadata": {"creationTimestamp": _timestamp(1699999900)},
                    "involvedObject": {
                        "kind": "Pod",
                        "name": "dagster-run-mount",
                        "uid": "pod-uid",
                    },
                    "type": "Warning",
                    "reason": "FailedMount",
                    "message": "MountVolume.SetUp failed for volume dagster-data",
                }
            ]
        },
    )

    assert proc.returncode == 1
    assert "reason=FailedMount" in proc.stderr
    assert "MountVolume.SetUp failed for volume dagster-data" in proc.stderr
