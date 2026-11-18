"""Boundary coverage for the dedicated failure-log S3 endpoint setting."""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml

from tests.support.shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_MANIFESTS = (
    "ingestion/dagster/k8s/dagster-run-pod-health.yaml",
    "ingestion/sorter/k8s/sort-unsorted-cronjob.yaml",
    "ingestion/sorter/k8s/sort-unsorted-job.yaml",
    "notebooks/k8s/failure-log-validation-python-rclone.jobs.yaml",
    "notebooks/k8s/jhub-hub-restart.yaml",
    "storage/k8s/s3-to-cephfs-cronjob.yaml",
)
FAILURE_LOG_OWNERS = (
    "k8s/failure_logging/check_failure_logs_s3.sh",
    "k8s/failure_logging/failure_log_upload.py",
    "k8s/failure_logging/failure_log_upload_settings.py",
    "k8s/failure_logging/persist_k8s_failure_logs.sh",
    "k8s/failure_logging/run_with_rclone_failure_logging.sh",
)


@pytest.mark.parametrize(
    ("endpoint", "incluster", "override", "expected"),
    [
        ("http://rook-ceph-rgw-nautiluss3.rook", False, "", "https://s3-west.nrp-nautilus.io"),
        (
            "http://rook-ceph-rgw-nautiluss3.rook.svc.cluster.local:80/",
            False,
            "",
            "https://s3-west.nrp-nautilus.io",
        ),
        (
            "http://rook-ceph-rgw-nautiluss3.rook",
            True,
            "",
            "http://rook-ceph-rgw-nautiluss3.rook",
        ),
        ("https://custom.example.test", False, "", "https://custom.example.test"),
        ("http://unrelated.rook", False, "", "http://unrelated.rook"),
        (
            "http://rook-ceph-rgw-nautiluss3.rook",
            False,
            "https://override.example.test",
            "https://override.example.test",
        ),
    ],
)
def test_external_diagnostics_select_public_peer_only_for_known_secret_endpoint(
    tmp_path, endpoint, incluster, override, expected
):
    """Retain explicit endpoints and in-cluster routing while repairing local uploads."""
    import base64

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    encoded = base64.b64encode(endpoint.encode()).decode()
    write_executable(fake_bin / "kubectl", f"#!/bin/sh\nprintf '%s' '{encoded}'\n")
    env = {
        "PATH": f"{fake_bin}:/usr/bin:/bin",
        "AWS_ACCESS_KEY_ID": "synthetic",
        "AWS_SECRET_ACCESS_KEY": "synthetic",
        "LOG_S3_ENDPOINT_URL": override,
    }
    if incluster:
        env["KUBERNETES_SERVICE_HOST"] = "10.0.0.1"
    result = subprocess.run(
        [
            "bash",
            "-c",
            'source "$1"; failure_log_load_k8s_s3_credentials demo-ns; '
            'printf "%s" "$LOG_S3_ENDPOINT_URL"',
            "bash",
            str(REPO_ROOT / "k8s/failure_logging/failure_log_k8s_credentials.sh"),
        ],
        env=env,
        text=True,
        capture_output=True,
        check=True,
    )
    assert result.stdout == expected


def _containers(value: object) -> Iterator[dict[str, object]]:
    """Yield every Kubernetes container mapping nested in parsed manifest data."""

    if isinstance(value, dict):
        containers = value.get("containers")
        if isinstance(containers, list):
            for container in containers:
                if isinstance(container, dict):
                    yield container
        for child in value.values():
            yield from _containers(child)
    elif isinstance(value, list):
        for child in value:
            yield from _containers(child)


def _uses_failure_log_wrapper(container: dict[str, object]) -> bool:
    """Return whether one container invokes a Python or rclone failure-log wrapper."""

    command = container.get("command", [])
    if not isinstance(command, list):
        return False
    return any(
        isinstance(argument, str) and "run_with_" in argument and "failure_logging" in argument
        for argument in command
    )


def test_failure_log_wrappers_map_the_dedicated_endpoint_from_the_s3_secret() -> None:
    """Keep each deployed wrapper independent of the generic S3 endpoint name."""

    wrapper_count = 0
    for relative_path in RUNTIME_MANIFESTS:
        documents = yaml.safe_load_all((REPO_ROOT / relative_path).read_text(encoding="utf-8"))
        for container in _containers(list(documents)):
            if not _uses_failure_log_wrapper(container):
                continue
            wrapper_count += 1
            environment = {
                item["name"]: item
                for item in container.get("env", [])
                if isinstance(item, dict) and isinstance(item.get("name"), str)
            }
            endpoint = environment["LOG_S3_ENDPOINT_URL"]
            secret_ref = endpoint["valueFrom"]["secretKeyRef"]
            assert secret_ref["key"] == "S3_ENDPOINT_URL"

    assert wrapper_count == 8


def test_failure_log_owners_do_not_read_generic_s3_environment_names() -> None:
    """Keep failure-log configuration independent of generic S3 environment names."""

    generic_settings = (
        re.compile(r"(?<!LOG_)S3_BUCKET"),
        re.compile(r"(?<!LOG_)S3_ENDPOINT_URL"),
    )
    for relative_path in FAILURE_LOG_OWNERS:
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        for generic_setting in generic_settings:
            assert generic_setting.search(source) is None, relative_path


def test_manual_failure_log_inspection_reuses_the_shared_credential_owner() -> None:
    """Keep manual S3 inspection aligned with capture credential loading semantics."""

    source = (REPO_ROOT / "k8s/failure_logging/check_failure_logs_s3.sh").read_text(
        encoding="utf-8"
    )

    assert 'source "${script_dir}/failure_log_k8s_credentials.sh"' in source
    assert "failure_log_load_k8s_s3_credentials" in source
    assert "_b64dec()" not in source


@pytest.mark.parametrize("busybox_flags", [False, True])
def test_shared_credential_owner_maps_the_secret_endpoint_to_the_log_setting(
    tmp_path: Path,
    busybox_flags: bool,
) -> None:
    """Load the Secret endpoint into the failure-log namespace, not the generic one."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env bash\n"
        'case "$*" in\n'
        "  *AWS_ACCESS_KEY_ID*) printf 'ZGVtby1hY2Nlc3M=' ;;\n"
        "  *AWS_SECRET_ACCESS_KEY*) printf 'ZGVtby1zZWNyZXQ=' ;;\n"
        "  *S3_ENDPOINT_URL*) printf 'aHR0cHM6Ly9sb2dzLmV4YW1wbGUudGVzdA==' ;;\n"
        "esac\n",
    )
    if busybox_flags:
        write_executable(
            fake_bin / "base64",
            f"#!{sys.executable}\n"
            "import base64, sys\n"
            "if sys.argv[1:] != ['-d']:\n"
            "    raise SystemExit(2)\n"
            "sys.stdout.buffer.write(base64.b64decode(sys.stdin.buffer.read()))\n",
        )
    credentials = REPO_ROOT / "k8s/failure_logging/failure_log_k8s_credentials.sh"
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin"}

    proc = subprocess.run(
        [
            "bash",
            "-c",
            'source "$1"; failure_log_load_k8s_s3_credentials demo-ns; '
            'printf "%s|%s|%s" "$AWS_ACCESS_KEY_ID" "$AWS_SECRET_ACCESS_KEY" '
            '"$LOG_S3_ENDPOINT_URL"',
            "bash",
            str(credentials),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "demo-access|demo-secret|https://logs.example.test"
