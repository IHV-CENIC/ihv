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

A time-out, a lost connection, or a busy server can stop one Job's archive or one namespace
listing. That Job gets one more attempt after the other Jobs of its namespace. The listing
gets its one more attempt before the namespace's Jobs. Each more attempt waits a short pause
first. No more attempt starts after the run's retry time, so the run stays inside its Pod
deadline. Only the errors left after the attempts fail the run.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path
import socket
import ssl
import sys
import tempfile
import time
from typing import Any, Protocol
import urllib.error

from common.values.time_helpers import parse_aware_rfc3339_utc
from k8s.failure_logging.failure_log_upload import (
    COMPLETION_MARKER,
    BundleStore,
    S3Uploader,
    bundle_receipt,
    publish_bundle,
)
from k8s.failure_logging.failure_log_upload_settings import FailureLogUploadSettings
from k8s.failure_logging.k8s_failure_capture import (
    capture_workload_bundle,
    list_items,
    write_bundle_file,
    write_job_events,
)
from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient

# The alert capture path writes the same marker and receipt through ``publish_bundle``, so its
# archive lookup can reuse a sweeper bundle. That lookup reads only folders named by a time
# alone, so it never reuses the folder of a failed-Pod count. The sweeper checks only its own
# folders, so a Splat Job failure that both paths capture keeps two bundles.
_FOLDER_TIME = "%Y%m%dT%H%M%SZ"
# No more attempt starts after this many seconds of a run. One S3 time-out takes 60 seconds,
# and the Pod deadline of the CronJob is 840 seconds.
RETRY_WINDOW_SECONDS = 420
RETRY_PAUSE_SECONDS = 5
# Each run reads the marker of each failure state in its window. On December 27 and 28 the
# reads of two markers took more than 5 seconds in 3 of about 130 runs, and failed each run.
MARKER_READ_TIMEOUT_SECONDS = 30.0
_BUSY_STATUS = frozenset({429, 500, 502, 503, 504})
_TRANSIENT_FAULTS = (TimeoutError, ConnectionError, ssl.SSLEOFError)


class _Store(BundleStore, Protocol):
    def read_object(
        self, object_key: str, *, maximum: int, timeout: float = ...
    ) -> bytes | None: ...


def _is_transient(error: BaseException) -> bool:
    """Return whether a later attempt can pass: a time-out, a lost link, or a busy server.

    A resolver that gives no answer in time (``EAI_AGAIN``) is a time-out too. A name that does
    not resolve is not.
    """
    if isinstance(error, KubernetesApiError):
        return error.status_code in _BUSY_STATUS
    if isinstance(error, urllib.error.HTTPError):
        return error.code in _BUSY_STATUS
    if isinstance(error, urllib.error.URLError):
        reason = error.reason
        if isinstance(reason, socket.gaierror):
            return reason.errno == socket.EAI_AGAIN
        return isinstance(reason, _TRANSIENT_FAULTS)
    return isinstance(error, _TRANSIENT_FAULTS)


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


def failure_state(job: dict[str, Any], now: datetime) -> tuple[datetime, str] | None:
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
    created = parse_aware_rfc3339_utc(job["metadata"]["creationTimestamp"])
    return state_time, f"{created.strftime(_FOLDER_TIME)}-failed-pods-{failed_pods}"


def select_jobs(
    jobs: Iterable[dict[str, Any]], now: datetime, window: timedelta
) -> list[tuple[dict[str, Any], str]]:
    """Return each Job with a failure state within the window, with its bundle folder."""
    selected = []
    for job in jobs:
        state = failure_state(job, now)
        if state is None:
            continue
        state_time, folder = state
        if now - state_time <= window:
            selected.append((job, folder))
    return selected


def failed_jobs(
    client: KubernetesServiceAccountClient, namespace: str, now: datetime, window: timedelta
) -> list[tuple[dict[str, Any], str]]:
    """Return each namespace Job with a failure state in the window, with its bundle folder.

    It reads the Jobs one listing page at a time.
    """
    # Hundreds of retained Jobs make one full listing tens of megabytes.
    return select_jobs(
        list_items(client, f"/apis/batch/v1/namespaces/{namespace}/jobs"), now, window
    )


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
    receipt = bundle_receipt(settings.bucket, prefix)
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
            write_bundle_file(bundle, "job.json", job)
        write_job_events(bundle, job, events)
        publish_bundle(store, bundle, prefix, receipt)
    return receipt["s3_prefix"]


def archive_jobs(
    client: KubernetesServiceAccountClient,
    store: _Store,
    settings: FailureLogUploadSettings,
    namespace: str,
    selected: list[tuple[dict[str, Any], str]],
    *,
    tail: int,
    retry_until: float = float("inf"),
) -> int:
    """Archive each failure state once, continue past individual errors, and count the errors.

    A Job that a transient error stopped gets one more attempt after the other Jobs, when
    ``time.monotonic()`` is still before ``retry_until``. The count holds only the errors left
    after that attempt. The namespace events are listed only when a bundle folder still has no
    completion marker.
    """
    events: list[dict[str, Any]] | None = None

    def attempt(job: dict[str, Any], folder: str) -> BaseException | None:
        nonlocal events
        name = job["metadata"]["name"]
        prefix = settings.object_prefix("job", namespace, name, folder)
        try:
            marker = store.read_object(
                f"{prefix}/{COMPLETION_MARKER}",
                maximum=4096,
                timeout=MARKER_READ_TIMEOUT_SECONDS,
            )
            if marker is not None:
                return None
            if events is None:
                events = list(list_items(client, f"/api/v1/namespaces/{namespace}/events"))
            location = _archive_job(
                client, store, settings, namespace, job, prefix, events, tail=tail
            )
        except Exception as error:  # noqa: BLE001 - one bad Job must not hide the others.
            return error
        print(f"Archived Job {name} to {location}", flush=True)
        return None

    errors = 0
    retries: list[tuple[dict[str, Any], str]] = []
    for job, folder in selected:
        error = attempt(job, folder)
        if error is None:
            continue
        name = job["metadata"]["name"]
        if _is_transient(error) and time.monotonic() < retry_until:
            print(
                f"Could not archive Job {name}: {error}. It gets one more attempt.",
                file=sys.stderr,
                flush=True,
            )
            retries.append((job, folder))
        else:
            errors += 1
            print(f"Could not archive Job {name}: {error}", file=sys.stderr, flush=True)
    if retries:
        time.sleep(RETRY_PAUSE_SECONDS)
    for job, folder in retries:
        name = job["metadata"]["name"]
        if time.monotonic() >= retry_until:
            errors += 1
            print(f"No time is left to archive Job {name} again.", file=sys.stderr, flush=True)
            continue
        error = attempt(job, folder)
        if error is not None:
            errors += 1
            print(f"Could not archive Job {name} again: {error}", file=sys.stderr, flush=True)
    return errors


def _list_failed_jobs(
    client: KubernetesServiceAccountClient,
    namespace: str,
    window: timedelta,
    retry_until: float,
) -> list[tuple[dict[str, Any], str]]:
    """Return :func:`failed_jobs`, with one more attempt after a transient listing error."""
    try:
        return failed_jobs(client, namespace, datetime.now(timezone.utc), window)
    except Exception as error:
        if not _is_transient(error) or time.monotonic() >= retry_until:
            raise
        print(
            f"Could not list Jobs in {namespace}: {error}. It gets one more attempt.",
            file=sys.stderr,
            flush=True,
        )
    time.sleep(RETRY_PAUSE_SECONDS)
    return failed_jobs(client, namespace, datetime.now(timezone.utc), window)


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
    retry_until = time.monotonic() + RETRY_WINDOW_SECONDS
    window = timedelta(minutes=args.window_minutes)
    errors = 0
    for namespace in args.namespaces or ["ihv-cenic"]:
        try:
            selected = _list_failed_jobs(client, namespace, window, retry_until)
        except Exception as error:  # noqa: BLE001 - one namespace must not hide the others.
            errors += 1
            print(f"Could not list Jobs in {namespace}: {error}", file=sys.stderr, flush=True)
            continue
        print(
            f"{namespace}: {len(selected)} Job failure states within the look-back window.",
            flush=True,
        )
        errors += archive_jobs(
            client,
            store,
            settings,
            namespace,
            selected,
            tail=args.tail,
            retry_until=retry_until,
        )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
