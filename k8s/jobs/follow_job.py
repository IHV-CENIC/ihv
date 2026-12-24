"""Follow one Kubernetes Job to its end, and save its evidence before NRP deletes its Pods.

Run it in the background from the repository root::

    python -m k8s.jobs.follow_job --job JOB --out tmp/tasks/<area>/<task>/job [-n NAMESPACE]

These options start, find, or delete the Job:

- ``--job JOB --from-cronjob CRONJOB`` first makes the Job from the CronJob, as
  ``kubectl create job --from`` does. This starts a run, so the approvals of a manual run of
  that CronJob apply. A Job with that name must not exist. A clear refusal of the create, such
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

The summary separates the Job outcome, investigation flag and capture status. A capture is
``limited`` when the restart count proves that older runs are beyond the previous log.
It is ``unverified`` when evidence still needs review. Check ``unresolved``, ``capture_limits``
and the archive before closing a review. A failed launch writes ``launch.json`` with its phase
and a redacted reason. Exit 2 can also mean a usage error or a failed Job.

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

The exit status has the classes of ``k8s/jobs/check_job.sh``, and one more:

- 0: the Job succeeded.
- 1: the Job still runs at ``--timeout``, or no run of the CronJob started.
- 2: the Job failed, the launch was refused, a name conflicted or the usage was invalid.
- 3: the Job or the CronJob does not exist, or it disappears or gets a new UID during the
  follow.
- 4: the create is uncertain or the Job is unreadable. Kubectl lacks access or each read
  fails for 30 minutes.

A usage error, such as an ``--out`` folder that holds files, exits 2, as in ``check_job.sh``.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any, Literal

from common.io import kubectl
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
    JobState,
    LogCursor,
    containers,
    event_time,
    first_line_time,
    inventory_gaps,
    job_state,
    pod_summary,
    read_cronjob,
    read_events,
    read_job,
    read_log,
    read_pods,
)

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


@dataclass
class Follower:
    """The follow of one Job: what it saved, and the reads that failed.

    Attributes:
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
    began: datetime = field(default_factory=lambda: datetime.now(UTC))
    job: dict[str, Any] | None = None
    mixed: list[str] = field(default_factory=list)
    investigation_open: bool = False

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
        self.uid = uid
        self.job = job
        self.evidence.write_json("job.json", job)
        try:
            pods = read_pods(self.namespace, str(uid))
        except READ_ERRORS as error:
            self.errors.append(f"read of the Pods: {error}")
            pods = []
        for pod in pods:
            pod_name = pod["metadata"]["name"]
            self.pods[pod_name] = pod
            self.evidence.write_json(f"pods/{pod_name}.json", pod)
            deleting = bool(pod["metadata"].get("deletionTimestamp"))
            for container in containers(pod):
                self.save_logs(container, force=deleting)
        if self.events_at is None or now - self.events_at >= self.log_every:
            self.save_events()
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
            self.errors.append(f"log of {container.pod}/{container.name}: {error}")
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
                self.errors.append(f"events of {name}: {error}")
                continue
            for event in listed:
                if event.get("involvedObject", {}).get("uid") in uids:
                    self.events[event["metadata"]["uid"]] = event
        self.events_at = self.clock()
        self.evidence.write_json("events.json", sorted(self.events.values(), key=event_time))

    def capture_status(self) -> tuple[list[str], list[str]]:
        """Separate known log history limits from evidence that still needs review.

        Return the capture limits and unresolved findings. A restart count includes
        earlier runs. A waiting container has no current run to count.
        """

        limits: list[str] = []
        unresolved = inventory_gaps(self.job or {}, self.pods.values())
        if self.errors:
            unresolved.append("Read failures need review")
        if self.gaps or self.mixed:
            unresolved.append("Check the gaps and mixed logs")
        for name, pod in self.pods.items():
            for row in containers(pod):
                label = f"{name}/{row.name}"
                runs = self.runs.get(row.key, {})
                if row.state == "waiting" or not row.run_id:
                    unresolved.append(f"{label}: missing container ID")
                missing = row.restarts + bool(row.run_id) - len(runs)
                if missing > 0:
                    if row.last_run_id and row.last_run_id in runs:
                        limits.append(f"{label}: {missing} earlier runs unavailable")
                    else:
                        unresolved.append(f"{label}: previous run unknown")
                if any(not cursor.done for cursor in runs.values()):
                    unresolved.append(f"{label}: final log read missing")
        return limits, unresolved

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
        final = outcome in ("succeeded", "failed")
        bundle = bundle_folder(self.namespace, self.job) if final else None
        limits, unresolved = self.capture_status()
        summary = {
            "capture": "unverified" if unresolved else "limited" if limits else "complete",
            "capture_limits": limits,
            "unresolved": unresolved,
            "investigation_open": self.investigation_open,
            "namespace": self.namespace,
            "job": self.name,
            "uid": self.uid,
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
            "deletion": "pending" if self.delete_on_success else None,
        }
        saved = self.evidence.write_json("summary.json", summary)
        if self.delete_on_success:
            summary["deletion"] = self.delete(outcome, bundle, unresolved)
            self.evidence.write_json("summary.next", summary).replace(saved)
        return summary

    def delete(self, outcome: Outcome, bundle: str | None, unresolved: list[str]) -> str:
        """Delete the Job after a full success, and return what happened.

        A full success has no failed read and no failed Pod. A Job with a failed Pod stays, so
        the failed-Job archive can write its ``bundle`` folder. The request carries the UID of
        the follow as a precondition, so the API server keeps a Job that has a new UID. Its
        Pods go in the background.
        """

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


def wait_for_run(
    watch: RunWatch,
    *,
    deadline: float,
    poll_seconds: float,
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
        sleep(poll_seconds)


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


def start_run(namespace: str, name: str, cronjob: str) -> Launch:
    """Make Job ``name`` from a CronJob, and return ``running`` with the UID of the Job.

    A clear refusal of the create gives ``failed``. Another failure, such as a timeout, can
    still make the Job. A new manual run could also belong to a peer. Report the observed
    UID for investigation. Only the create response confirms ownership.

    Returns:
        The launch result, with the original error on failure.
    """

    try:
        if read_job(namespace, name) is not None:
            return Launch(
                "conflict", "failed", error="the Job exists already. Give a new name."
            )
    except READ_ERRORS as error:
        return Launch("preflight", "unread", error=f"the read of the Job failed: {error}")
    try:
        return Launch("created", "running", uid=uid_of(create_job(namespace, name, cronjob)))
    except READ_ERRORS as error:
        failure = f"kubectl create job --from=cronjob/{cronjob} failed: {error}"
        if "(AlreadyExists)" in str(error):
            return Launch("conflict", "failed", error=failure)
        if REFUSED.search(str(error)):
            return Launch("refused", "failed", error=failure)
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
    poll_seconds: float,
    sleep: Callable[[float], None] = time.sleep,
) -> Outcome:
    """Poll the Job until it ends, disappears, or ``timeout`` passes, then save the summary."""

    deadline = follower.clock() + timeout
    while True:
        outcome = follower.poll()
        if outcome != "running" or follower.clock() >= deadline:
            break
        sleep(poll_seconds)
    follower.finish(outcome)
    return outcome


def launch_failure(
    folder: Path, phase: LaunchPhase, outcome: Outcome, target: str, errors: list[str]
) -> int:
    """Record an unsuccessful launch without reporting it as a failed workload."""

    Evidence(folder).write_json(
        "launch.json",
        {
            "phase": phase,
            "target": target,
            "outcome": outcome,
            "errors": errors,
        },
    )
    print(
        redact(f"{target}: {errors[-1]}"), file=sys.stdout if phase == "wait" else sys.stderr
    )
    return EXIT_STATUS[outcome]


def main(
    argv: Sequence[str] | None = None,
    *,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Follow the Job of the command line, print the outcome, and return the exit status."""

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
        "--investigation-open",
        action="store_true",
        help="keep the Job while diagnosis is open, even after success",
    )
    parser.add_argument("-n", "--namespace", default="ihv-cenic", help="namespace of the Job")
    parser.add_argument("--out", type=Path, required=True, help="evidence folder")
    parser.add_argument(
        "--timeout", type=float, default=172800, help="seconds to follow (default 48 h)"
    )
    parser.add_argument("--poll", type=float, default=15, help="seconds between two reads")
    parser.add_argument(
        "--log-every",
        type=float,
        default=300,
        help="seconds between two log and event reads of a running Job",
    )
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if args.from_cronjob and not args.job:
        parser.error("--from-cronjob needs --job, the name of the new Job.")
    if args.since and not args.cronjob:
        parser.error("--since needs --cronjob.")
    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        parser.error(f"--out {args.out} is a file or holds files already. Give a new folder.")
    namespace = args.namespace
    name, uid = args.job, None
    errors: list[str] = []
    if args.cronjob:
        default_since = datetime.now(UTC) - timedelta(seconds=SKEW_SECONDS)
        since = (args.since or default_since).replace(microsecond=0)
        watch = RunWatch(namespace, args.cronjob, since)
        deadline = clock() + args.timeout
        run = wait_for_run(
            watch, deadline=deadline, poll_seconds=args.poll, clock=clock, sleep=sleep
        )
        if isinstance(run, str):
            return launch_failure(
                args.out,
                "wait",
                run,
                f"CronJob {namespace}/{args.cronjob}",
                [WAIT_TEXT[run], *watch.errors],
            )
        errors = watch.errors
        name, uid = run["metadata"]["name"], uid_of(run)
        print(f"CronJob {namespace}/{args.cronjob}: following its run {name}.")
    elif args.from_cronjob:
        launch = start_run(namespace, name, args.from_cronjob)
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
        clock=clock,
        uid=uid,
        delete_on_success=args.delete_on_success,
        investigation_open=args.investigation_open,
        errors=errors,
    )
    outcome = follow(follower, timeout=args.timeout, poll_seconds=args.poll, sleep=sleep)
    logs = sum(len(runs) for runs in follower.runs.values())
    print(
        f"Job {namespace}/{name}: {outcome}. Pods: {len(follower.pods)}, "
        f"logs: {logs}, read errors: {len(follower.errors)}, log gaps: {len(follower.gaps)}. "
        f"Evidence: {args.out}"
    )
    return EXIT_STATUS[outcome]


if __name__ == "__main__":
    raise SystemExit(main())
