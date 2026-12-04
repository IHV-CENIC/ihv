"""Contracts for data-protection CronJobs that run under a failure-logging wrapper."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import pytest
import yaml

from k8s.failure_logging import run_with_python_failure_logging as python_wrapper

ROOT = Path(__file__).resolve().parents[2]
RCLONE_SOURCE = (ROOT / "k8s/failure_logging/run_with_rclone_failure_logging.sh").read_text()


def _shell_number(pattern: str) -> int:
    match = re.search(pattern, RCLONE_SOURCE, re.MULTILINE)
    assert match is not None, pattern
    return int(match.group(1))


def _shell_default(variable: str) -> int:
    """Return the default that the rclone wrapper uses for one seconds setting."""
    return _shell_number(re.escape(f'seconds_or_default "${{{variable}:-}}" ') + r"([0-9]+)\)")


RCLONE_UPLOAD_LIMIT_SECONDS = _shell_default("FAILURE_LOG_UPLOAD_LIMIT_SECONDS")


@dataclass(frozen=True)
class Wrapper:
    """One failure-logging wrapper as a CronJob starts it, with its limits after SIGTERM."""

    prefix: tuple[str, ...]
    command_grace_seconds: int
    reader_wait_seconds: int


RCLONE = Wrapper(
    prefix=("/scripts/k8s/failure_logging/run_with_rclone_failure_logging.sh",),
    command_grace_seconds=_shell_default("FAILURE_LOG_TERM_GRACE_SECONDS"),
    reader_wait_seconds=_shell_number(r"^output_reader_wait_seconds=([0-9]+)$"),
)
PYTHON = Wrapper(
    prefix=("python", "-u", "-m", "k8s.failure_logging.run_with_python_failure_logging", "--"),
    command_grace_seconds=python_wrapper._DEFAULT_TERM_GRACE_SECONDS,
    # One wait after the command exits, and one more after the wrapper kills its group.
    reader_wait_seconds=int(2 * python_wrapper._OUTPUT_READER_WAIT_SECONDS),
)


class Wrapped(NamedTuple):
    """Where a wrapped CronJob lives and what its wrapper runs."""

    manifest: str
    wrapper: Wrapper
    command: tuple[str, ...]
    copy_uses_s3: bool


WRAPPED = {
    "chirpstack-archive-backup-east": Wrapped(
        "storage/k8s/chirpstack-archive-backup-east.yaml",
        RCLONE,
        ("/bin/ash", "-euc"),
        copy_uses_s3=True,
    ),
    "map-dagster-artifacts-east": Wrapped(
        "storage/k8s/dagster-artifacts-east.yaml",
        RCLONE,
        ("/bin/ash", "-euc"),
        copy_uses_s3=False,
    ),
    "qdrant-snapshot-east": Wrapped(
        "storage/k8s/qdrant-snapshot-east.yaml",
        PYTHON,
        ("python", "-u", "-c"),
        copy_uses_s3=False,
    ),
    "regional-s3-artifacts-central": Wrapped(
        "storage/k8s/regional-s3-artifacts.yaml",
        RCLONE,
        ("/bin/ash", "/opt/ihv/regional_s3_artifact_copy.sh"),
        copy_uses_s3=True,
    ),
    "regional-s3-artifacts-east": Wrapped(
        "storage/k8s/regional-s3-artifacts.yaml",
        RCLONE,
        ("/bin/ash", "/opt/ihv/regional_s3_artifact_copy.sh"),
        copy_uses_s3=True,
    ),
}
PYTHON_WRAPPED = sorted(name for name, row in WRAPPED.items() if row.wrapper is PYTHON)


def _pod(name: str) -> dict:
    """Return the Pod spec of one wrapped CronJob from its manifest."""
    manifest = WRAPPED[name].manifest
    for document in yaml.safe_load_all((ROOT / manifest).read_text()):
        if document and document["kind"] == "CronJob" and document["metadata"]["name"] == name:
            return document["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    raise AssertionError(f"{name} is not in {manifest}")


def _env(container: dict) -> dict:
    return {item["name"]: item for item in container.get("env", [])}


@pytest.mark.parametrize("name", sorted(WRAPPED))
def test_copy_runs_under_the_wrapper_as_the_main_process(name: str) -> None:
    """The wrapper is PID 1, so a Job deadline's SIGTERM reaches it and it uploads the log."""
    row = WRAPPED[name]
    pod = _pod(name)
    container = pod["containers"][0]

    assert container["command"] == [*row.wrapper.prefix, *row.command]
    installer = pod["initContainers"][0]
    assert installer["name"] == "install-runtime-scripts"
    scripts = installer["volumeMounts"][0]["name"]
    assert {"name": scripts, "mountPath": "/scripts", "readOnly": True} in container[
        "volumeMounts"
    ]


@pytest.mark.parametrize("name", sorted(WRAPPED))
def test_copy_names_its_bundle_and_sends_no_message(name: str) -> None:
    """The bundle lands under the CronJob's name in the West log bucket, with no alert."""
    env = _env(_pod(name)["containers"][0])

    assert env["SEND_FAILURE_ALERTS"]["value"] == "0"
    assert env["RESOURCE_TYPE"]["value"] == "job"
    assert env["RESOURCE_NAME"]["value"] == name
    assert env["POD_NAMESPACE"]["valueFrom"] == {
        "fieldRef": {"fieldPath": "metadata.namespace"}
    }
    assert env["LOG_S3_ENDPOINT_URL"]["valueFrom"] == {
        "secretKeyRef": {"name": "s3-credentials", "key": "S3_ENDPOINT_URL"}
    }
    assert "FAILURE_LOG_TERM_GRACE_SECONDS" not in env


@pytest.mark.parametrize("name", sorted(WRAPPED))
def test_copy_gives_the_wrapper_upload_credentials(name: str) -> None:
    """Without both keys the wrapper skips the upload, so a failure would leave no log."""
    container = _pod(name)["containers"][0]
    env = _env(container)
    whole_secret = {"secretRef": {"name": "s3-credentials"}} in container.get("envFrom", [])

    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        assert whole_secret or env[key]["valueFrom"] == {
            "secretKeyRef": {"name": "s3-credentials", "key": key}
        }


@pytest.mark.parametrize("name", sorted(WRAPPED))
def test_copy_hides_the_upload_keys_only_when_it_uses_no_s3(name: str) -> None:
    """A copy that uses no S3 runs without the keys. A copy that uses S3 keeps them."""
    container = _pod(name)["containers"][0]
    env = _env(container)
    copy_uses_s3 = WRAPPED[name].copy_uses_s3

    assert env.get("FAILURE_LOG_HIDE_S3_KEYS", {}).get("value") == (
        None if copy_uses_s3 else "1"
    )
    # The wrapper hides only the two keys. A whole-Secret import would leak the other entries.
    assert copy_uses_s3 or "envFrom" not in container


@pytest.mark.parametrize("name", PYTHON_WRAPPED)
def test_python_copy_imports_the_runtime_and_keeps_only_command_logs(name: str) -> None:
    """The Python wrapper loads from the copied runtime and saves the command's output only."""
    env = _env(_pod(name)["containers"][0])

    assert env["PYTHONPATH"]["value"] == "/scripts"
    assert env["PYTHONDONTWRITEBYTECODE"]["value"] == "1"
    assert env["PERSIST_COMMAND_LOGS_ONLY"]["value"] == "1"


@pytest.mark.parametrize("name", sorted(WRAPPED))
def test_copy_grace_period_holds_the_wrapper_budget(name: str) -> None:
    """Kubernetes waits long enough after SIGTERM for the command, readers, and upload."""
    wrapper = WRAPPED[name].wrapper
    pod = _pod(name)
    env = _env(pod["containers"][0])
    if wrapper is PYTHON:
        upload_seconds = int(env["PERSIST_HELPER_TIMEOUT_SECONDS"]["value"])
    else:
        upload_seconds = RCLONE_UPLOAD_LIMIT_SECONDS

    # The grace keeps no time for an alert, so alerts must stay off.
    assert env["SEND_FAILURE_ALERTS"]["value"] == "0"
    assert pod["terminationGracePeriodSeconds"] >= (
        wrapper.command_grace_seconds + wrapper.reader_wait_seconds + upload_seconds
    )
