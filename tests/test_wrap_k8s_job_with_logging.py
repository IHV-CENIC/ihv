"""Regression coverage for the Kubernetes failure-log wrapper script."""

from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path

from failure_logging_test_support import (
    alert_module_call,
    setup_alert_module_python_harness,
    wrapped_command_failure_alert_args,
    wrapped_command_ok_alert_args,
)
from failure_log_kubectl_test_support import (
    ControllerFailureLogKubectlFake,
    write_current_pod_job_lookup_kubectl_fake,
    write_controller_failure_log_kubectl_fake,
    write_failing_target_lookup_kubectl_fake,
)
from failure_log_s3_test_support import setup_fake_s3_failure_log_harness
from shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]


def _assert_unique_cleaned_stderr_path(alert_call: str) -> None:
    """Require a portable unique stderr path that the wrapper removed on exit."""

    arguments = shlex.split(alert_call)
    details_index = arguments.index("--details-file")
    details_path = Path(arguments[details_index + 1])
    assert details_path.name.startswith("ihv-wrapped-command.")
    assert "XXXXXX" not in details_path.name
    assert not details_path.exists()


def test_wrap_k8s_job_requires_the_generated_job_resolution_helper() -> None:
    """Keep wrappers and their generated ConfigMap on direct helper boundaries."""

    wrapper_source = (REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh").read_text(
        encoding="utf-8"
    )
    alert_common_source = (REPO_ROOT / "scripts" / "failure_logging_path_common.sh").read_text(
        encoding="utf-8"
    )
    job_common_source = (REPO_ROOT / "scripts" / "job_failure_logging_common.sh").read_text(
        encoding="utf-8"
    )
    configmap_manifest = (
        REPO_ROOT / "notebooks" / "k8s" / "k8s-failure-logging-scripts.configmap.yaml"
    ).read_text(encoding="utf-8")

    source_command = 'source "${HERE}/job_failure_logging_common.sh"'
    colocated_owner = (
        'failure_log_persist_helper="${job_failure_logging_dir}/persist_k8s_failure_logs.sh"'
    )
    bounded_lookup = 'kubectl --request-timeout="${target_lookup_timeout}"'
    unique_stderr_template = 'mktemp "${TMPDIR:-/tmp}/ihv-wrapped-command.XXXXXX"'
    assert source_command in wrapper_source
    assert 'if [[ -f "${HERE}/job_failure_logging_common.sh" ]]' not in wrapper_source
    assert colocated_owner in job_common_source
    for source in (wrapper_source, job_common_source, configmap_manifest):
        assert "PERSIST_K8S_LOGS_HELPER" not in source
    assert "  job_failure_logging_common.sh: |" in configmap_manifest
    assert f"    {colocated_owner}" in configmap_manifest
    assert f"    {source_command}" in configmap_manifest
    for source in (job_common_source, configmap_manifest):
        assert bounded_lookup in source
    for source in (wrapper_source, configmap_manifest):
        assert unique_stderr_template in source
        assert "ihv-wrapped-command.XXXXXX.stderr" not in source
    assert '    if [[ -f "${HERE}/job_failure_logging_common.sh" ]]' not in configmap_manifest
    assert "FAILURE_ALERT_HELPER" not in wrapper_source
    assert "FAILURE_ALERT_HELPER" not in alert_common_source
    assert "FAILURE_ALERT_HELPER" not in configmap_manifest
    assert "failure_log_run_alert_target" not in alert_common_source
    assert "-m scripts.send_k8s_failure_alert" in alert_common_source
    assert '"${failure_log_alert_python_bin}" -m scripts.send_k8s_failure_alert' in (
        configmap_manifest
    )


def test_wrap_k8s_job_with_logging_targets_explicit_workload(tmp_path: Path) -> None:
    """Persist logs for an explicitly configured workload resource on command failure."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    harness = setup_fake_s3_failure_log_harness(tmp_path)
    write_controller_failure_log_kubectl_fake(
        harness.fake_bin / "kubectl",
        ControllerFailureLogKubectlFake(
            resource_kind="statefulset",
            resource_name="demo-sts",
            selector="app=demo-sts",
            pod_name="demo-sts-0",
            pods_output="NAME STATUS\ndemo-sts-0 CrashLoopBackOff",
            describe_output="statefulset describe output",
            pod_describe_output="pod describe output",
            pod_logs_output="pod logs output",
            previous_pod_logs_output="previous pod logs output",
        ),
    )
    env = dict(harness.env)
    env.update(
        {
            "K8S_NAMESPACE": "demo-ns",
            "RESOURCE_NAME": "demo-sts",
            "RESOURCE_TYPE": "statefulset",
            "SEND_FAILURE_ALERTS": "0",
        }
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-lc", "exit 7"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 7
    bundle_dir = harness.single_persisted_bundle("statefulset", "demo-ns", "demo-sts")
    harness.assert_bundle_contains(
        bundle_dir,
        {
            "metadata.txt": "wrapped command failed with exit code 7",
            "statefulset-describe.txt": "statefulset describe output",
            "demo-sts-0-logs.txt": "pod logs output",
        },
    )
    harness.assert_persisted_uri_reported(proc.stderr, "statefulset", "demo-ns", "demo-sts")


def test_wrap_k8s_job_with_logging_uses_current_job_when_available(
    tmp_path: Path,
) -> None:
    """Resolve the owning Job from the running pod when no explicit target is set."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    harness = setup_fake_s3_failure_log_harness(tmp_path)
    write_current_pod_job_lookup_kubectl_fake(harness.fake_bin / "kubectl")

    env = dict(harness.env)
    env.update(
        {
            "K8S_NAMESPACE": "demo-ns",
            "POD_NAME": "demo-pod",
            "SEND_FAILURE_ALERTS": "0",
        }
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-lc", "exit 9"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 9
    bundle_dir = harness.single_persisted_bundle("job", "demo-ns", "demo-job")
    harness.assert_bundle_contains(
        bundle_dir,
        {"metadata.txt": "wrapped command failed with exit code 9"},
    )
    harness.assert_persisted_uri_reported(proc.stderr, "job", "demo-ns", "demo-job")


def test_wrap_k8s_job_with_logging_records_ok_status_on_success(tmp_path: Path) -> None:
    """Record OK alert state without persisting failure logs after command success."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    alert_harness = setup_alert_module_python_harness(tmp_path)

    env = alert_harness.env_with(
        K8S_NAMESPACE="demo-ns",
        RESOURCE_NAME="demo-sts",
        RESOURCE_TYPE="statefulset",
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-lc", "exit 0"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0
    assert alert_harness.recorded_args() == [
        alert_module_call(wrapped_command_ok_alert_args("statefulset", "demo-sts", "demo-ns"))
    ]


def test_wrap_k8s_job_with_logging_ignores_removed_job_name_alias(
    tmp_path: Path,
) -> None:
    """Do not treat JOB_NAME as a compatibility alias for RESOURCE_NAME."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    alert_harness = setup_alert_module_python_harness(tmp_path)
    kubectl_log = tmp_path / "kubectl.log"
    write_failing_target_lookup_kubectl_fake(alert_harness.executable.parent / "kubectl")
    env = alert_harness.env_with(
        FAILURE_LOG_TARGET_REQUEST_TIMEOUT="2s",
        K8S_NAMESPACE="demo-ns",
        KUBECTL_LOG=kubectl_log,
        JOB_NAME="removed-alias",
        PERSIST_FAILURE_LOGS="0",
        POD_NAME="demo-pod",
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-lc", "exit 5"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 5
    assert "Failure log capture disabled (PERSIST_FAILURE_LOGS=0)" in proc.stdout
    alert_call = alert_harness.recorded_args()
    expected_prefix = alert_module_call(
        wrapped_command_failure_alert_args("pod", "demo-pod", "demo-ns", 5)
    )
    assert len(alert_call) == 1
    assert alert_call[0].startswith(f"{expected_prefix} --details-file ")
    _assert_unique_cleaned_stderr_path(alert_call[0])
    assert (
        kubectl_log.read_text(encoding="utf-8")
        .strip()
        .startswith("--request-timeout=2s -n demo-ns get pod/demo-pod")
    )


def test_wrap_k8s_job_with_logging_ignores_removed_namespace_alias(
    tmp_path: Path,
) -> None:
    """Use the canonical default when only the removed ``NAMESPACE`` alias is set."""

    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    alert_harness = setup_alert_module_python_harness(tmp_path)
    kubectl_log = tmp_path / "kubectl.log"
    write_failing_target_lookup_kubectl_fake(alert_harness.executable.parent / "kubectl")
    env = alert_harness.env_with(
        KUBECTL_LOG=kubectl_log,
        NAMESPACE="removed-alias",
        PERSIST_FAILURE_LOGS="0",
        POD_NAME="demo-pod",
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-lc", "exit 5"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 5
    assert "Failure log capture disabled (PERSIST_FAILURE_LOGS=0)" in proc.stdout
    alert_call = alert_harness.recorded_args()
    expected_prefix = alert_module_call(
        wrapped_command_failure_alert_args("pod", "demo-pod", "ihv-cenic", 5)
    )
    assert len(alert_call) == 1
    assert alert_call[0].startswith(f"{expected_prefix} --details-file ")
    _assert_unique_cleaned_stderr_path(alert_call[0])
    assert (
        kubectl_log.read_text(encoding="utf-8")
        .strip()
        .startswith("--request-timeout=5s -n ihv-cenic get pod/demo-pod")
    )


def test_wrap_k8s_job_with_logging_retries_direct_kubectl_and_captures_stderr(
    tmp_path: Path,
) -> None:
    """Route direct kubectl jobs through bounded retry before alerting."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    attempts_file = tmp_path / "attempts"
    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "attempts=0\n"
        'if [[ -f "${KUBECTL_ATTEMPTS_FILE}" ]]; then\n'
        '    attempts="$(<"${KUBECTL_ATTEMPTS_FILE}")"\n'
        "fi\n"
        "attempts=$((attempts + 1))\n"
        'printf \'%s\\n\' "${attempts}" >"${KUBECTL_ATTEMPTS_FILE}"\n'
        'if ((attempts < 3)); then echo "temporary auth failure" >&2; exit 1; fi\n'
        "printf '%s\\n' \"$*\"\n",
    )
    env = os.environ.copy()
    env.update(
        {
            "KUBECTL_ATTEMPTS_FILE": str(attempts_file),
            "KUBECTL_RETRY_ATTEMPTS": "3",
            "KUBECTL_RETRY_DELAY_SECONDS": "0",
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
            "POD_NAME": "demo-pod",
            "RESOURCE_NAME": "demo-workload",
            "RESOURCE_TYPE": "deployment",
            "SEND_FAILURE_ALERTS": "0",
        }
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "kubectl", "get", "pods"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert attempts_file.read_text(encoding="utf-8").strip() == "3"
    assert "temporary auth failure" in proc.stderr
    assert "--request-timeout=30s get pods" in proc.stdout


def test_wrap_k8s_job_with_logging_refreshes_incluster_token_between_retries(
    tmp_path: Path,
) -> None:
    """Rebuild direct kubectl credentials from the current projected token each time."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    service_account_dir = tmp_path / "serviceaccount"
    service_account_dir.mkdir()
    token_path = service_account_dir / "token"
    token_path.write_text("first-token\n", encoding="utf-8")
    (service_account_dir / "ca.crt").write_text("test-ca\n", encoding="utf-8")
    (service_account_dir / "namespace").write_text("demo-ns\n", encoding="utf-8")
    kubectl_log = tmp_path / "kubectl.log"
    attempts_file = tmp_path / "attempts"
    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'printf \'%s\\n\' "$*" >>"${KUBECTL_LOG}"\n'
        'if [[ "${1:-}" == "config" ]]; then exit 0; fi\n'
        "attempts=0\n"
        'if [[ -f "${KUBECTL_ATTEMPTS_FILE}" ]]; then\n'
        '    attempts="$(<"${KUBECTL_ATTEMPTS_FILE}")"\n'
        "fi\n"
        "attempts=$((attempts + 1))\n"
        'printf \'%s\\n\' "${attempts}" >"${KUBECTL_ATTEMPTS_FILE}"\n'
        "if ((attempts == 1)); then\n"
        "    printf 'rotated-token\\n' >\"${KUBERNETES_SERVICEACCOUNT_DIR}/token\"\n"
        '    echo "expired credential" >&2\n'
        "    exit 1\n"
        "fi\n",
    )
    env = os.environ.copy()
    env.update(
        {
            "KUBECTL_ATTEMPTS_FILE": str(attempts_file),
            "KUBECTL_LOG": str(kubectl_log),
            "KUBECTL_RETRY_ATTEMPTS": "2",
            "KUBECTL_RETRY_DELAY_SECONDS": "0",
            "KUBERNETES_SERVICEACCOUNT_DIR": str(service_account_dir),
            "KUBERNETES_SERVICE_HOST": "10.0.0.1",
            "KUBERNETES_SERVICE_PORT_HTTPS": "443",
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
            "POD_NAME": "demo-pod",
            "RESOURCE_NAME": "demo-workload",
            "RESOURCE_TYPE": "deployment",
            "SEND_FAILURE_ALERTS": "0",
        }
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "kubectl", "get", "pods"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    kubectl_calls = kubectl_log.read_text(encoding="utf-8")
    assert "config set-credentials ihv-incluster --token=first-token" in kubectl_calls
    assert "config set-credentials ihv-incluster --token=rotated-token" in kubectl_calls
    assert kubectl_calls.count("--request-timeout=30s get pods") == 2
