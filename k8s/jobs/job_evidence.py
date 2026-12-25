"""Read the state of a Kubernetes Job and save its evidence: the Job, Pods, events, and logs.

NRP deletes the Pods of a finished Job within hours, and their logs go with them. Only a failed
Job of ours leaves a bundle in S3 below ``_logs/job/``. So the follow saves the logs of each
container while its Pod exists.

The kubelet rotates a container log at a size limit, and it serves only the current file. So
the follow never replaces a saved log. Each read asks for the lines from the time of the last
saved line on. A ``LogCursor`` drops the lines that the saved log already holds. Each saved
line starts with the time that the container wrote it.

The evidence folder holds:

- ``job.json``: the last Job object that kubectl returned.
- ``pods/<pod>.json``: the last object of each Pod.
- ``logs/<pod>/<container>.log``: the log of the first run of a container that the follow
  saw. A restart starts a new run, with its own file: ``<container>.2.log``, then
  ``<container>.3.log``.
- ``events.json``: the events of the Job and of its Pods.
- ``summary.json``: the state of the Job and of each container, the log files, the read errors,
  the logs that can miss lines, and the logs that can hold lines of the next run.

A log file can hold one of these marks, which start with ``[follow_job:``:

- ``GAP_LINE``: lines can be missing between two reads. The kubelet rotated the log, or the
  read got the next run. In the second case, a ``MIXED_LINE`` comes later in the file.
- ``LATE_LINE``: a run started before the follow, and its log starts long after the start of
  the run. The kubelet can have rotated out the lines before it.
- ``MIXED_LINE``: the lines above it can belong to the next run, because the Pod status lagged
  the restart. After the mark comes the log of the run that the kubelet still keeps,
  read after its end.

Each saved log and each string value of a saved object goes through
``common.io.redaction.redact``. The saved Job and Pod objects also
lose the annotation ``kubectl.kubernetes.io/last-applied-configuration``. They also lose the
literal values of environment variables whose names look like secrets, and the value after a
secret option in ``args`` or ``command``, such as ``--password x``.
"""

from __future__ import annotations

import argparse
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
import json
import os
import tempfile
from pathlib import Path
import re
from typing import Any, Literal

from common.io import kubectl
from common.io.redaction import REDACTED, SECRET_NAME, redact

JobState = Literal["running", "succeeded", "failed"]
# The label with the Job UID that the Job controller gives each Pod of a Job.
UID_LABEL = "batch.kubernetes.io/controller-uid"
LAST_APPLIED = "kubectl.kubernetes.io/last-applied-configuration"
# An option without a value of its own, such as ``--password``, whose next item is a secret.
SECRET_OPTION = re.compile(rf"--?[\w.-]*(?:{SECRET_NAME.pattern})[\w.-]*", re.IGNORECASE)
REQUEST_SECONDS = 20
# The process limit stops a kubectl that stalls outside an API request, such as at a login.
PROCESS_SECONDS = 60
# Answers of the API server or of an admission webhook that mean that a create made nothing.
# A webhook denial has no reason in parentheses: "admission webhook ... denied the request".
REFUSED = re.compile(
    r"\((?:Forbidden|Unauthorized|Invalid|BadRequest|NotFound|AlreadyExists)\)"
    r"|denied the request"
)
# The form of a Pod or Job name: a DNS label.
DNS_LABEL = re.compile(r"[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?")
# The first read of a log moves the whole current log file, up to the rotation size.
LOG_REQUEST_SECONDS = 300
LOG_PROCESS_SECONDS = 360
# The time that ``kubectl logs --timestamps`` puts at the start of each line.
LINE_TIME = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(Z|[+-]\d\d:\d\d) ")
GAP_LINE = (
    "[follow_job: lines can be missing here. The kubelet rotated the log,"
    " or this read got the next run]\n"
)
LATE_LINE = (
    "[follow_job: the log starts {seconds} s after the run started."
    " The kubelet can have rotated out the lines before it]\n"
)
MIXED_LINE = (
    "[follow_job: lines above with a time after {finished}, when this run ended, can belong"
    " to the next run. The Pod status lagged the restart."
    " Next comes the log of this run that the kubelet still keeps]\n"
)


def dns_label(text: str) -> str:
    """Return a name that is a DNS label, the form that each Pod and Job name can take."""

    if DNS_LABEL.fullmatch(text) is None:
        raise argparse.ArgumentTypeError(
            f"{text} must be lowercase letters, digits, and hyphens, at most 63 characters."
        )
    return text


def object_option(text: str) -> tuple[str, str]:
    """Return the namespace and the name of a ``NAMESPACE/NAME`` option, each a DNS label."""

    namespace, slash, name = text.partition("/")
    if not slash:
        raise argparse.ArgumentTypeError(f"give NAMESPACE/NAME, not {text}")
    return dns_label(namespace), dns_label(name)


def new_folder(text: str) -> Path:
    """Return an evidence folder that is new or empty, so two runs never mix files."""

    path = Path(text)
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise argparse.ArgumentTypeError(
            f"{path} is a file or holds files. Give a new folder."
        )
    return path


def job_state(job: Mapping[str, Any]) -> JobState:
    """Return whether a Job runs, succeeded, or failed, from its ``Complete`` or ``Failed``.

    The conditions ``SuccessCriteriaMet`` and ``FailureTarget`` come before the Pods stop, so
    the Job still runs until ``Complete`` or ``Failed`` is true.
    """

    true_types = {
        row.get("type")
        for row in _items(job.get("status"), "conditions")
        if row.get("status") == "True"
    }
    if "Complete" in true_types:
        return "succeeded"
    if "Failed" in true_types:
        return "failed"
    return "running"


@dataclass(frozen=True)
class Container:
    """The state of one container of a Pod, from its container status.

    Attributes:
        pod: Pod name.
        name: Container name.
        state: ``waiting``, ``running``, or ``terminated``.
        restarts: Restart count.
        exit_code: Exit code of a terminated container, else ``None``.
        reason: Reason of a waiting or terminated container, such as ``OOMKilled``.
        run_id: Container ID of the run that runs or ended, else empty.
        last_run_id: Container ID of the run before it, from ``lastState``, else empty.
        started: Start time of the run of ``run_id``, as the API gives it, else empty.
        last_started: Start time of the run before it, else empty.
        last_finished: End time of the run before it, else empty.
    """

    pod: str
    name: str
    state: str
    restarts: int = 0
    exit_code: int | None = None
    reason: str = ""
    run_id: str = ""
    last_run_id: str = ""
    started: str = ""
    last_started: str = ""
    last_finished: str = ""

    @property
    def key(self) -> tuple[str, str]:
        """Return the Pod name and the container name."""

        return self.pod, self.name


def containers(pod: Mapping[str, Any]) -> list[Container]:
    """Return the init containers and the containers of a Pod, in the order of its spec."""

    name = pod["metadata"]["name"]
    status = pod.get("status")
    found = []
    for row in [
        *_items(status, "initContainerStatuses"),
        *_items(status, "containerStatuses"),
    ]:
        states = row.get("state") or {}
        state = next(iter(states), "waiting")
        detail = states.get(state) or {}
        last = (row.get("lastState") or {}).get("terminated") or {}
        run_id = (
            "" if state == "waiting" else detail.get("containerID") or row.get("containerID")
        )
        found.append(
            Container(
                pod=name,
                name=row["name"],
                state=state,
                restarts=int(row.get("restartCount", 0)),
                exit_code=detail.get("exitCode"),
                reason=detail.get("reason", ""),
                run_id=run_id or "",
                last_run_id=last.get("containerID") or "",
                started=detail.get("startedAt") or "",
                last_started=last.get("startedAt") or "",
                last_finished=last.get("finishedAt") or "",
            )
        )
    return found


@dataclass(frozen=True)
class Finding:
    """One gap in a capture. Unknown Pod UIDs and time ranges stay unset."""

    reason: str
    artifact: str
    pod_uid: str | None = None
    container: str | None = None
    interval: str | None = None
    resolution: str = "pending"


def inventory_findings(
    job: Mapping[str, Any], pods: Collection[Mapping[str, Any]]
) -> list[Finding]:
    """Match Pod attempts and container statuses to the records still available."""

    gaps: list[Finding] = []
    status = job.get("status") or {}
    expected = max(1, int(status.get("succeeded") or 0) + int(status.get("failed") or 0))
    if len(pods) < expected:
        gaps.append(Finding(f"Pod evidence: saw {len(pods)}, expected {expected}", "pods/"))
    for pod in pods:
        name = pod["metadata"]["name"]
        uid = pod["metadata"].get("uid")
        artifact = f"pods/{name}.json"
        observed = {row.name for row in containers(pod)}
        declared = {
            item["name"]
            for key in ("initContainers", "containers")
            for item in _items(pod.get("spec"), key)
        }
        if not observed and not declared:
            gaps.append(Finding(f"{name}: no container status", artifact, uid))
        for missing in sorted(declared - observed):
            gaps.append(
                Finding(f"{name}/{missing}: no container status", artifact, uid, missing)
            )
    return gaps


def inventory_gaps(job: Mapping[str, Any], pods: Collection[Mapping[str, Any]]) -> list[str]:
    """Return the missing Pod and container descriptions for health snapshots."""
    return [finding.reason for finding in inventory_findings(job, pods)]


def pod_summary(pod: Mapping[str, Any]) -> dict[str, str]:
    """Return the node and the phase of a Pod."""

    return {
        "node": pod.get("spec", {}).get("nodeName", ""),
        "phase": pod.get("status", {}).get("phase", ""),
    }


def scrub(value: Any) -> Any:
    """Return a Kubernetes object without its secrets, with each string value redacted.

    A manifest can hold a secret as the literal value of an environment variable, or as an
    item of ``args`` or ``command``. The annotation
    ``kubectl.kubernetes.io/last-applied-configuration`` holds the whole manifest. The keys
    stay, so a field name such as ``secretName`` never counts as a secret setting.
    """

    if isinstance(value, Mapping):
        return {
            key: _scrub_field(key, item) for key, item in value.items() if key != LAST_APPLIED
        }
    if isinstance(value, list):
        return [scrub(item) for item in value]
    if isinstance(value, str):
        return redact(value)
    return value


def _scrub_field(key: str, value: Any) -> Any:
    """Return the value of one field of a Kubernetes object, without its secrets."""

    if key == "env":
        return _scrub_env(value)
    if key in ("args", "command"):
        return _scrub_argv(value)
    return scrub(value)


def _scrub_argv(argv: Any) -> Any:
    """Return a command line without the item after a secret option, such as ``--password``."""

    if not isinstance(argv, list):
        return scrub(argv)
    return [
        REDACTED
        if index
        and isinstance(argv[index - 1], str)
        and SECRET_OPTION.fullmatch(argv[index - 1])
        else scrub(item)
        for index, item in enumerate(argv)
    ]


def _scrub_env(env: Any) -> Any:
    """Return an ``env`` list whose variables with secret names have no literal value."""

    if not isinstance(env, list):
        return scrub(env)
    return [
        {**row, "value": REDACTED}
        if isinstance(row, Mapping)
        and "value" in row
        and SECRET_NAME.search(str(row.get("name")))
        else scrub(row)
        for row in env
    ]


def first_line_time(text: str) -> tuple[int, int] | None:
    """Return the time of the first line of a text that starts with a time, else ``None``."""

    return next((when for row in text.split("\n") if (when := line_time(row))), None)


def line_time(line: str) -> tuple[int, int] | None:
    """Return the time at the start of a log line, as whole seconds and nanoseconds.

    Kubelet writes RFC 3339 times without the trailing zeros of the fraction, so two times
    compare in this form and not as text. A line without a time gives ``None``.
    """

    match = LINE_TIME.match(line)
    if match is None:
        return None
    whole, fraction, zone = match.groups()
    seconds = int(datetime.fromisoformat(whole + zone).timestamp())
    return seconds, int((fraction or "").ljust(9, "0"))


@dataclass
class LogCursor:
    """The saved part of the log of one run of a container.

    A record is a line that starts with a time, and the lines without a time after it. Text
    mode turns the ``\\r`` of a progress bar into a line end, so one kubelet record can come
    back as several lines.

    Attributes:
        path: Log file of the run.
        last: Time of the last saved record, or ``None`` before the first read.
        since: The same time as kubectl printed it, for ``--since-time``.
        at_last: Number of saved records with the time ``last``.
        trailing: Number of saved lines without a time in the last saved record.
        pending: The last line of the last read, held back because it had no end yet.
        read_at: Clock time of the last read, or ``None`` before the first read.
        done: Whether the run ended and the log was read after its end.
        read_current: Whether the last read was of the current log, not of the run before a
            restart. Only such a read can get lines of the next run, unless the Pod status lags
            two restarts.
    """

    path: Path
    last: tuple[int, int] | None = None
    since: str | None = None
    at_last: int = 0
    trailing: int = 0
    pending: str = ""
    read_at: float | None = None
    done: bool = False
    read_current: bool = False

    def ends_after(self, seconds: int) -> bool:
        """Return whether a read of the current log saved a line from after this second.

        After a restart, the kubelet serves the log of the next run. The Pod status can still
        show the run before, so a read of the current log saves lines of the next run. A read
        of the run before a restart gets that run, unless the status lags two restarts. Its
        last line can come after the end of the run and still belong to the run.
        """

        return self.read_current and self.last is not None and self.last[0] > seconds

    def take(self, text: str, *, ended: bool) -> tuple[str, bool]:
        """Return the new lines of a read, and whether lines can be missing before them.

        A read with ``--since-time`` starts at the whole second of ``since``, so it repeats
        the saved records of that second. This method drops them, keeps the lines that the
        last saved record gained, and moves the cursor to the last new record. Lines end only
        at ``\\n``. While the run goes on, a last line without an end can still grow, so the
        next read takes it.

        When the read holds fewer of the records at ``last`` than the cursor saved, the
        kubelet rotated them out, and lines can be missing. The cursor then counts only the
        records that remain, so the next read finds no new gap.
        """

        parts = text.split("\n")
        tail = parts.pop()
        lines = [part + "\n" for part in parts]
        if tail and ended:
            lines.append(tail)
        self.pending = "" if ended else tail
        had, expected = self.last, self.at_last
        new: list[str] = []
        repeated = 0
        for record in _records(lines):
            when = line_time(record[0])
            if when is None:
                if had is None:
                    new += record
                continue
            if had is not None and (when < had or (when == had and repeated < expected)):
                repeated += when == had
                if when == had and repeated == expected:
                    grown = record[1 + self.trailing :]
                    new += grown
                    self.trailing += len(grown)
                continue
            new += record
            if when == self.last:
                self.at_last += 1
            else:
                self.last, self.since, self.at_last = when, record[0].split(" ", 1)[0], 1
            self.trailing = len(record) - 1
        gap = had is not None and repeated < expected
        if gap and self.last == had:
            self.at_last -= expected - repeated
            self.trailing = 0
        return "".join(new), gap


def _records(lines: list[str]) -> list[list[str]]:
    """Group each line that starts with a time with the lines without a time after it."""

    records: list[list[str]] = []
    for line in lines:
        if records and line_time(line) is None:
            records[-1].append(line)
        else:
            records.append([line])
    return records


class Evidence:
    """The evidence folder of one Job. JSON writes replace files, and log writes append.

    Attributes:
        folder: The evidence folder.
    """

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)

    def write_json(self, name: str, value: object, *, exclusive: bool = False) -> Path:
        """Atomically save redacted JSON. An exclusive write must create a new file."""

        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(scrub(value), indent=1, sort_keys=True) + "\n"
        fd, temporary = tempfile.mkstemp(dir=path.parent)
        pending = Path(temporary)
        try:
            with os.fdopen(fd, "w") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            if exclusive:
                os.link(pending, path)
            else:
                pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)
        return path

    def log_path(self, container: Container, run: int) -> Path:
        """Return the log file of a run of a container.

        Run 1 is the first run of the container that the follow saw.
        """

        suffix = ".log" if run == 1 else f".{run}.log"
        return self.folder / "logs" / container.pod / f"{container.name}{suffix}"

    def relative(self, path: Path) -> str:
        """Return a path below the folder, relative to the folder."""

        return str(path.relative_to(self.folder))

    def append_log(self, path: Path, text: str) -> None:
        """Append the redacted text to a log file."""

        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as handle:
            handle.write(redact(text))


def read_job(namespace: str, name: str) -> dict[str, Any] | None:
    """Return the Job object, or ``None`` when the Job does not exist."""

    return read_object(namespace, "job", name)


def read_cronjob(namespace: str, name: str) -> dict[str, Any] | None:
    """Return the CronJob object, or ``None`` when the CronJob does not exist."""

    return read_object(namespace, "cronjob", name)


def read_object(namespace: str, kind: str, name: str) -> dict[str, Any] | None:
    """Return one object of a kind, or ``None`` when it does not exist."""

    found = kubectl.run_json(
        "get",
        kind,
        name,
        "--ignore-not-found",
        "-o",
        "json",
        namespace=namespace,
        request_timeout=REQUEST_SECONDS,
        timeout=PROCESS_SECONDS,
    )
    return found if isinstance(found, dict) else None


def read_pods(namespace: str, uid: str) -> list[dict[str, Any]]:
    """Return the Pods of a Job, by the UID label of the Job controller.

    The UID keeps out the Pods of an earlier Job with the same name.
    """

    found = kubectl.run_json(
        "get",
        "pods",
        "-l",
        f"{UID_LABEL}={uid}",
        "-o",
        "json",
        namespace=namespace,
        request_timeout=REQUEST_SECONDS,
        timeout=PROCESS_SECONDS,
    )
    return _items(found)


def read_log(
    namespace: str, container: Container, *, previous: bool = False, since: str | None = None
) -> str:
    """Return the log of the run of a container, or of the run before it, with line times.

    With ``since``, kubectl returns the lines from the whole second of that time on.
    """

    args = ["logs", container.pod, "-c", container.name, "--timestamps"]
    if previous:
        args.append("--previous")
    if since:
        args.append(f"--since-time={since}")
    return kubectl.run(
        *args,
        namespace=namespace,
        request_timeout=LOG_REQUEST_SECONDS,
        timeout=LOG_PROCESS_SECONDS,
    )


def read_events(namespace: str, name: str) -> list[dict[str, Any]]:
    """Return the events of the objects with this name."""

    found = kubectl.run_json(
        "get",
        "events",
        "--field-selector",
        f"involvedObject.name={name}",
        "-o",
        "json",
        namespace=namespace,
        request_timeout=REQUEST_SECONDS,
        timeout=PROCESS_SECONDS,
    )
    return _items(found)


def event_time(event: Mapping[str, Any]) -> str:
    """Return the time of an event: its last time, its event time, or its creation time."""

    return str(
        event.get("lastTimestamp")
        or event.get("eventTime")
        or event.get("metadata", {}).get("creationTimestamp")
        or ""
    )


def _items(value: object, key: str = "items") -> list[dict[str, Any]]:
    """Return the list below ``key`` of a mapping, or an empty list when it has none."""

    found = value.get(key) if isinstance(value, Mapping) else None
    return list(found) if isinstance(found, list) else []
