"""Follow one Kubernetes Job to its end, and save its evidence before NRP deletes its Pods.

Run it in the background from the repository root::

    python -m k8s.jobs.follow_job --job JOB --out tmp/tasks/<area>/<task>/job [-n NAMESPACE]

Each poll reads the Job and its Pods, and saves both. The follow saves the new lines of a
container log when it first sees the container. It saves them again each ``--log-every``
seconds while the container runs, and once more when the container ends or its Pod is deleted.
It reads the events on the same interval, because Kubernetes keeps an event for one hour. At
the end it saves ``summary.json``. A read that fails goes into the summary, and the follow goes
on. ``k8s/jobs/job_evidence.py`` describes the evidence folder. The ``--out`` folder must be
new or empty, so a second follow never mixes its logs with the logs of the first.

The exit status has the classes of ``k8s/jobs/check_job.sh``, and one more:

- 0: the Job succeeded.
- 1: the Job still runs at ``--timeout``.
- 2: the Job failed.
- 3: the Job does not exist, or it disappears or gets a new UID during the follow.
- 4: the follow cannot read the Job. Kubectl is not authorized, or each read fails for
  30 minutes.

A usage error, such as an ``--out`` folder that holds files, exits 2, as in ``check_job.sh``.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any, Literal

from common.io.kubectl import KubectlError
from k8s.jobs.job_evidence import (
    GAP_LINE,
    Container,
    Evidence,
    JobState,
    LogCursor,
    containers,
    event_time,
    job_state,
    pod_summary,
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
        gaps: Log files that can miss lines, because the kubelet rotated the log.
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

    def poll(self) -> Outcome:
        """Save the Job, its Pods, and the due logs and events, and return the Job state."""

        now = self.clock()
        try:
            job = read_job(self.namespace, self.name)
        except READ_ERRORS as error:
            self.errors.append(f"read of the Job: {error}")
            if self.unread_since is None:
                self.unread_since = now
            if DENIED.search(str(error)) or now - self.unread_since >= UNREAD_SECONDS:
                return "unread"
            return "running"
        self.unread_since = None
        uid = (job or {}).get("metadata", {}).get("uid")
        if job is None or (self.uid is not None and uid != self.uid):
            return "gone"
        self.uid = uid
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
        It is also due when the run ends, and when ``force`` is true.
        """

        self.seen[container.key] = container
        if container.last_run_id:
            cursor = self.cursor(container, container.last_run_id)
            if not cursor.done:
                self.read_run(container, cursor, previous=True, ended=True)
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
                self.read_run(container, cursor, previous=False, ended=ended)

    def cursor(self, container: Container, run_id: str) -> LogCursor:
        """Return the cursor of a run, and give a new run the next log file."""

        runs = self.runs.setdefault(container.key, {})
        if run_id not in runs:
            runs[run_id] = LogCursor(self.evidence.log_path(container, len(runs) + 1))
        return runs[run_id]

    def read_run(
        self, container: Container, cursor: LogCursor, *, previous: bool, ended: bool
    ) -> None:
        """Append the new lines of one run to its log file, and record a read error or gap."""

        try:
            text = read_log(self.namespace, container, previous=previous, since=cursor.since)
        except READ_ERRORS as error:
            self.errors.append(f"log of {container.pod}/{container.name}: {error}")
            return
        new, gap = cursor.take(text, ended=ended)
        if gap:
            self.gaps.append(self.evidence.relative(cursor.path))
            new = GAP_LINE + new
        self.evidence.append_log(cursor.path, new)
        cursor.read_at = self.clock()
        cursor.done = ended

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
        summary = {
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
        }
        self.evidence.write_json("summary.json", summary)
        return summary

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
    parser.add_argument("--job", required=True, help="Job name")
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
    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        parser.error(f"--out {args.out} is a file or holds files already. Give a new folder.")
    follower = Follower(
        namespace=args.namespace,
        name=args.job,
        evidence=Evidence(args.out),
        log_every=args.log_every,
        clock=clock,
    )
    outcome = follow(follower, timeout=args.timeout, poll_seconds=args.poll, sleep=sleep)
    logs = sum(len(runs) for runs in follower.runs.values())
    print(
        f"Job {args.namespace}/{args.job}: {outcome}. Pods: {len(follower.pods)}, "
        f"logs: {logs}, read errors: {len(follower.errors)}, log gaps: {len(follower.gaps)}. "
        f"Evidence: {args.out}"
    )
    return EXIT_STATUS[outcome]


if __name__ == "__main__":
    raise SystemExit(main())
