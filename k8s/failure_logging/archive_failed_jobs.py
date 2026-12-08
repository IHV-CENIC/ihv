"""Archive newly failed Jobs with their Pods, logs, and events before the cluster removes them.

NRP removes finished Pods within hours, and Kubernetes keeps events for about one hour. A Job
that fails before its container starts, or that runs without the failure-logging wrapper, would
otherwise leave nothing to trace. Each run reads the Jobs that have a failure state within the
look-back window. Each failure state gets one bundle folder beneath the failure-log prefix.

A failure condition is one kind of failure state. Kubernetes sets ``FailureTarget`` when it
starts to stop a failed Job's Pods and ``Failed`` after they stop. The folder name is the
condition time. A run that sees both conditions archives only ``Failed``.

A failed-Pod count is the other kind. A Job whose retry runs or completed after a failed Pod
has no failure condition, but Kubernetes counts its failed Pods. The folder name is the Job
creation time and the count, so each count that a run sees gets its own folder. Such a Job
stays in the window while it runs and for one window length after Kubernetes sets its
``Complete`` condition.

Each bundle folder gets a completion marker last, and later runs skip a folder that has one.
The sweeper changes nothing in Kubernetes. It cannot archive a Job that is deleted before the
next run. A Pod that is deleted before the next run keeps only its events. The failure-logging
wrapper keeps the command output of a wrapped Job.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Iterator
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import tempfile
from typing import Any, Protocol

from common.values.time_helpers import parse_aware_rfc3339_utc
from k8s.failure_logging.failure_log_upload import S3Uploader
from k8s.failure_logging.failure_log_upload_settings import FailureLogUploadSettings
from k8s.failure_logging.k8s_failure_capture import capture_workload_bundle
from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient

# The alert capture path writes the same marker and receipt, so its archive lookup can reuse a
# sweeper bundle. That lookup reads only folders named by a time alone, so it never reuses the
# folder of a failed-Pod count. The sweeper checks only its own folders, so a Splat Job failure
# that both paths capture keeps two bundles.
COMPLETION_MARKER = "capture-complete.json"
_FOLDER_TIME = "%Y%m%dT%H%M%SZ"
# Kubernetes keeps at most 58 characters of a generated-name prefix and adds 5 random ones.
_PREFIX_LIMIT = 58


class _Store(Protocol):
    def read_object(self, object_key: str, *, maximum: int) -> bytes | None: ...

    def upload_directory(self, directory: Path, prefix: str) -> None: ...

    def upload_file(self, path: Path, object_key: str) -> None: ...


def _failure_time(job: dict[str, Any]) -> datetime | None:
    """Return the time of the latest failure state: ``Failed``, else ``FailureTarget``."""
    times = {
        condition["type"]: condition["lastTransitionTime"]
        for condition in job.get("status", {}).get("conditions", [])
        if condition.get("type") in {"Failed", "FailureTarget"}
        and condition.get("status") == "True"
    }
    time = times.get("Failed") or times.get("FailureTarget")
    return None if time is None else parse_aware_rfc3339_utc(time)


def _failure_state(job: dict[str, Any], now: datetime) -> tuple[datetime, str] | None:
    """Return the time and the bundle folder of the Job's latest failure state, if it has one.

    A failure condition gives both. A Job with failed Pods but no failure condition uses its
    ``completionTime``, or ``now`` while it runs. Its folder name holds the Job creation time
    and the failed-Pod count, so each count that a run sees gets its own folder.
    """
    failed_at = _failure_time(job)
    if failed_at is not None:
        return failed_at, failed_at.strftime(_FOLDER_TIME)
    status = job.get("status", {})
    failed_pods = status.get("failed", 0)
    if not failed_pods:
        return None
    completed = status.get("completionTime")
    state_time = now if completed is None else parse_aware_rfc3339_utc(completed)
    return state_time, f"{_created(job).strftime(_FOLDER_TIME)}-failed-pods-{failed_pods}"


def select_jobs(
    jobs: Iterable[dict[str, Any]], now: datetime, window: timedelta
) -> list[tuple[dict[str, Any], str]]:
    """Return each Job with a failure state within the window, with its bundle folder."""
    selected = []
    for job in jobs:
        state = _failure_state(job, now)
        if state is None:
            continue
        state_time, folder = state
        if now - state_time <= window:
            selected.append((job, folder))
    return selected


def _items(client: KubernetesServiceAccountClient, path: str) -> Iterator[dict[str, Any]]:
    """Read every item of a namespace listing in pages of 100."""
    query = {"limit": "100"}
    while True:
        page = client.request(path, query=query)
        yield from page["items"]
        token = page["metadata"].get("continue")
        if not token:
            return
        query = {"limit": "100", "continue": token}


def failed_jobs(
    client: KubernetesServiceAccountClient, namespace: str, now: datetime, window: timedelta
) -> list[tuple[dict[str, Any], str]]:
    """Return each namespace Job with a failure state in the window, with its bundle folder.

    It reads the Jobs one listing page at a time.
    """
    # Hundreds of retained Jobs make one full listing tens of megabytes.
    return select_jobs(
        _items(client, f"/apis/batch/v1/namespaces/{namespace}/jobs"), now, window
    )


def _generated_pod_name(job: dict[str, Any], pod_name: str) -> bool:
    """Check a Pod name against the names that the Job controller generates for the Job."""
    base, suffix = pod_name[:-5], pod_name[-5:]
    if re.fullmatch(r"[a-z0-9]{5}", suffix) is None:
        return False
    name = job["metadata"]["name"]
    if job.get("spec", {}).get("completionMode") != "Indexed":
        # The API server shortens the "<job>-" prefix.
        return base == f"{name}-"[:_PREFIX_LIMIT]
    # The Job controller keeps "-<index>-" whole and shortens the Job name.
    index = re.fullmatch(r".*(-\d+-)", base)
    if index is None:
        return False
    tag = index[1]
    return base == name[: _PREFIX_LIMIT - len(tag)] + tag


def _created(item: dict[str, Any]) -> datetime:
    return parse_aware_rfc3339_utc(item["metadata"]["creationTimestamp"])


def related_events(
    events: list[dict[str, Any]], job: dict[str, Any], pod_uids: set[str]
) -> list[dict[str, Any]]:
    """Return events of the Job and its Pods, including Pods that no longer exist.

    A deleted Pod is known only by its generated name. An event that matches only by name must
    be no older than the Job, which excludes the Pods of an earlier Job with the same name.
    """
    uids = {job["metadata"]["uid"], *pod_uids}
    created = _created(job)
    related = []
    for event in events:
        target = event.get("involvedObject") or {}
        if target.get("uid") in uids or (
            target.get("kind") == "Pod"
            and _generated_pod_name(job, target.get("name", ""))
            and _created(event) >= created
        ):
            related.append(event)
    return related


def _archive_job(
    client: KubernetesServiceAccountClient,
    store: _Store,
    settings: FailureLogUploadSettings,
    namespace: str,
    job: dict[str, Any],
    prefix: str,
    events: list[dict[str, Any]],
    *,
    tail: int,
) -> str:
    """Upload one failure bundle and then its completion marker. Return the bundle location."""
    name, uid = job["metadata"]["name"], job["metadata"]["uid"]
    receipt = {
        "s3_prefix": f"s3://{settings.bucket}/{prefix}/",
        "status": "resources_captured",
    }
    with tempfile.TemporaryDirectory(prefix="ihv-failed-job.") as directory:
        bundle = Path(directory)
        try:
            captured = capture_workload_bundle(
                client,
                bundle,
                namespace,
                resource_type="job",
                resource_name=name,
                tail_lines=tail,
                expected_job_uid=uid,
            )
        except KubernetesApiError as error:
            if error.status_code != 404:
                raise
            captured = False
        if not captured:
            # The Job was deleted or replaced after the listing. Keep the listed copy.
            receipt["status"] = "resource_missing_outcome_unknown"
            (bundle / "job.json").write_text(json.dumps(job, indent=2) + "\n")
        pods_file = bundle / "pods.json"
        pods = json.loads(pods_file.read_text())["items"] if pods_file.exists() else []
        pod_uids = {pod["metadata"]["uid"] for pod in pods}
        (bundle / "events.json").write_text(
            json.dumps(related_events(events, job, pod_uids), indent=2) + "\n"
        )
        store.upload_directory(bundle, prefix)
        complete = bundle / COMPLETION_MARKER
        complete.write_text(json.dumps(receipt) + "\n")
        store.upload_file(complete, f"{prefix}/{COMPLETION_MARKER}")
    return receipt["s3_prefix"]


def archive_jobs(
    client: KubernetesServiceAccountClient,
    store: _Store,
    settings: FailureLogUploadSettings,
    namespace: str,
    selected: list[tuple[dict[str, Any], str]],
    *,
    tail: int,
) -> int:
    """Archive each failure state once, continue past individual errors, and count the errors.

    The namespace events are listed only when a bundle folder still has no completion marker.
    """
    errors = 0
    events: list[dict[str, Any]] | None = None
    for job, folder in selected:
        name = job["metadata"]["name"]
        prefix = settings.object_prefix("job", namespace, name, folder)
        try:
            if store.read_object(f"{prefix}/{COMPLETION_MARKER}", maximum=4096) is not None:
                continue
            if events is None:
                events = list(_items(client, f"/api/v1/namespaces/{namespace}/events"))
            location = _archive_job(
                client, store, settings, namespace, job, prefix, events, tail=tail
            )
        except Exception as error:  # noqa: BLE001 - one bad Job must not hide the others.
            errors += 1
            print(f"Could not archive Job {name}: {error}", file=sys.stderr, flush=True)
        else:
            print(f"Archived Job {name} to {location}", flush=True)
    return errors


def main(argv: list[str] | None = None) -> int:
    """Archive each namespace's newly failed Jobs and report a failed run with exit code 1."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--namespace",
        action="append",
        dest="namespaces",
        help="Namespace to sweep. Repeat it for more namespaces. The default is ihv-cenic.",
    )
    # One day covers a sweeper outage. Completion markers make repeat checks one S3 read each.
    parser.add_argument("--window-minutes", type=int, default=1440)
    parser.add_argument("--tail", type=int, default=2000)
    args = parser.parse_args(argv)

    settings = FailureLogUploadSettings.from_environment()
    settings.require_credentials()
    store = S3Uploader(
        endpoint_url=settings.endpoint_url,
        bucket=settings.bucket,
        access_key_id=settings.access_key_id,
        secret_access_key=settings.secret_access_key,
        region=settings.region,
    )
    client = KubernetesServiceAccountClient.from_environment()
    errors = 0
    for namespace in args.namespaces or ["ihv-cenic"]:
        try:
            selected = failed_jobs(
                client,
                namespace,
                datetime.now(timezone.utc),
                timedelta(minutes=args.window_minutes),
            )
        except Exception as error:  # noqa: BLE001 - one namespace must not hide the others.
            errors += 1
            print(f"Could not list Jobs in {namespace}: {error}", file=sys.stderr, flush=True)
            continue
        print(
            f"{namespace}: {len(selected)} Job failure states within the look-back window.",
            flush=True,
        )
        errors += archive_jobs(client, store, settings, namespace, selected, tail=args.tail)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
