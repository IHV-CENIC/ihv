"""Contracts for data-protection CronJobs that run under a failure-logging wrapper."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
RCLONE_WRAPPER = "/scripts/k8s/failure_logging/run_with_rclone_failure_logging.sh"
# The wrapper waits FAILURE_LOG_TERM_GRACE_SECONDS (default 10) for the command after SIGTERM,
# then up to 2 seconds for its output readers, and then uploads the bundle.
COMMAND_GRACE_SECONDS = 10
READER_WAIT_SECONDS = 2
UPLOAD_BUDGET_SECONDS = 30

# CronJob name -> (manifest, the shell command that the wrapper runs).
RCLONE_WRAPPED = {
    "chirpstack-archive-backup-east": (
        "storage/k8s/chirpstack-archive-backup-east.yaml",
        ["/bin/ash", "-euc"],
    ),
}


def _pod(name: str) -> dict:
    """Return the Pod spec of one wrapped CronJob from its manifest."""
    manifest = RCLONE_WRAPPED[name][0]
    for document in yaml.safe_load_all((ROOT / manifest).read_text()):
        if document and document["kind"] == "CronJob" and document["metadata"]["name"] == name:
            return document["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    raise AssertionError(f"{name} is not in {manifest}")


def _env(container: dict) -> dict:
    return {item["name"]: item for item in container.get("env", [])}


@pytest.mark.parametrize("name", sorted(RCLONE_WRAPPED))
def test_rclone_copy_runs_under_the_wrapper_as_the_main_process(name: str) -> None:
    """The wrapper is PID 1, so a Job deadline's SIGTERM reaches it and it uploads the log."""
    pod = _pod(name)
    container = pod["containers"][0]

    assert container["command"] == [RCLONE_WRAPPER, *RCLONE_WRAPPED[name][1]]
    assert (ROOT / RCLONE_WRAPPER.removeprefix("/scripts/")).is_file()
    installer = pod["initContainers"][0]
    assert installer["name"] == "install-runtime-scripts"
    scripts = installer["volumeMounts"][0]["name"]
    assert {"name": scripts, "mountPath": "/scripts", "readOnly": True} in container[
        "volumeMounts"
    ]


@pytest.mark.parametrize("name", sorted(RCLONE_WRAPPED))
def test_rclone_copy_names_its_bundle_and_sends_no_message(name: str) -> None:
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


@pytest.mark.parametrize("name", sorted(RCLONE_WRAPPED))
def test_rclone_copy_grace_period_holds_the_wrapper_budget(name: str) -> None:
    """Kubernetes waits long enough after SIGTERM for the command, readers, and upload."""
    assert _pod(name)["terminationGracePeriodSeconds"] >= (
        COMMAND_GRACE_SECONDS + READER_WAIT_SECONDS + UPLOAD_BUDGET_SECONDS
    )
