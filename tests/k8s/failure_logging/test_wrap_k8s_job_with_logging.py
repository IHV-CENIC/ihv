"""Regression coverage for the Kubernetes failure-log wrapper script."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.support.failure_logging_test_support import (
    alert_module_call,
    setup_alert_module_python_harness,
    wrapped_command_failure_alert_args,
    wrapped_command_ok_alert_args,
)
from tests.support.failure_log_kubectl_test_support import (
    ControllerFailureLogKubectlFake,
    write_current_pod_job_lookup_kubectl_fake,
    write_controller_failure_log_kubectl_fake,
    write_failing_target_lookup_kubectl_fake,
)
from tests.support.failure_log_s3_test_support import setup_fake_s3_failure_log_harness
from tests.support.shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[3]


def _assert_unique_cleaned_stderr_path(alert_call: str) -> None:
    """Require a portable unique stderr path that the wrapper removed on exit."""

    arguments = shlex.split(alert_call)
    details_index = arguments.index("--details-file")
    details_path = Path(arguments[details_index + 1])
    assert details_path.name.startswith("ihv-wrapped-command.")
    assert "XXXXXX" not in details_path.name
    assert not details_path.exists()


def test_wrap_k8s_job_uses_the_job_resolution_helper() -> None:
    """Keep wrappers on direct helper boundaries."""

    wrapper_source = (
        REPO_ROOT / "k8s/failure_logging/wrap_k8s_job_with_logging.sh"
    ).read_text(encoding="utf-8")
    alert_common_source = (
        REPO_ROOT / "k8s/failure_logging/failure_logging_path_common.sh"
    ).read_text(encoding="utf-8")
    job_common_source = (
        REPO_ROOT / "k8s/failure_logging/job_failure_logging_common.sh"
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
    assert "PERSIST_K8S_LOGS_HELPER" not in wrapper_source + job_common_source
    assert bounded_lookup in job_common_source
    assert unique_stderr_template in wrapper_source
    assert "ihv-wrapped-command.XXXXXX.stderr" not in wrapper_source
    assert "FAILURE_ALERT_HELPER" not in wrapper_source + alert_common_source
    assert "failure_log_run_alert_target" not in alert_common_source
    assert "-m k8s.alerting.send_failure_alert" in alert_common_source


def test_wrap_k8s_job_with_logging_targets_explicit_workload(tmp_path: Path) -> None:
    """Persist logs for an explicitly configured workload resource on command failure."""
    wrapper = REPO_ROOT / "k8s/failure_logging/wrap_k8s_job_with_logging.sh"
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
    wrapper = REPO_ROOT / "k8s/failure_logging/wrap_k8s_job_with_logging.sh"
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
    wrapper = REPO_ROOT / "k8s/failure_logging/wrap_k8s_job_with_logging.sh"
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


@pytest.mark.parametrize(
    "alias_environment,namespace,request_timeout",
    [
        pytest.param(
            {
                "FAILURE_LOG_TARGET_REQUEST_TIMEOUT": "2s",
                "K8S_NAMESPACE": "demo-ns",
                "JOB_NAME": "removed-alias",
            },
            "demo-ns",
            "2s",
            id="job-name",
        ),
        pytest.param({"NAMESPACE": "removed-alias"}, "ihv-cenic", "5s", id="namespace"),
    ],
)
def test_wrap_k8s_job_with_logging_ignores_removed_aliases(
    tmp_path: Path,
    alias_environment: dict[str, str],
    namespace: str,
    request_timeout: str,
) -> None:
    """Ignore each removed compatibility alias and keep the canonical variable.

    The ``job-name`` case proves ``JOB_NAME`` never stands in for ``RESOURCE_NAME``.
    The ``namespace`` case proves a lone ``NAMESPACE`` leaves the canonical default.
    """

    wrapper = REPO_ROOT / "k8s/failure_logging/wrap_k8s_job_with_logging.sh"
    alert_harness = setup_alert_module_python_harness(tmp_path)
    kubectl_log = tmp_path / "kubectl.log"
    write_failing_target_lookup_kubectl_fake(alert_harness.executable.parent / "kubectl")
    env = alert_harness.env_with(
        KUBECTL_LOG=kubectl_log,
        PERSIST_FAILURE_LOGS="0",
        POD_NAME="demo-pod",
        **alias_environment,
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
        wrapped_command_failure_alert_args("pod", "demo-pod", namespace, 5)
    )
    assert len(alert_call) == 1
    assert alert_call[0].startswith(f"{expected_prefix} --details-file ")
    _assert_unique_cleaned_stderr_path(alert_call[0])
    assert (
        kubectl_log.read_text(encoding="utf-8")
        .strip()
        .startswith(f"--request-timeout={request_timeout} -n {namespace} get pod/demo-pod")
    )


@pytest.mark.parametrize(
    "script,exit_code,alert_details_text",
    [
        pytest.param(
            "echo last stderr line >&2; exit 5", 5, "last stderr line\n", id="failure"
        ),
        pytest.param("echo last stderr line >&2", 0, None, id="success"),
    ],
)
def test_wrap_k8s_job_with_logging_alerts_after_its_stderr_copy_ends(
    tmp_path: Path,
    script: str,
    exit_code: int,
    alert_details_text: str | None,
) -> None:
    """The wrapper waits for its stderr copy, so the alert reads all of it and no file stays.

    A slow ``tee`` makes the race certain. A wrapper that does not wait sends the failure alert
    with an empty details file. On each exit path, ``tee`` then makes the file again after the
    EXIT trap removed it. A success sends no details file.
    """

    wrapper = REPO_ROOT / "k8s/failure_logging/wrap_k8s_job_with_logging.sh"
    real_tee = shutil.which("tee")
    assert real_tee is not None
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(
        fake_bin / "tee",
        f'#!/usr/bin/env bash\nsleep 1\nexec {shlex.quote(real_tee)} "$@"\n',
    )
    write_executable(
        fake_bin / "python3",
        "#!/usr/bin/env bash\n"
        "while (($#)); do\n"
        '    if [[ "$1" == --details-file ]]; then cat "$2" >"${ALERT_DETAILS_COPY}"; fi\n'
        "    shift\n"
        "done\n",
    )
    alert_details = tmp_path / "alert-details.txt"
    wrapper_tmp = tmp_path / "tmp"
    wrapper_tmp.mkdir()
    env = os.environ.copy()
    env.update(
        {
            "ALERT_DETAILS_COPY": str(alert_details),
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
            "PERSIST_FAILURE_LOGS": "0",
            "RESOURCE_NAME": "demo-workload",
            "RESOURCE_TYPE": "deployment",
            "SEND_FAILURE_ALERTS": "1",
            "TMPDIR": str(wrapper_tmp),
        }
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-c", script],
        check=False,
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )

    assert proc.returncode == exit_code, proc.stderr
    assert "last stderr line" in proc.stderr
    if alert_details_text is None:
        assert not alert_details.exists()
    else:
        assert alert_details.read_text(encoding="utf-8") == alert_details_text
    assert list(wrapper_tmp.iterdir()) == []


def test_wrap_k8s_job_with_logging_retries_direct_kubectl_and_captures_stderr(
    tmp_path: Path,
) -> None:
    """Route direct kubectl jobs through bounded retry before alerting."""
    wrapper = REPO_ROOT / "k8s/failure_logging/wrap_k8s_job_with_logging.sh"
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
    wrapper = REPO_ROOT / "k8s/failure_logging/wrap_k8s_job_with_logging.sh"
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
