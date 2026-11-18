"""Dagster health-check authentication and stale-invocation regressions."""

from __future__ import annotations

from pathlib import Path

from tests.support.jwt_test_support import unsigned_jwt
from tests.support.dagster_run_pod_health_test_support import (
    run_health_script as _run_health_script,
)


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
    token = unsigned_jwt({"iat": 1699999000, "exp": 1700003600})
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
