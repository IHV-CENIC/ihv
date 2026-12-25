"""Follow one Kubernetes Job to its end, and save its evidence before NRP deletes its Pods.

Run it in the background from the repository root::

    python -m k8s.jobs.follow_job --job JOB --out tmp/tasks/<area>/<task>/job [-n NAMESPACE]

These options start, find, or delete the Job:

- ``--job JOB --from-cronjob CRONJOB`` first makes the Job from the CronJob, as
  ``kubectl create job --from`` does. This starts a run, so the approvals of a manual run of
  that CronJob apply. Set ``NRP_REVIEWED_JOB_SHA256`` to the preflight digest of the
  reviewed client dry run of the same Job. A changed render stops the launch.
  A Job with that name must not exist. A clear refusal of the create, such
  as ``Forbidden``, exits 2. After another failure, such as a timeout, the follow reads the
  name again. A matching manual Job can belong to a concurrent request. Without the
  accepted UID, exit 4 and check the launch record before any retry or follow.
- ``--cronjob CRONJOB [--since TIME]`` waits for a scheduled run of the CronJob whose Job was
  made at or after ``TIME``, in whole seconds, and follows it. ``TIME`` is ISO 8601, and the
  default is 5 seconds before now. Each read gets the CronJob only: its running Jobs, and the
  Job that the controller names after the last scheduled time. So with a ``TIME`` in the past,
  the follow takes one of these runs, not an older one. A run must have the CronJob as its
  owner, and a manual run does not count. The wait and the follow each get ``--timeout``.
- ``--delete-on-success`` requests cleanup after a successful Job. The summary must be
  saved first. The Job UID must match. Failed Pods, failed reads and unresolved evidence
  block cleanup. Use ``--investigation-open`` to keep the Job even with complete logs.
  A known capture limit alone does not block cleanup.
  For an existing or scheduled Job, also pass ``--cleanup-uid UID`` from the approved run.
  A manual creation in this command uses the UID of its create response.

Before a manual create, ``launch.json`` records uncertainty. Only the create reply
can supply its UID. Check this record after an interrupted create or scheduled wait.
The follower writes an atomic summary after each poll. An interruption leaves the
investigation open. Check the cleanup state before taking any further action.
To resolve a finding without changing the capture or contacting the cluster, use
``review OUT --finding ID --resolution pending|permanent|recovered --reason TEXT``.
Use ``--pod-uid UID`` and ``--interval TEXT`` for additional evidence. Use
``review OUT --close --reason TEXT`` after resolving all pending findings, or
``review OUT --open --reason TEXT`` to reopen. Each change adds a numbered file in
``reviews/``. The last file holds the current review. None of these actions deletes a Job.

The summary separates the Job outcome, investigation flag and capture status. A capture is
``limited`` when the restart count proves that older runs are beyond the previous log.
It is ``unverified`` when evidence still needs review. Check ``unresolved``, ``capture_limits``
and the archive before closing a review. A failed launch writes ``launch.json`` with its phase
and a redacted reason. Exit 2 can also mean a usage error or a failed Job.

Without ``--poll``, an authorized named watch wakes the next read early. Use
``--no-watch`` for adaptive polling alone. The initial interval is 2, 3 or 5 minutes for
expected runtimes under 10 minutes, under one hour, or longer. Unchanged state backs off
one step at a time. Progress restores the initial interval. ``--expected-duration`` is in
seconds and overrides the median of at least five comparable successes. Without either,
start at two minutes. A small jitter spreads requests. ``--poll SECONDS`` fixes the
interval and disables watches. Evidence and timeout deadlines can shorten a wait.

Each poll reads the Job and its Pods, and saves both. The follow saves the new lines of a
container log when it first sees the container. It saves them again each ``--log-every``
seconds while the container runs, and once more when the container ends or its Pod is deleted.
It reads the events on the same interval, because Kubernetes keeps an event for one hour. At
the end it saves ``summary.json``. A read that fails goes into the summary, and the follow goes
on. ``k8s/jobs/job_evidence.py`` describes the evidence folder. The ``--out`` folder must be
new or empty, so a second follow never mixes its logs with the logs of the first.

Three cases can leave a log incomplete, so the follow marks them in the log and the summary:

- The kubelet rotates the log between two reads, or a read gets the next run, as the third
  case says. ``gaps`` lists the log.
- A run started 60 s or more before the follow, and its log starts 60 s or more after the
  start of the run. The kubelet can have rotated out the start of the log. ``gaps`` lists the
  log.
- The Pod status lags a restart, and a read in that time gets the log of the next run.
  When the restart shows, the follow marks the log of the run before. Then it reads that run
  again, as far back as the kubelet keeps its log. ``mixed`` lists the log.

``bundle`` in ``summary.json`` is the S3 bundle folder of a Job that failed, or that succeeded
with a failed Pod, in ``ihv-cenic`` or ``nrp-thingsboard``, else ``None``. The failed-Job
archive (``k8s/failure_logging/archive_failed_jobs.py``) writes it at its next run, within 5
minutes. It cannot write the folder of a Job that something deletes before that run.

The exit status has the classes of ``k8s/jobs/check_job.sh``, and two more:

- 0: the Job succeeded.
- 1: the Job still runs at ``--timeout``, or no run of the CronJob started.
- 2: the Job failed, the launch was refused, a name conflicted or the usage was invalid.
- 3: the Job or the CronJob does not exist, or it disappears or gets a new UID during the
  follow.
- 4: the create is uncertain or the Job is unreadable. Kubectl lacks access or each read
  fails for 30 minutes.
- 5: the Job succeeded, but the requested deletion failed or could not be confirmed.

A usage error, such as an ``--out`` folder that holds files, exits 2, as in ``check_job.sh``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import select
import signal
import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any, Literal
from urllib.parse import quote, urlencode

from common.io.cluster_access import (
    AccessRequest,
    ClusterAccess,
    access_digest,
    operator_access,
)
from common.io.kubectl import KubectlError
from common.io.redaction import redact
from k8s.failure_logging.archive_failed_jobs import failure_state
from k8s.failure_logging.failure_log_upload_settings import slugify_path_component
from k8s.jobs.job_evidence import (
    GAP_LINE,
    LATE_LINE,
    MIXED_LINE,
    PROCESS_SECONDS,
    REFUSED,
    REQUEST_SECONDS,
    Container,
    Evidence,
    Finding,
    JobState,
    LogCursor,
    containers,
    event_time,
    first_line_time,
    inventory_findings,
    job_state,
    pod_summary,
    read_cronjob,
    read_events,
    read_job,
    read_log,
    read_pods,
)

from common.io import kubectl

Outcome = Literal[JobState, "gone", "unread"]
EXIT_STATUS: dict[Outcome, int] = {
    "succeeded": 0,
    "running": 1,
    "failed": 2,
    "gone": 3,
    "unread": 4,
}
# A ValueError comes from a reply that is not JSON.
READ_ERRORS = (KubectlError, subprocess.TimeoutExpired, ValueError)
# Errors that a later read does not fix: the namespace is forbidden, or the login ended.
DENIED = re.compile(r"\((?:Forbidden|Unauthorized)\)")
UNREAD_SECONDS = 1800
# The default --since starts this early, so a small clock skew does not reject the next run.
SKEW_SECONDS = 5
# kubectl create job --from sets this annotation on the Job that it makes.
MANUAL_RUN = ("cronjob.kubernetes.io/instantiate", "manual")
# A log that starts this long after its run started can have lost its start to a rotation.
LATE_START_SECONDS = 60
# The failed-Job archive writes its bundles here: LOG_S3_BUCKET, then LOG_S3_PREFIX/job.
BUNDLE_ROOT = "s3://ihv-cenic/_logs/job"
# The namespaces that the failed-Job archive reads, from its --namespace options.
ARCHIVED_NAMESPACES = ("ihv-cenic", "nrp-thingsboard")
WAIT_TEXT: dict[Outcome, str] = {
    "gone": "it does not exist, or it was made again with a new UID.",
    "running": "no run started before --timeout.",
    "unread": "the follow cannot read it.",
}


def gives_up(error: BaseException, failing_since: float, now: float) -> bool:
    """Return whether a failed read ends the follow: no access, or failures for too long."""

    return bool(DENIED.search(str(error))) or now - failing_since >= UNREAD_SECONDS


def uid_of(found: Mapping[str, Any] | None) -> str | None:
    """Return the UID of an object, or ``None`` for no object or an object without one."""

    uid = (found or {}).get("metadata", {}).get("uid")
    return str(uid) if uid else None


def is_manual_run(job: Mapping[str, Any]) -> bool:
    """Return whether ``kubectl create job --from`` made the Job."""

    key, value = MANUAL_RUN
    return (job.get("metadata", {}).get("annotations") or {}).get(key) == value


def is_owned_by(job: Mapping[str, Any], *, uid: str = "", name: str = "") -> bool:
    """Return whether a CronJob with this UID, or with this name, owns the Job."""

    return any(
        ref.get("kind") == "CronJob" and (ref.get("uid") == uid or ref.get("name") == name)
        for ref in job.get("metadata", {}).get("ownerReferences") or []
    )


def bundle_folder(namespace: str, job: dict[str, Any] | None) -> str | None:
    """Return the S3 bundle folder that the failed-Job archive writes for a Job, else ``None``.

    A Job that failed, or that succeeded with a failed Pod, gets a folder in a namespace that
    the archive reads. The name comes from the rule of the archive.
    """

    if namespace not in ARCHIVED_NAMESPACES:
        return None
    state = None if job is None else failure_state(job, datetime.now(UTC))
    if job is None or state is None:
        return None
    _, folder = state
    parts = [namespace, job["metadata"]["name"]]
    return "/".join([BUNDLE_ROOT, *map(slugify_path_component, parts), folder]) + "/"


def last_line_limit(container: Container) -> int | None:
    """Return the last second that a line of the run before a restart can have, else ``None``.

    The run before ends before the next run starts, and the first restart has no back-off. So
    the limit is the start of the next run. Before the next run has a start time, the limit is
    one second after the end of the run before. The time of a last line can pass the end of its
    run by part of a second, because the log shim gives the time.
    """

    if not container.last_finished:
        return None
    if container.started:
        return int(api_time(container.started).timestamp())
    return int(api_time(container.last_finished).timestamp()) + 1


def pinned_access() -> ClusterAccess | None:
    """Reuse the caller pinned by a real read. Offline review never opens a context."""

    return operator_access() if operator_access.cache_info().currsize else None


def duration_history(
    namespace: str, job: dict[str, Any], *, save: bool = False
) -> float | None:
    """Return the median of 5 to 20 comparable successes, or record one successful UID.

    Keep only digests, durations and observation times. Strip the labels and selector
    Kubernetes generates for each run, preserving user selectors and the full Pod spec.
    """

    access = pinned_access()
    spec = dict(job.get("spec") or {})
    uid = uid_of(job)
    if not access or not access.principal or not uid or not spec.get("template"):
        return None
    metadata = job["metadata"]
    owners = [ref.get("uid") for ref in metadata.get("ownerReferences") or []]
    if not spec.get("manualSelector"):
        spec.pop("selector", None)
        template = dict(spec["template"])
        meta = dict(template.get("metadata") or {})
        labels = dict(meta.get("labels") or {})
        for key in ("controller-uid", "job-name"):
            labels.pop(key, None)
            labels.pop(f"batch.kubernetes.io/{key}", None)
        meta["labels"] = labels
        template["metadata"] = meta
        spec["template"] = template
    key = access_digest(
        [
            access.context_id,
            access.principal,
            namespace,
            owners or metadata.get("name"),
            is_manual_run(job),
            spec,
        ]
    )
    now = int(time.time())
    cutoff = now - 30 * 86400
    try:
        folder = Path(os.getenv("NRP_ACCESS_CACHE") or Path.home() / ".cache" / "nrp-access")
        file = folder / "durations.sqlite3"
        if save:
            if job_state(job) != "succeeded":
                return None
            status = job["status"]
            elapsed = (
                api_time(status["completionTime"]) - api_time(status["startTime"])
            ).total_seconds()
            if elapsed <= 0:
                return None
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not file.exists():
                file.touch(mode=0o600, exist_ok=True)
        if file.is_symlink() or not file.is_file() or file.stat().st_mode & 0o077:
            return None
        with closing(sqlite3.connect(file, timeout=1)) as db, db:
            if save:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS durations "
                    "(key TEXT, uid TEXT PRIMARY KEY, seconds REAL, stamp INTEGER)"
                )
                db.execute("DELETE FROM durations WHERE stamp < ? OR stamp > ?", (cutoff, now))
                db.execute(
                    "INSERT OR IGNORE INTO durations VALUES (?,?,?,?)",
                    (key, access_digest([key, uid]), elapsed, now),
                )
                db.execute(
                    "DELETE FROM durations WHERE key = ? AND rowid NOT IN "
                    "(SELECT rowid FROM durations WHERE key = ? ORDER BY rowid DESC LIMIT 20)",
                    (key, key),
                )
                return None
            samples = [
                row[0]
                for row in db.execute(
                    "SELECT seconds FROM durations WHERE key = ? AND stamp BETWEEN ? AND ?"
                    " ORDER BY rowid DESC LIMIT 20",
                    (key, cutoff, now),
                )
                if isinstance(row[0], (int, float)) and 0 < row[0] < math.inf
            ]
            return float(median(samples)) if len(samples) >= 5 else None
    except (OSError, KeyError, TypeError, ValueError, OverflowError, sqlite3.Error):
        return None


def watch_stream(command: list[str], seconds: float) -> tuple[str, str]:
    """Wait for one watch event and reap kubectl, even on timeout or interruption.

    The event is a wake-up hint only. A fresh GET still checks the UID and status.
    """

    deadline = time.monotonic() + seconds
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        try:
            assert process.stdout is not None
            data = b""
            while len(data) < 4096:
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([process.stdout], [], [], left)[0]:
                    return "timeout", ""
                chunk = os.read(process.stdout.fileno(), 4096)
                if not chunk:
                    break
                data += chunk
                match = re.match(rb'\s*\{\s*"type"\s*:\s*"(\w+)"', data)
                if match:
                    if match[1] in (b"ADDED", b"MODIFIED", b"DELETED"):
                        return "changed", ""
                    break
        finally:
            process.kill()
            _, stderr = process.communicate(timeout=1)
    if not stderr and not data and deadline - time.monotonic() < 1:
        return "timeout", ""  # The API timeout is rounded down to whole seconds.
    return "error", stderr.decode(errors="replace")


@dataclass
class FollowTiming:
    """Choose the next observation from the runtime estimate, progress and access."""

    expected: float | None = None
    watch: bool = True
    previous: str = ""
    band: int = 0
    estimate_source: str = "unknown"

    def __post_init__(self) -> None:
        """An explicit duration takes precedence over the local median."""

        if self.expected is not None:
            self.estimate_source = "explicit"

    def interval(self, progress: object, poll_seconds: float | None) -> float:
        """Use a fixed override or back off while state stays still, with up to 5% jitter."""

        if poll_seconds is not None:
            return poll_seconds
        current = access_digest(progress)
        if current == self.previous:
            self.band = min(2, self.band + 1)
        else:
            self.previous = current
            expected = self.expected or 0
            self.band = 0 if expected < 600 else 1 if expected < 3600 else 2
        return (120, 180, 300)[self.band] * random.uniform(0.95, 1.0)

    def changed(
        self, request: AccessRequest, version: str, until: float, clock: Callable[[], float]
    ) -> bool:
        """Use one versioned, name-scoped watch. Stop probing after a refusal or error."""

        access = pinned_access()
        if not access or access.check(request) != "allowed":
            self.watch = False
            return False
        remaining = until - clock()
        if remaining < 1:
            return False
        query = urlencode(
            {
                "watch": "true",
                "fieldSelector": f"metadata.name={request.name}",
                "resourceVersion": version,
                "timeoutSeconds": int(remaining),
            }
        )
        namespace = quote(request.namespace, safe="")
        url = f"/apis/batch/v1/namespaces/{namespace}/{request.resource}?{query}"
        command = ["kubectl", *access.prefix, "get", "--raw", url]
        try:
            state, error = watch_stream(command, remaining)
        except (OSError, ValueError, subprocess.SubprocessError):
            self.watch = False
            return False
        if state == "error":
            access.learn([request], error)
            self.watch = False
        return state == "changed"


def positive_seconds(text: str) -> float:
    """Validate a polling interval or expected runtime before any operation."""

    value = float(text)
    if not 0 < value < math.inf:
        raise argparse.ArgumentTypeError("Give a positive, finite duration in seconds.")
    return value


def timing_options(parser: argparse.ArgumentParser) -> None:
    """Keep the timing controls consistent across all follow commands."""

    parser.add_argument(
        "--poll", type=positive_seconds, help="fixed polling seconds, disables watches"
    )
    parser.add_argument(
        "--expected-duration",
        type=positive_seconds,
        metavar="SECONDS",
        help="expected Job runtime, overrides comparable local history",
    )
    parser.add_argument(
        "--no-watch", action="store_true", help="poll without a Kubernetes watch"
    )


@dataclass
class Follower:
    """The follow of one Job: what it saved, and the reads that failed.

    Attributes:
        timing: Runtime estimate and access to watches.
        namespace: Namespace of the Job.
        name: Job name.
        evidence: Evidence folder.
        log_every: Seconds between two log reads of a running container, and between two
            reads of the events.
        clock: Monotonic clock in seconds.
        uid: UID of the Job that the follow found first.
        pods: Last object of each Pod, by name.
        seen: Last state of each container, by Pod and container name.
        runs: Log cursor of each run of each container, by container ID, in the order seen.
        events: Events of the Job and of its Pods, by event UID.
        events_at: Clock time of the last read of the events.
        unread_since: Clock time of the first failed read of the Job in a row.
        errors: Reads that failed, in order.
        gaps: Log files that can miss lines: after a rotation, after a read of the next run,
            or at a late start.
        delete_on_success: Whether the follow deletes the Job after a full success: no
            failed read and no failed Pod. It deletes the Job after it saves the evidence.
        cleanup_uid: Job UID accepted on create or approved before observation.
        read_findings: File and Pod identities of read failures, by error index.
        cleanup: Result of the requested cleanup, separate from the Job outcome.
        investigation_open: Keep the Job for active diagnosis, even after success.
        began: Time at which the follow began.
        job: Last Job object, else ``None``.
        mixed: Log files that can hold lines of the next run, because the Pod status lagged
            a restart.
    """

    namespace: str
    name: str
    evidence: Evidence
    log_every: float
    clock: Callable[[], float] = time.monotonic
    uid: str | None = None
    pods: dict[str, dict[str, Any]] = field(default_factory=dict)
    seen: dict[tuple[str, str], Container] = field(default_factory=dict)
    runs: dict[tuple[str, str], dict[str, LogCursor]] = field(default_factory=dict)
    events: dict[str, dict[str, Any]] = field(default_factory=dict)
    events_at: float | None = None
    unread_since: float | None = None
    errors: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    delete_on_success: bool = False
    cleanup_uid: str | None = None
    cleanup: str = "disabled"
    read_findings: dict[int, Finding] = field(default_factory=dict)
    began: datetime = field(default_factory=lambda: datetime.now(UTC))
    job: dict[str, Any] | None = None
    mixed: list[str] = field(default_factory=list)
    investigation_open: bool = False
    timing: FollowTiming = field(default_factory=FollowTiming)

    def next_read(self, now: float, poll_seconds: float | None) -> float:
        """Back off on idle polls without postponing evidence or an unread decision."""

        status = (self.job or {}).get("status") or {}
        progress = [
            self.uid,
            self.unread_since,
            [status.get(k) for k in ("active", "succeeded", "failed", "ready")],
            [(c.key, c.state, c.run_id, c.restarts) for c in self.seen.values()],
            [
                (
                    uid_of(p),
                    p.get("status", {}).get("phase"),
                    p["metadata"].get("deletionTimestamp"),
                )
                for p in self.pods.values()
            ],
        ]
        wake = now + self.timing.interval(progress, poll_seconds)
        if self.unread_since is not None:
            return min(wake, self.unread_since + UNREAD_SECONDS)
        if self.events_at is not None and self.log_every > 0:
            due = self.events_at + self.log_every
            # Coalesce a jittered poll and the next log batch when nearly coincident.
            if poll_seconds is None and due <= wake + 15:
                return min(due, now + 300)
            return min(wake, due)
        return wake

    def poll(self) -> Outcome:
        """Save the Job, its Pods, and the due logs and events, and return the Job state."""

        now = self.clock()
        try:
            job = read_job(self.namespace, self.name)
        except READ_ERRORS as error:
            self.errors.append(f"read of the Job: {error}")
            if self.unread_since is None:
                self.unread_since = now
            if gives_up(error, self.unread_since, now):
                return "unread"
            return "running"
        self.unread_since = None
        uid = uid_of(job)
        if job is None or (self.uid is not None and uid != self.uid):
            return "gone"
        if self.job is None and self.timing.expected is None:
            self.timing.expected = duration_history(self.namespace, job)
            if self.timing.expected is not None:
                self.timing.estimate_source = "history"
        self.uid = uid
        self.job = job
        self.evidence.write_json("job.json", job)
        try:
            pods = read_pods(self.namespace, str(uid))
        except READ_ERRORS as error:
            self.errors.append(f"read of the Pods: {error}")
            pods = []
        batch = self.events_at is None or now >= self.events_at + self.log_every
        for pod in pods:
            pod_name = pod["metadata"]["name"]
            self.pods[pod_name] = pod
            self.evidence.write_json(f"pods/{pod_name}.json", pod)
            deleting = bool(pod["metadata"].get("deletionTimestamp"))
            for container in containers(pod):
                self.save_logs(container, force=deleting or batch)
        if batch:
            self.save_events()
            self.events_at = now
        return job_state(job)

    def save_logs(self, container: Container, *, force: bool) -> None:
        """Save the new lines of each run of a container whose log is due.

        The run before a restart ended, so the follow reads it once more and closes it. The log
        of the latest run is due when the follow first sees the run, and after ``log_every``.
        It is also due when the run ends, and when ``force`` is true. A run before a restart
        whose log holds lines from after its end gets a full read again, also when it is done.
        """

        self.seen[container.key] = container
        if container.last_run_id:
            cursor = self.cursor(container, container.last_run_id)
            limit = last_line_limit(container)
            if limit is not None and cursor.ends_after(limit):
                cursor = self.reopen(container, cursor)
            if not cursor.done:
                self.read_run(
                    container,
                    cursor,
                    previous=True,
                    ended=True,
                    started=container.last_started,
                )
        if container.run_id:
            cursor = self.cursor(container, container.run_id)
            ended = container.state == "terminated"
            due = (
                force
                or ended
                or cursor.read_at is None
                or self.clock() - cursor.read_at >= self.log_every
            )
            if due and not cursor.done:
                self.read_run(
                    container, cursor, previous=False, ended=ended, started=container.started
                )

    def cursor(self, container: Container, run_id: str) -> LogCursor:
        """Return the cursor of a run, and give a new run the next log file."""

        runs = self.runs.setdefault(container.key, {})
        if run_id not in runs:
            runs[run_id] = LogCursor(self.evidence.log_path(container, len(runs) + 1))
        return runs[run_id]

    def read_run(
        self,
        container: Container,
        cursor: LogCursor,
        *,
        previous: bool,
        ended: bool,
        started: str,
    ) -> None:
        """Append the new lines of one run to its log file, and record a read error or gap.

        ``started`` is the start time of the run, for the check of a log that starts late.
        """

        try:
            text = read_log(self.namespace, container, previous=previous, since=cursor.since)
        except READ_ERRORS as error:
            detail = f"log of {container.pod}/{container.name}: {error}"
            self.read_findings[len(self.errors)] = Finding(
                detail,
                self.evidence.relative(cursor.path),
                uid_of(self.pods.get(container.pod)),
                container.name,
            )
            self.errors.append(detail)
            return
        first_read = cursor.last is None
        new, gap = cursor.take(text, ended=ended)
        if gap:
            mark = GAP_LINE
        elif first_read:
            mark = self.late_mark(new, started)
        else:
            mark = ""
        if mark:
            self.gaps.append(self.evidence.relative(cursor.path))
            new = mark + new
        self.evidence.append_log(cursor.path, new)
        cursor.read_at = self.clock()
        cursor.done = ended
        cursor.read_current = not previous

    def late_mark(self, new: str, started: str) -> str:
        """Return the mark for the first lines of a run that start late, else empty.

        Only a run that started ``LATE_START_SECONDS`` before the follow began can get it. The
        follow saw the start of each other run. So a late first line there means a quiet start,
        not a rotation. The rule is a guess. A run that writes 10 MiB in less than 60 s can
        lose its start without a mark. A run that is quiet for 60 s or more at its start gets
        a mark.
        """

        when = first_line_time(new)
        if not started or when is None:
            return ""
        start = int(api_time(started).timestamp())
        late = when[0] - start
        if self.began.timestamp() - start < LATE_START_SECONDS or late < LATE_START_SECONDS:
            return ""
        return LATE_LINE.format(seconds=late)

    def reopen(self, container: Container, cursor: LogCursor) -> LogCursor:
        """Mark the log of the run before a restart, and return a cursor for a full read."""

        self.mixed.append(self.evidence.relative(cursor.path))
        mark = MIXED_LINE.format(finished=container.last_finished)
        self.evidence.append_log(cursor.path, mark)
        fresh = LogCursor(cursor.path)
        self.runs[container.key][container.last_run_id] = fresh
        return fresh

    def save_events(self) -> None:
        """Read the events of the Job and of its Pods, keep each one by UID, and save them."""

        if self.uid is None:
            return
        uids = {self.uid, *(pod["metadata"].get("uid") for pod in self.pods.values())}
        for name in [self.name, *self.pods]:
            try:
                listed = read_events(self.namespace, name)
            except READ_ERRORS as error:
                detail = f"events of {name}: {error}"
                self.read_findings[len(self.errors)] = Finding(
                    detail, "events.json", uid_of(self.pods.get(name))
                )
                self.errors.append(detail)
                continue
            for event in listed:
                if event.get("involvedObject", {}).get("uid") in uids:
                    self.events[event["metadata"]["uid"]] = event
        self.evidence.write_json("events.json", sorted(self.events.values(), key=event_time))

    def capture_findings(self) -> list[Finding]:
        """Return each artifact with a known limit or a gap that still needs review."""

        findings = inventory_findings(self.job or {}, self.pods.values())
        findings.extend(
            dict.fromkeys(
                self.read_findings.get(i, Finding(error, "read"))
                for i, error in enumerate(self.errors)
            )
        )
        for pod in self.pods.values():
            for row in containers(pod):
                findings.extend(self.container_findings(row, uid_of(pod)))
        for paths, reason in [(self.gaps, "possible gap"), (self.mixed, "mixed runs")]:
            for path in dict.fromkeys(paths):
                pod_name = Path(path).parent.name
                uid = uid_of(self.pods.get(pod_name))
                findings.append(Finding(f"{path}: {reason}", path, uid))
        return findings

    def container_findings(self, row: Container, uid: str | None) -> list[Finding]:
        """Count runs missing from this Pod and report each unfinished read."""

        label = f"{row.pod}/{row.name}"
        runs = self.runs.get(row.key, {})
        findings = []
        if row.state == "waiting" or not row.run_id:
            reason = f"{label}: missing container ID"
            findings.append(Finding(reason, f"pods/{row.pod}.json", uid, row.name))
        missing = row.restarts + bool(row.run_id) - len(runs)
        if missing > 0:
            if row.last_run_id and row.last_run_id in runs:
                reason = f"{label}: {missing} earlier runs unavailable"
                interval = f"before {row.last_started}" if row.last_started else None
                findings.append(
                    Finding(reason, f"logs/{label}", uid, row.name, interval, "permanent")
                )
            else:
                reason = f"{label}: previous run unknown"
                findings.append(Finding(reason, f"logs/{label}", uid, row.name))
        for cursor in runs.values():
            if not cursor.done:
                reason = f"{label}: final log read missing"
                path = self.evidence.relative(cursor.path)
                findings.append(Finding(reason, path, uid, row.name))
        return findings

    def finish(self, outcome: Outcome) -> dict[str, Any]:
        """Read the open logs and the events once more, save the summary, and return it.

        After the outcome ``unread``, the follow reads nothing more, because each read fails.
        A last line without an end gets no later read, so the follow saves it as it is.
        """

        if outcome != "unread":
            for container in list(self.seen.values()):
                self.save_logs(container, force=True)
            self.save_events()
        for runs in self.runs.values():
            for cursor in runs.values():
                if cursor.pending and not cursor.done:
                    self.evidence.append_log(cursor.path, cursor.pending)
        if self.delete_on_success:
            self.cleanup = "pending"
        summary = self.checkpoint(outcome, "finished")
        if self.delete_on_success:
            summary["deletion"] = self.delete(
                outcome, summary["bundle"], summary["unresolved"]
            )
            summary["cleanup"] = self.cleanup
            self.evidence.write_json("summary.json", summary)
        if outcome == "succeeded" and self.job:
            duration_history(self.namespace, self.job, save=True)
        return summary

    def checkpoint(self, outcome: Outcome, phase: str) -> dict[str, Any]:
        """Save only the evidence in memory. Never read the cluster or delete a Job."""

        final = outcome in ("succeeded", "failed")
        bundle = bundle_folder(self.namespace, self.job) if final else None
        findings = self.capture_findings()
        unresolved = [g.reason for g in findings if g.resolution == "pending"]
        limits = [g.reason for g in findings if g.resolution == "permanent"]
        summary: dict[str, Any] = {
            "phase": phase,
            "expected_duration_seconds": self.timing.expected,
            "duration_source": self.timing.estimate_source,
            "cleanup": self.cleanup,
            "findings": [{"id": i, **asdict(item)} for i, item in enumerate(findings, 1)],
            "capture": "unverified" if unresolved else "limited" if limits else "complete",
            "capture_limits": limits,
            "unresolved": unresolved,
            "investigation_open": self.investigation_open,
            "namespace": self.namespace,
            "job": self.name,
            "uid": self.uid,
            "context_id": kubectl.active_context(),
            "outcome": outcome,
            "saved_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "pods": [
                {"name": name, **pod_summary(pod), "containers": self.container_rows(name)}
                for name, pod in self.pods.items()
            ],
            "errors": self.errors,
            "gaps": self.gaps,
            "mixed": self.mixed,
            "bundle": bundle,
            "deletion": self.cleanup if self.delete_on_success else None,
        }
        self.evidence.write_json("summary.json", summary)
        return summary

    def delete(self, outcome: Outcome, bundle: str | None, unresolved: list[str]) -> str:
        """Delete the Job after a full success, and return what happened.

        A full success has no failed read and no failed Pod. A Job with a failed Pod stays, so
        the failed-Job archive can write its ``bundle`` folder. The request carries the UID of
        the follow as a precondition, so the API server keeps a Job that has a new UID. Its
        Pods go in the background.
        """

        self.cleanup = "held"
        if not self.cleanup_uid or self.uid != self.cleanup_uid:
            return "not deleted: Job UID does not match the approved UID"
        if outcome != "succeeded":
            return f"not deleted: the outcome is {outcome}"
        if self.errors:
            return f"not deleted: {len(self.errors)} reads failed"
        if bundle is not None:
            return "not deleted: a Pod failed, so the archive must read the Job first"
        if ((self.job or {}).get("status") or {}).get("failed") or any(
            pod_summary(pod)["phase"] == "Failed" for pod in self.pods.values()
        ):
            return "not deleted: a Pod failed"
        if self.investigation_open:
            return "not deleted: investigation open"
        if unresolved or not self.uid:
            return "not deleted: review the evidence and Job UID"
        options = {
            "kind": "DeleteOptions",
            "apiVersion": "v1",
            "preconditions": {"uid": self.uid},
            "propagationPolicy": "Background",
        }
        self.cleanup = "unconfirmed"
        try:
            kubectl.run(
                "delete",
                "--raw",
                f"/apis/batch/v1/namespaces/{self.namespace}/jobs/{self.name}",
                "-f",
                "-",
                input_text=json.dumps(options),
                request_timeout=REQUEST_SECONDS,
                timeout=PROCESS_SECONDS,
            )
        except READ_ERRORS as error:
            if re.search(r"\((?:Conflict|NotFound)\)", str(error)):
                return "not deleted: the Job is gone, or it has a new UID"
            self.errors.append(f"delete of the Job: {error}")
            return "not confirmed: the delete failed, so the Job can still exist"
        self.cleanup = "deleted"
        return "deleted"

    def container_rows(self, pod_name: str) -> list[dict[str, Any]]:
        """Return the last state and the log files of each container of a Pod."""

        return [
            {
                **asdict(container),
                "logs": [
                    self.evidence.relative(cursor.path)
                    for cursor in self.runs.get(key, {}).values()
                ],
            }
            for key, container in self.seen.items()
            if container.pod == pod_name
        ]


def api_time(text: str) -> datetime:
    """Return an ISO 8601 time as a UTC time. A time without a zone is UTC."""

    when = datetime.fromisoformat(text)
    return (when if when.tzinfo else when.replace(tzinfo=UTC)).astimezone(UTC)


def since_option(text: str) -> datetime:
    """Return the ``--since`` time, or refuse a text that is not an ISO 8601 time."""

    try:
        return api_time(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"not an ISO 8601 time: {text}") from error


def scheduled_name(cronjob: str, scheduled: datetime) -> str:
    """Return the name that the CronJob controller gives the Job of one scheduled time."""

    return f"{cronjob}-{int(scheduled.timestamp()) // 60}"


@dataclass
class RunWatch:
    """The wait for the first run of a CronJob that starts at or after a time.

    Each read gets the CronJob only, because a list of all Jobs of a namespace can be tens of
    MB. The candidates are its running Jobs and the Job of its last scheduled time.

    Attributes:
        namespace: Namespace of the CronJob.
        cronjob: CronJob name.
        since: Earliest creation time of the run, in whole seconds.
        owner: UID of the CronJob, from its first read.
        rejected: Names of Jobs that are not a run since ``since``.
        errors: Reads that failed, in order.
        suspended: Whether the last read found the CronJob suspended.
        schedule: Cron schedule of the CronJob, from the last read.
        job_template: Job template of the CronJob, from the last read.
        failing_since: Clock time of the first failed read of the CronJob in a row.
        timing: Adaptive interval and watch availability.
        version: Resource version of the last read, for the next named watch.
    """

    namespace: str
    cronjob: str
    since: datetime
    owner: str | None = None
    rejected: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)
    suspended: bool = False
    schedule: str = ""
    job_template: dict[str, Any] = field(default_factory=dict)
    failing_since: float | None = None
    timing: FollowTiming = field(default_factory=FollowTiming)
    version: str | None = None

    def next_read(self, now: float, poll_seconds: float | None) -> float:
        """Schedule an idle wait unless the CronJob changed or a read failed."""

        progress = (self.owner, self.version, self.failing_since)
        wake = now + self.timing.interval(progress, poll_seconds)
        if self.failing_since is not None:
            return min(wake, self.failing_since + UNREAD_SECONDS)
        return wake

    def poll(self, now: float) -> dict[str, Any] | Outcome | None:
        """Read the CronJob once. Return its run, the outcome that ends the wait, or ``None``.

        The outcome is ``gone`` without the CronJob, and ``unread`` when the reads give up.
        ``None`` means no run yet, or a failed read that a later read can fix.
        """

        try:
            run = self.find()
        except LookupError:
            return "gone"
        except READ_ERRORS as error:
            self.errors.append(f"read of the CronJob: {error}")
            self.failing_since = now if self.failing_since is None else self.failing_since
            return "unread" if gives_up(error, self.failing_since, now) else None
        self.failing_since = None
        return run

    def find(self) -> dict[str, Any] | None:
        """Read the CronJob, and return the earliest Job of a run since ``since``, if any.

        Raises:
            LookupError: The CronJob does not exist, or it has a new UID.
        """

        live = read_cronjob(self.namespace, self.cronjob)
        uid = uid_of(live)
        if live is None or uid is None or (self.owner is not None and uid != self.owner):
            raise LookupError(self.cronjob)
        self.version = live["metadata"].get("resourceVersion")
        self.suspended = bool(live.get("spec", {}).get("suspend"))
        self.schedule = str(live.get("spec", {}).get("schedule") or "")
        self.job_template = live.get("spec", {}).get("jobTemplate") or {}
        if self.owner is None and self.suspended:
            print(f"CronJob {self.cronjob} is suspended, so no scheduled run starts.")
        self.owner = uid
        status = live.get("status") or {}
        names = [str(ref.get("name") or "") for ref in status.get("active") or []]
        last = status.get("lastScheduleTime")
        if last:
            # A Job can start after the minute of its schedule, so its creation time decides.
            names.append(scheduled_name(self.cronjob, api_time(last)))
        runs: list[tuple[datetime, str, dict[str, Any]]] = []
        for name in dict.fromkeys(names):
            if not name or name in self.rejected:
                continue
            job = read_job(self.namespace, name)
            if job is None:
                continue
            created = job.get("metadata", {}).get("creationTimestamp")
            if (
                is_owned_by(job, uid=uid)
                and not is_manual_run(job)
                and created
                and api_time(created) >= self.since
            ):
                runs.append((api_time(created), name, job))
            else:
                self.rejected.add(name)
        return min(runs, key=lambda run: run[:2])[2] if runs else None


def wait_for_change(
    target: RunWatch | Follower,
    *,
    until: float,
    poll_seconds: float | None,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> None:
    """Wake early on named events only after a successful versioned GET."""

    if isinstance(target, RunWatch):
        resource, name = "cronjobs", target.cronjob
        version = target.version if target.failing_since is None else None
    else:
        resource, name = "jobs", target.name
        version = (target.job or {}).get("metadata", {}).get("resourceVersion")
        if target.unread_since is not None:
            version = None
    # Leave room for the 15 second self review and one second of streaming.
    if poll_seconds is None and version and target.timing.watch and until - clock() >= 16:
        request = AccessRequest("watch", resource, target.namespace, "batch", name)
        if target.timing.changed(request, version, until, clock):
            return
    remaining = until - clock()
    if remaining > 0:
        sleep(remaining)


def wait_for_run(
    watch: RunWatch,
    *,
    deadline: float,
    poll_seconds: float | None,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> dict[str, Any] | Outcome:
    """Read the CronJob until a run starts, and return its Job, or the outcome of the wait.

    The outcome is ``gone`` without the CronJob, ``unread`` when the reads give up, and
    ``running`` when no run starts before ``deadline``.
    """

    while True:
        found = watch.poll(clock())
        if found is not None:
            return found
        if clock() >= deadline:
            return "running"
        wait_for_change(
            watch,
            until=min(deadline, watch.next_read(clock(), poll_seconds)),
            poll_seconds=poll_seconds,
            clock=clock,
            sleep=sleep,
        )


def create_job(namespace: str, name: str, cronjob: str) -> dict[str, Any]:
    """Make a Job from the Job template of a CronJob, and return the new Job.

    Raises:
        KubectlError: Kubectl refused, for example because the Job exists.
        subprocess.TimeoutExpired: Kubectl took too long, so the Job can exist.
        ValueError: Kubectl gave no Job.
    """

    job = kubectl.run_json(
        "create",
        "job",
        name,
        f"--from=cronjob/{cronjob}",
        "-o",
        "json",
        namespace=namespace,
        request_timeout=REQUEST_SECONDS,
        timeout=PROCESS_SECONDS,
    )
    if not isinstance(job, dict) or uid_of(job) is None:
        raise ValueError(f"kubectl create job {name} gave no Job")
    return job


LaunchPhase = Literal["preflight", "conflict", "refused", "uncertain", "created", "wait"]


@dataclass(frozen=True)
class Launch:
    """The launch phase and outcome, with the Job UID and any error that preceded it."""

    phase: LaunchPhase
    outcome: Outcome
    uid: str | None = None
    error: str = ""


def start_run(namespace: str, name: str, cronjob: str, folder: Path) -> Launch:
    """Make Job ``name`` from a CronJob, and return ``running`` with the UID of the Job.

    A clear refusal of the create gives ``failed``. Another failure, such as a timeout, can
    still make the Job. A new manual run could also belong to a peer. Report the observed
    UID for investigation. Only the create response confirms ownership.

    Returns:
        The launch result, with the original error on failure.
    """

    target = f"Job {namespace}/{name}"
    try:
        if read_job(namespace, name) is not None:
            return Launch(
                "conflict", "failed", error="the Job exists already. Give a new name."
            )
    except KeyboardInterrupt:
        save_launch(folder, "preflight", "unread", target, ["Interrupted before creation."])
        raise
    except READ_ERRORS as error:
        return Launch("preflight", "unread", error=f"the read of the Job failed: {error}")
    # The API can accept a create even when the caller never receives the reply.
    save_launch(
        folder,
        "uncertain",
        "unread",
        target,
        [f"No receipt for create from CronJob {cronjob}. Check ownership before retrying."],
    )
    try:
        uid = uid_of(create_job(namespace, name, cronjob))
    except READ_ERRORS as error:
        failure = f"kubectl create job --from=cronjob/{cronjob} failed: {error}"
        if "(AlreadyExists)" in str(error):
            return Launch("conflict", "failed", error=failure)
        if REFUSED.search(str(error)):
            return Launch("refused", "failed", error=failure)
    else:
        save_launch(folder, "created", "running", target, [], uid=uid)
        return Launch("created", "running", uid=uid)
    try:
        job = read_job(namespace, name)
    except READ_ERRORS as error:
        return Launch(
            "uncertain",
            "unread",
            error=f"{failure}. The Job can exist, and its read failed: {error}",
        )
    if job is None or uid_of(job) is None:
        return Launch(
            "uncertain",
            "unread",
            error=f"{failure}. The Job can still appear: read it before a new run.",
        )
    if is_manual_run(job) and is_owned_by(job, name=cronjob):
        return Launch(
            "uncertain",
            "unread",
            error=f"{failure}. Check ownership of Job {name}, UID {uid_of(job)}.",
        )
    return Launch(
        "conflict",
        "failed",
        error=f"{failure}. Job {name} now exists, but it is no manual run of {cronjob}.",
    )


def follow(
    follower: Follower,
    *,
    timeout: float,
    poll_seconds: float | None,
    sleep: Callable[[float], None] = time.sleep,
) -> Outcome:
    """Poll the Job until it ends, disappears, or ``timeout`` passes, then save the summary."""

    deadline = follower.clock() + timeout
    outcome: Outcome = "running"
    if follower.delete_on_success:
        follower.cleanup = "held"
    try:
        while True:
            outcome = follower.poll()
            if outcome != "running" or follower.clock() >= deadline:
                break
            follower.checkpoint(outcome, "following")
            wait_for_change(
                follower,
                until=min(deadline, follower.next_read(follower.clock(), poll_seconds)),
                poll_seconds=poll_seconds,
                clock=follower.clock,
                sleep=sleep,
            )
        follower.finish(outcome)
    except KeyboardInterrupt:
        follower.investigation_open = True
        # An interrupt during the delete can leave its result unknown.
        if follower.cleanup == "pending":
            follower.cleanup = "unconfirmed"
        elif follower.cleanup not in ("deleted", "unconfirmed"):
            follower.cleanup = "held" if follower.delete_on_success else "disabled"
        follower.checkpoint(outcome, "interrupted")
        raise
    return outcome


def save_launch(
    folder: Path,
    phase: LaunchPhase,
    outcome: Outcome,
    target: str,
    errors: list[str],
    *,
    uid: str | None = None,
) -> None:
    """Save a launch checkpoint separately from any subsequent Job outcome."""

    record: dict[str, Any] = {
        "phase": phase,
        "target": target,
        "outcome": outcome,
        "errors": errors,
        "uid": uid,
        "context_id": kubectl.active_context(),
    }
    if outcome == "unread":
        record.update(investigation_open=True, cleanup="held")
    Evidence(folder).write_json("launch.json", record)


def launch_failure(
    folder: Path, phase: LaunchPhase, outcome: Outcome, target: str, errors: list[str]
) -> int:
    """Record an unsuccessful launch without reporting it as a failed workload."""

    save_launch(folder, phase, outcome, target, errors)
    print(
        redact(f"{target}: {errors[-1]}"), file=sys.stdout if phase == "wait" else sys.stderr
    )
    return EXIT_STATUS[outcome]


def review(argv: Sequence[str]) -> int:
    """Review a saved capture offline. Each action adds one immutable record."""

    parser = argparse.ArgumentParser(
        prog="review", description="Review a final or interrupted capture offline."
    )
    parser.add_argument("folder", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--finding", type=int)
    action.add_argument("--close", action="store_true")
    action.add_argument("--open", action="store_true")
    parser.add_argument("--resolution", choices=["pending", "permanent", "recovered"])
    parser.add_argument("--reason", required=True)
    parser.add_argument("--pod-uid")
    parser.add_argument("--interval", help="Lost time range or run numbers, when known")
    args = parser.parse_args(argv)
    if not args.reason.strip():
        parser.error("Give a review reason.")
    if args.finding is None and (args.resolution or args.pod_uid or args.interval):
        parser.error("Use --resolution, --pod-uid and --interval only with --finding.")
    if args.finding is not None and not args.resolution:
        parser.error("--finding needs --resolution.")
    try:
        saved = (args.folder / "summary.json").read_bytes()
        capture = json.loads(saved)
        if (
            capture["phase"] not in ("finished", "interrupted")
            or capture["cleanup"] == "pending"
        ):
            parser.error("Wait for the follow to finish before reviewing it.")
        digest = hashlib.sha256(saved).hexdigest()
        entries = sorted((args.folder / "reviews").glob("*.json"))
        current = capture
        if entries:
            current = json.loads(entries[-1].read_bytes())
            if current["summary_sha256"] != digest:
                parser.error("The saved summary changed after review.")
        findings = current["findings"]
        opened = current["investigation_open"]
        if args.finding is not None:
            item = next((f for f in findings if f["id"] == args.finding), None)
            if item is None:
                parser.error("Select a finding ID from the summary.")
            if args.pod_uid and item["pod_uid"] and item["pod_uid"] != args.pod_uid:
                parser.error("The evidence identifies a different Pod UID.")
            item["resolution"] = args.resolution
            item["pod_uid"] = args.pod_uid or item["pod_uid"]
            item["interval"] = args.interval or item["interval"]
            item["resolution_reason"] = args.reason
        else:
            if args.close and any(f["resolution"] == "pending" for f in findings):
                parser.error("Resolve each pending finding before closing the investigation.")
            opened = args.open
        record = {
            "summary_sha256": digest,
            "job_uid": capture["uid"],
            "reviewed_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "reason": args.reason,
            "finding": args.finding,
            "findings": findings,
            "investigation_open": opened,
        }
        path = Evidence(args.folder).write_json(
            f"reviews/{len(entries) + 1:08d}.json", record, exclusive=True
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(redact(f"Cannot record review: {error}"))
    print(f"Review saved to {path}. No cluster action.")
    return 0


def main(
    argv: Sequence[str] | None = None,
    *,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Follow the Job of the command line, print the outcome, and return the exit status."""

    arguments = sys.argv[1:] if argv is None else argv
    if arguments and arguments[0] == "review":
        return review(arguments[1:])
    parser = argparse.ArgumentParser(
        prog="python -m k8s.jobs.follow_job",
        description="Follow a Job to its end and save its logs, Pods, events, and summary.",
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--job", help="Job name")
    target.add_argument("--cronjob", help="follow the first run of this CronJob since --since")
    parser.add_argument(
        "--from-cronjob",
        metavar="CRONJOB",
        help="with --job: make the Job from this CronJob first, as kubectl create job --from",
    )
    parser.add_argument(
        "--since",
        type=since_option,
        help="with --cronjob: earliest creation time of the run, ISO 8601 (default: 5 s ago)",
    )
    parser.add_argument(
        "--delete-on-success",
        action="store_true",
        help="delete the Job after a success with no failed read, after it saves the evidence",
    )
    parser.add_argument(
        "--cleanup-uid",
        help="approved Job UID for cleanup of an existing or scheduled run",
    )
    parser.add_argument(
        "--investigation-open",
        action="store_true",
        help="keep the Job while diagnosis is open, even after success",
    )
    parser.add_argument("-n", "--namespace", default="ihv-cenic", help="namespace of the Job")
    parser.add_argument("--out", type=Path, required=True, help="evidence folder")
    parser.add_argument(
        "--timeout", type=float, default=172800, help="seconds to follow (default 48 h)"
    )
    timing_options(parser)
    parser.add_argument(
        "--log-every",
        type=float,
        default=300,
        help="seconds between two log and event reads of a running Job",
    )
    args = parser.parse_args(arguments)
    if args.cleanup_uid is not None and (
        not args.cleanup_uid.strip() or not args.delete_on_success or args.from_cronjob
    ):
        parser.error("--cleanup-uid requires cleanup of an existing or scheduled Job.")
    if args.delete_on_success and not (args.from_cronjob or args.cleanup_uid):
        parser.error(
            "Cleanup of an observed Job requires its previously approved --cleanup-uid."
        )
    if args.from_cronjob and not args.job:
        parser.error("--from-cronjob needs --job, the name of the new Job.")
    if args.since and not args.cronjob:
        parser.error("--since needs --cronjob.")
    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        parser.error(f"--out {args.out} is a file or holds files already. Give a new folder.")
    namespace = args.namespace
    name, uid = args.job, args.cleanup_uid
    errors: list[str] = []
    if args.cronjob:
        default_since = datetime.now(UTC) - timedelta(seconds=SKEW_SECONDS)
        since = (args.since or default_since).replace(microsecond=0)
        watch = RunWatch(
            namespace, args.cronjob, since, timing=FollowTiming(watch=not args.no_watch)
        )
        deadline = clock() + args.timeout
        try:
            run = wait_for_run(
                watch, deadline=deadline, poll_seconds=args.poll, clock=clock, sleep=sleep
            )
        except KeyboardInterrupt:
            save_launch(
                args.out,
                "wait",
                "unread",
                f"CronJob {namespace}/{args.cronjob}",
                [*watch.errors, "Interrupted while waiting for a scheduled run."],
            )
            raise
        if isinstance(run, str):
            return launch_failure(
                args.out,
                "wait",
                run,
                f"CronJob {namespace}/{args.cronjob}",
                [WAIT_TEXT[run], *watch.errors],
            )
        errors = watch.errors
        name = run["metadata"]["name"]
        if args.cleanup_uid and args.cleanup_uid != uid_of(run):
            return launch_failure(
                args.out,
                "wait",
                "gone",
                f"Job {namespace}/{name}",
                ["The scheduled Job UID differs from the approved UID."],
            )
        uid = uid_of(run)
        print(f"CronJob {namespace}/{args.cronjob}: following its run {name}.")
    elif args.from_cronjob:
        launch = start_run(namespace, name, args.from_cronjob, args.out)
        if launch.outcome != "running":
            return launch_failure(
                args.out,
                launch.phase,
                launch.outcome,
                f"Job {namespace}/{name}",
                [launch.error],
            )
        uid = launch.uid
        print(f"Job {namespace}/{name}: made from CronJob {args.from_cronjob}.")
    follower = Follower(
        namespace=namespace,
        name=name,
        evidence=Evidence(args.out),
        log_every=args.log_every,
        timing=FollowTiming(args.expected_duration, watch=not args.no_watch),
        clock=clock,
        uid=uid,
        delete_on_success=args.delete_on_success,
        cleanup_uid=uid if args.delete_on_success else None,
        investigation_open=args.investigation_open,
        errors=errors,
    )
    outcome = follow(follower, timeout=args.timeout, poll_seconds=args.poll, sleep=sleep)
    logs = sum(len(runs) for runs in follower.runs.values())
    print(
        f"Job {namespace}/{name}: {outcome}. Pods: {len(follower.pods)}, "
        f"logs: {logs}, errors: {len(follower.errors)}, log gaps: {len(follower.gaps)}. "
        f"Evidence: {args.out}"
    )
    if follower.cleanup != "disabled":
        print(
            f"Job cleanup: {follower.cleanup}. See {args.out / 'summary.json'}.",
            file=sys.stderr if follower.cleanup == "unconfirmed" else sys.stdout,
        )
    if outcome == "succeeded" and follower.cleanup == "unconfirmed":
        return 5
    return EXIT_STATUS[outcome]


if __name__ == "__main__":
    kubectl.enable_access()
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    raise SystemExit(main())
