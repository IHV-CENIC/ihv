"""Suspend one identified migration Job before terminating its database sessions."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import json
import subprocess
import time
from typing import Any

from ingestion.sensors.migration_sessions import migration_session_name


@dataclass(frozen=True)
class MigrationRun:
    """Preserve the Job and Pod identities captured before monitoring migration writes."""

    namespace: str
    job_name: str
    job_uid: str
    pod_name: str
    pod_uid: str
    image: str


def _kubectl(namespace: str, *arguments: str) -> dict[str, Any] | None:
    """Run one bounded tenant API operation and decode its optional JSON response."""

    result = subprocess.run(
        ["kubectl", "--request-timeout=15s", "-n", namespace, *arguments],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    return json.loads(result.stdout) if result.stdout.strip() else None


def _job(run: MigrationRun) -> dict[str, Any]:
    """Validate the recorded Job identity and its single-attempt migration command."""

    job = _kubectl(run.namespace, "get", "job", run.job_name, "-o", "json")
    if job is None or job["metadata"]["uid"] != run.job_uid:
        raise RuntimeError("Migration Job identity changed")
    spec = job["spec"]
    pod = spec["template"]["spec"]
    containers = pod["containers"]
    if (
        spec.get("backoffLimit") != 0
        or spec.get("parallelism", 1) != 1
        or spec.get("completions", 1) != 1
        or pod.get("restartPolicy") != "Never"
        or len(containers) != 1
        or containers[0]["image"] != run.image
        or containers[0].get("command") != ["python", "-m", "ingestion.sensors.migrate"]
    ):
        raise RuntimeError("Migration Job contract changed")
    identity = next(
        (
            item
            for item in containers[0].get("env", [])
            if item["name"] == "SENSOR_INGESTION_MIGRATION_POD_UID"
        ),
        None,
    )
    if (
        identity is None
        or identity.get("valueFrom", {}).get("fieldRef", {}).get("fieldPath") != "metadata.uid"
    ):
        raise RuntimeError("Migration Job has no Pod session identity")
    return job


def _pod(run: MigrationRun) -> dict[str, Any] | None:
    """Reject a replaced Pod or a Pod controlled by a different Job."""

    inventory = _kubectl(run.namespace, "get", "pods", "-o", "json")
    if inventory is None:
        raise RuntimeError("Migration Pod inventory is unavailable")
    for candidate in inventory["items"]:
        owned = any(
            owner.get("controller")
            and owner.get("kind") == "Job"
            and owner.get("uid") == run.job_uid
            for owner in candidate["metadata"].get("ownerReferences", [])
        )
        if owned and candidate["metadata"]["uid"] != run.pod_uid:
            raise RuntimeError("Migration Job has an unrecorded Pod")
    pod = _kubectl(
        run.namespace, "get", "pod", run.pod_name, "--ignore-not-found", "-o", "json"
    )
    if pod is not None and (
        pod["metadata"]["uid"] != run.pod_uid
        or not any(
            owner.get("controller") and owner["kind"] == "Job" and owner["uid"] == run.job_uid
            for owner in pod["metadata"].get("ownerReferences", [])
        )
    ):
        raise RuntimeError("Migration Pod identity changed")
    if pod is not None:
        containers = pod["spec"]["containers"]
        if (
            len(containers) != 1
            or containers[0]["image"] != run.image
            or containers[0].get("command") != ["python", "-m", "ingestion.sensors.migrate"]
        ):
            raise RuntimeError("Migration Pod contract changed")
    return pod


def abort_migration_run(
    run: MigrationRun,
    *,
    terminate_sessions: Callable[[str], tuple[int, ...]],
    verify_write: Callable[[], None],
    timeout_seconds: float = 90,
) -> tuple[int, ...]:
    """Stop the recorded Job, release its sessions, and confirm ingestion write recovery.

    Callers must retain identities from the created Job and its migration Pod. A failed
    write probe calls this function before propagating its original error. The suspended
    Job remains available for diagnosis and cannot start another Pod unless explicitly resumed.

    Callbacks must set their own connection, request, and query deadlines. The observation
    timeout does not interrupt a callback.

    Args:
        run: Immutable identities captured from the controlled migration run.
        terminate_sessions: Stop and verify sessions for this Pod UID in the target database.
        verify_write: Perform a committed ingestion write, or raise if recovery is unproven.
        timeout_seconds: Maximum time to observe the suspended Pod stopping.

    Returns:
        Database backend IDs stopped by the supplied session terminator.

    Raises:
        RuntimeError: A resource identity changes or suspension is lost.
        TimeoutError: The owned Pod does not stop within the observation window.
        Exception: API, session termination, or committed-write verification fails.
    """

    migration_session_name(run.pod_uid)
    job = _job(run)
    _pod(run)
    patch = [
        {"op": "test", "path": "/metadata/uid", "value": run.job_uid},
        {
            "op": "test",
            "path": "/metadata/resourceVersion",
            "value": job["metadata"]["resourceVersion"],
        },
        {"op": "add", "path": "/spec/suspend", "value": True},
    ]
    _kubectl(
        run.namespace,
        "patch",
        "job",
        run.job_name,
        "--type=json",
        "-p",
        json.dumps(patch),
        "-o",
        "json",
    )
    if not _job(run)["spec"].get("suspend"):
        raise RuntimeError("Migration Job suspension was not confirmed")
    _pod(run)
    stopped = terminate_sessions(run.pod_uid)
    deadline = time.monotonic() + timeout_seconds
    while True:
        if not _job(run)["spec"].get("suspend"):
            raise RuntimeError("Migration Job was resumed during abort")
        pod = _pod(run)
        if pod is None or pod.get("status", {}).get("phase") in {"Failed", "Succeeded"}:
            break
        if time.monotonic() >= deadline:
            raise TimeoutError("Suspended migration Pod has not stopped")
        time.sleep(1)
    # Recheck after the process exits, so a late connection cannot escape the first pass.
    stopped += terminate_sessions(run.pod_uid)
    verify_write()
    return tuple(dict.fromkeys(stopped))


def monitor_migration_run(
    run: MigrationRun,
    *,
    terminate_sessions: Callable[[str], tuple[int, ...]],
    verify_write: Callable[[], None],
    timeout_seconds: float = 720,
) -> None:
    """Observe the existing migration and abort it if an ingestion write fails.

    This function never creates or restarts a Job. Observation timeout leaves the same Job
    available for inspection. A write failure suspends the run and verifies recovery before
    propagating that failure. A terminal migration failure follows the same cleanup path.

    Callbacks must set their own connection, request, and query deadlines. The observation
    timeout does not interrupt a callback.

    Args:
        run: Identities recorded before monitoring the migration.
        terminate_sessions: Terminate and verify this Pod's sessions in the target database.
        verify_write: Perform a committed ingestion write, or raise on failure.
        timeout_seconds: Maximum observation window before returning an unresolved timeout.

    Raises:
        Exception: A write, cleanup, API, or identity check fails.
        RuntimeError: The migration Job reports a terminal failure.
        TimeoutError: The existing Job remains incomplete after the observation window.
    """

    deadline = time.monotonic() + timeout_seconds
    while True:
        job = _job(run)
        _pod(run)
        try:
            verify_write()
        except Exception:
            abort_migration_run(
                run, terminate_sessions=terminate_sessions, verify_write=verify_write
            )
            raise
        conditions = {
            item["type"]: item["status"]
            for item in job.get("status", {}).get("conditions", [])
        }
        if conditions.get("Failed") == "True":
            abort_migration_run(
                run, terminate_sessions=terminate_sessions, verify_write=verify_write
            )
            raise RuntimeError("Migration Job failed and was stopped")
        if conditions.get("Complete") == "True":
            return
        if time.monotonic() >= deadline:
            raise TimeoutError("Migration remains incomplete; observe the existing Job")
        time.sleep(1)
