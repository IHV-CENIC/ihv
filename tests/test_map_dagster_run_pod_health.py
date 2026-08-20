"""Regression coverage for Dagster run-pod health checks."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "map" / "scripts" / "check_dagster_run_pods.sh"


def test_health_script_uses_busybox_compatible_mktemp_templates() -> None:
    """Keep the required trailing X run portable to Alpine's BusyBox mktemp."""
    script = SCRIPT.read_text(encoding="utf-8")
    assert "dagster-run-pods.json.XXXXXX" in script
    assert "dagster-run-events.json.XXXXXX" in script
    assert "dagster-run-pods.stderr.XXXXXX" in script
    assert "XXXXXX.json" not in script
    assert "XXXXXX.stderr" not in script


def _unsigned_jwt(claims: dict[str, object]) -> str:
    """Return a JWT-shaped test token carrying the supplied claims."""

    def encode(value: dict[str, object]) -> str:
        payload = json.dumps(value, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(payload).decode().rstrip("=")

    return f"{encode({'alg': 'none'})}.{encode(claims)}."


def _timestamp(epoch_seconds: int) -> str:
    """Return a Kubernetes-style UTC timestamp."""
    return (
        datetime.fromtimestamp(epoch_seconds, timezone.utc).isoformat().replace("+00:00", "Z")
    )


def _write_kubectl_fake(fake_bin: Path) -> None:
    """Write a kubectl fake that returns supplied pod or event-list JSON."""
    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'printf \'%s\\n\' "$*" >>"${KUBECTL_LOG}"\n'
        'if [[ "${1:-}" == "config" ]]; then\n'
        '    if [[ "${2:-}" == "current-context" ]]; then\n'
        '        [[ "${KUBECTL_HAS_CONTEXT:-1}" == "1" ]]\n'
        "        exit $?\n"
        "    fi\n"
        "    exit 0\n"
        "fi\n"
        'if [[ "${KUBECTL_FAIL_GET:-0}" == "1" ]]; then\n'
        "    printf '%s\\n' \\\n"
        "        'error: server has asked for the client to provide credentials' >&2\n"
        "    exit 1\n"
        "fi\n"
        'if [[ " $* " == *" get events "* ]]; then\n'
        '    cat "${KUBECTL_EVENTS_JSON}"\n'
        "else\n"
        '    cat "${KUBECTL_PODS_JSON}"\n'
        "fi\n",
    )


def _run_health_script(
    tmp_path: Path,
    pod_payload: dict[str, object],
    *,
    event_payload: dict[str, object] | None = None,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run the health-check script with a fake kubectl response."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    payload_path = tmp_path / "pods.json"
    events_path = tmp_path / "events.json"
    payload_path.write_text(json.dumps(pod_payload), encoding="utf-8")
    events_path.write_text(json.dumps(event_payload or {"items": []}), encoding="utf-8")
    _write_kubectl_fake(fake_bin)

    env = os.environ.copy()
    env.update(
        {
            "KUBECTL_LOG": str(kubectl_log),
            "KUBECTL_EVENTS_JSON": str(events_path),
            "KUBECTL_PODS_JSON": str(payload_path),
            "KUBECTL_HAS_CONTEXT": "1",
            "MAP_DAGSTER_RUN_POD_HEALTH_NOW_EPOCH": "1700000000",
            "MAP_DAGSTER_RUN_POD_KUBECTL_RETRY_DELAY_SECONDS": "0",
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "PYTHON": sys.executable,
        }
    )
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [str(SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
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


def test_dagster_run_pod_health_bootstraps_incluster_service_account(
    tmp_path: Path,
) -> None:
    """Build a kubeconfig from the projected service account token when needed."""
    service_account_dir = tmp_path / "serviceaccount"
    service_account_dir.mkdir()
    (service_account_dir / "token").write_text("token-value\n", encoding="utf-8")
    (service_account_dir / "ca.crt").write_text("ca-value\n", encoding="utf-8")
    (service_account_dir / "namespace").write_text("ihv-cenic\n", encoding="utf-8")

    proc = _run_health_script(
        tmp_path,
        {"items": []},
        extra_env={
            "KUBECTL_HAS_CONTEXT": "0",
            "KUBERNETES_SERVICEACCOUNT_DIR": str(service_account_dir),
            "KUBERNETES_SERVICE_HOST": "10.0.0.1",
        },
    )

    assert proc.returncode == 0, proc.stderr
    kubectl_log = (tmp_path / "kubectl.log").read_text(encoding="utf-8")
    assert (
        "config set-cluster map-dagster-incluster --server=https://10.0.0.1:443 "
        f"--certificate-authority={service_account_dir / 'ca.crt'} --embed-certs=true"
        in kubectl_log
    )
    assert "config set-credentials map-dagster-incluster --token=token-value" in kubectl_log
    assert (
        "config set-context map-dagster-incluster --cluster=map-dagster-incluster "
        "--user=map-dagster-incluster --namespace=ihv-cenic" in kubectl_log
    )
    assert "-n ihv-cenic get pods -l app=map-dagster-run -o json" in kubectl_log


def test_dagster_run_pod_health_ignores_a_default_context_in_cluster(
    tmp_path: Path,
) -> None:
    """A baked kubeconfig must not bypass the projected ServiceAccount token."""

    service_account_dir = tmp_path / "serviceaccount"
    service_account_dir.mkdir()
    (service_account_dir / "token").write_text("token-value\n", encoding="utf-8")
    (service_account_dir / "ca.crt").write_text("ca-value\n", encoding="utf-8")

    proc = _run_health_script(
        tmp_path,
        {"items": []},
        extra_env={
            "KUBECTL_HAS_CONTEXT": "1",
            "KUBERNETES_SERVICEACCOUNT_DIR": str(service_account_dir),
            "KUBERNETES_SERVICE_HOST": "10.0.0.1",
        },
    )

    assert proc.returncode == 0, proc.stderr
    kubectl_log = (tmp_path / "kubectl.log").read_text(encoding="utf-8")
    assert "config current-context" not in kubectl_log
    assert "config set-credentials map-dagster-incluster --token=token-value" in kubectl_log


def test_dagster_run_pod_health_skips_a_stale_projected_token(
    tmp_path: Path,
) -> None:
    """Do not alert when a delayed pod starts with already stale credentials."""
    service_account_dir = tmp_path / "serviceaccount"
    service_account_dir.mkdir()
    token = _unsigned_jwt({"iat": 1699999000, "exp": 1700003600})
    (service_account_dir / "token").write_text(token, encoding="utf-8")
    (service_account_dir / "ca.crt").write_text("ca-value\n", encoding="utf-8")

    proc = _run_health_script(
        tmp_path,
        {"items": []},
        extra_env={
            "KUBERNETES_SERVICEACCOUNT_DIR": str(service_account_dir),
            "KUBERNETES_SERVICE_HOST": "10.0.0.1",
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert "skipping stale projected service account token (too-old)" in proc.stderr
    assert not (tmp_path / "kubectl.log").exists()


def test_dagster_run_pod_health_skips_an_obsolete_scheduled_job(
    tmp_path: Path,
) -> None:
    """A deleted Job's late pod must stop before using its revoked bound token."""
    proc = _run_health_script(
        tmp_path,
        {"items": []},
        extra_env={
            "KUBECTL_FAIL_GET": "1",
            "MAP_DAGSTER_RUN_POD_JOB_NAME": "map-dagster-run-pod-health-28333320",
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert "skipping obsolete scheduled invocation" in proc.stderr
    assert "map-dagster-run-pod-health-28333320" in proc.stderr
    assert not (tmp_path / "kubectl.log").exists()


def test_dagster_run_pod_health_keeps_current_job_auth_failures_actionable(
    tmp_path: Path,
) -> None:
    """Do not suppress a real credential failure from the current schedule."""
    proc = _run_health_script(
        tmp_path,
        {"items": []},
        extra_env={
            "KUBECTL_FAIL_GET": "1",
            "MAP_DAGSTER_RUN_POD_JOB_NAME": "map-dagster-run-pod-health-28333333",
        },
    )

    assert proc.returncode == 1
    assert "skipping obsolete scheduled invocation" not in proc.stderr
    assert "server has asked for the client to provide credentials" in proc.stderr


def test_dagster_run_pod_health_reports_kubectl_auth_failure_with_date(
    tmp_path: Path,
) -> None:
    """Wrap kubectl credential failures with a full date-bearing timestamp."""
    proc = _run_health_script(
        tmp_path,
        {"items": []},
        extra_env={"KUBECTL_FAIL_GET": "1"},
    )

    assert proc.returncode == 1
    assert "Dagster run pod health check failed at " in proc.stderr
    assert "server has asked for the client to provide credentials" in proc.stderr
