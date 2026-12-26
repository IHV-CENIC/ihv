"""Behavior of ``k8s/jobs/follow_job.py`` and ``k8s/jobs/job_evidence.py``."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
import inspect
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

import pytest

from common.io import kubectl
from common.io.kubectl import KubectlError
from k8s.failure_logging.failure_log_upload_settings import FailureLogUploadSettings
from k8s.jobs import follow_job, job_evidence
from tests.support.k8s_manifest_support import manifest_resource, pod_spec_of

# The real signatures, which each call to the fake must fit.
RUN = inspect.signature(kubectl.run)
RUN_JSON = inspect.signature(kubectl.run_json)

Poll = tuple[dict[str, Any] | None, list[dict[str, Any]]]
LogKey = tuple[str, str, bool]
MAIN: LogKey = ("work-a", "main", False)
MAIN_BEFORE: LogKey = ("work-a", "main", True)


def line(second: int, text: str, nanos: int = 0) -> str:
    """Return a log line as ``kubectl logs --timestamps`` prints it, without trailing zeros."""

    fraction = str(nanos).rjust(9, "0").rstrip("0")
    return f"2026-12-23T10:00:{second:02d}{'.' + fraction if fraction else ''}Z {text}\n"


def job(
    *conditions: str,
    uid: str = "uid-1",
    owner: str = "",
    created: str = "",
    manual: bool = False,
    failed: int = 0,
) -> dict[str, Any]:
    """Return a Job whose named conditions are true, made by CronJob ``nightly`` of ``owner``.

    With ``manual``, the Job has the annotation of ``kubectl create job --from``. ``failed`` is
    the count of its failed Pods. Each condition became true at 10:01:00.
    """

    rows = [
        {"type": name, "status": "True", "lastTransitionTime": "2026-12-23T10:01:00Z"}
        for name in conditions
    ]
    metadata: dict[str, Any] = {"name": "work", "uid": uid}
    if owner:
        metadata["ownerReferences"] = [{"kind": "CronJob", "name": "nightly", "uid": owner}]
    if created:
        metadata["creationTimestamp"] = created
    if manual:
        metadata["annotations"] = {"cronjob.kubernetes.io/instantiate": "manual"}
    return {"metadata": metadata, "status": {"conditions": rows, "failed": failed}}


def cronjob(
    active: tuple[str, ...] = (), last: str = "", suspend: bool = False
) -> dict[str, Any]:
    """Return CronJob ``nightly`` with these running Jobs and last scheduled time."""

    status: dict[str, Any] = {"active": [{"kind": "Job", "name": name} for name in active]}
    if last:
        status["lastScheduleTime"] = last
    return {
        "metadata": {"name": "nightly", "uid": "cj-uid"},
        "spec": {"suspend": suspend},
        "status": status,
    }


def pod(
    name: str,
    *statuses: dict[str, Any],
    init: tuple[dict[str, Any], ...] = (),
    deleting: bool = False,
) -> dict[str, Any]:
    """Return a Pod object with these container statuses."""

    metadata: dict[str, Any] = {"name": name, "uid": f"{name}-uid"}
    if deleting:
        metadata["deletionTimestamp"] = "2026-12-23T10:01:00Z"
    return {
        "metadata": metadata,
        "spec": {"nodeName": "node-a"},
        "status": {
            "phase": "Running",
            "initContainerStatuses": list(init),
            "containerStatuses": list(statuses),
        },
    }


def status(
    name: str, state: dict[str, Any], restarts: int, last_run: str, last_finished: str = ""
) -> dict[str, Any]:
    """Return a container status, with the run before it when ``last_run`` is set.

    ``last_finished`` is the end time of the run before it.
    """

    row: dict[str, Any] = {"name": name, "restartCount": restarts, "state": state}
    if last_run:
        last = {"exitCode": 1, "containerID": last_run}
        if last_finished:
            last["finishedAt"] = last_finished
        row["lastState"] = {"terminated": last}
    return row


def waiting(
    name: str, reason: str = "ContainerCreating", restarts: int = 0, last_run: str = ""
) -> dict[str, Any]:
    """Return the status of a waiting container."""

    return status(name, {"waiting": {"reason": reason}}, restarts, last_run)


def running(
    name: str,
    run: str = "run-1",
    restarts: int = 0,
    last_run: str = "",
    started: str = "",
    last_finished: str = "",
) -> dict[str, Any]:
    """Return the status of a running container that started at ``started``."""

    state = {"running": {"startedAt": started} if started else {}}
    return {**status(name, state, restarts, last_run, last_finished), "containerID": run}


def ended(
    name: str,
    code: int,
    reason: str = "Completed",
    run: str = "run-1",
    restarts: int = 0,
    last_run: str = "",
    last_finished: str = "",
    started: str = "",
) -> dict[str, Any]:
    """Return the status of a terminated container that started at ``started``."""

    detail = {"exitCode": code, "reason": reason, "containerID": run}
    if started:
        detail["startedAt"] = started
    return status(name, {"terminated": detail}, restarts, last_run, last_finished)


def from_second(text: str, since: str | None) -> str:
    """Return the lines from the whole second of ``since`` on, as the kubelet does."""

    if since is None:
        return text
    start = job_evidence.line_time(f"{since} ")
    assert start is not None
    return "".join(
        row
        for row in re.split(r"(?<=\n)", text)
        if (when := job_evidence.line_time(row)) is None or when[0] >= start[0]
    )


class FakeKubectl:
    """A kubectl stand-in that plays a list of polls, each a Job and its Pods.

    Each read of the Job moves to the next poll, and the last poll repeats. A log or an event
    list gives the next of its values at each read, and the last value repeats. A log value is
    the current log file, and an exception value raises.

    Attributes:
        polls: The Job and its Pods at each poll.
        index: Index of the current poll.
        logs: Values of each log, by Pod, container, and ``--previous``.
        events: Values of the events of each object name.
        job_error: An error that each read of the Job raises, else ``None``.
        reads: Number of reads of each log and event list.
        log_reads: Pod, container, ``--previous``, ``--since-time``, and poll of each log read.
        options: Keyword options of each kubectl call.
        cronjobs: Values of the CronJob at each read. An exception value raises.
        job_names: Name of each read of a Job.
        writes: Arguments of each ``create`` and ``delete`` call.
        write_error: An error that each ``create`` and ``delete`` raises, else ``None``. A
            delete whose UID precondition differs from the UID of the last poll raises a
            conflict, as the API server does.
    """

    def __init__(self, polls: list[Poll], logs: dict[LogKey, list[Any]] | None = None) -> None:
        self.polls = polls
        self.index = -1
        self.logs = logs or {}
        self.events: dict[str, list[list[dict[str, Any]]]] = {}
        self.job_error: Exception | None = None
        self.reads: Counter[tuple[object, ...]] = Counter()
        self.log_reads: list[tuple[str, str, bool, str | None, int]] = []
        self.options: list[dict[str, object]] = []
        self.cronjobs: list[Any] = [None]
        self.job_names: list[str] = []
        self.writes: list[tuple[str, ...]] = []
        self.write_error: Exception | None = None

    def next_value(self, values: list[Any], key: tuple[object, ...]) -> Any:
        """Return the value of this read of a key."""

        count = self.reads[key]
        self.reads[key] += 1
        return values[min(count, len(values) - 1)]

    def run_json(self, *args: str, **options: object) -> Any:
        """Answer the reads of the Job, its Pods, and events."""

        RUN_JSON.bind(*args, **options)
        self.options.append(options)
        if args[:2] == ("create", "job"):
            self.writes.append(args)
            if self.write_error is not None:
                raise self.write_error
            return job()
        if args[:2] == ("get", "cronjob"):
            value = self.next_value(self.cronjobs, ("cronjob",))
            if isinstance(value, Exception):
                raise value
            return value
        if args[:2] == ("get", "job"):
            self.job_names.append(args[2])
            if self.job_error is not None:
                raise self.job_error
            self.index = min(self.index + 1, len(self.polls) - 1)
            return self.polls[self.index][0]
        if args[:2] == ("get", "pods"):
            uid = (self.polls[self.index][0] or {})["metadata"]["uid"]
            assert args[3] == f"{job_evidence.UID_LABEL}={uid}"
            return {"items": self.polls[self.index][1]}
        name = args[3].split("=", 1)[1]
        return {"items": self.next_value(self.events.get(name, [[]]), ("events", name))}

    def run(self, *args: str, **options: object) -> str:
        """Answer a log read, or raise the error that the test gives for it."""

        RUN.bind(*args, **options)
        self.options.append(options)
        if args[:2] == ("delete", "--raw"):
            self.writes.append(args)
            if self.write_error is not None:
                raise self.write_error
            wanted = json.loads(str(options["input_text"]))["preconditions"]["uid"]
            if wanted != (self.polls[-1][0] or {})["metadata"]["uid"]:
                raise KubectlError(1, ["kubectl"], stderr="Error from server (Conflict): UID")
            return f"{args[2]} deleted\n"
        assert "--timestamps" in args
        since = next((a.split("=", 1)[1] for a in args if a.startswith("--since-time=")), None)
        key = (args[1], args[3], "--previous" in args)
        self.log_reads.append((*key, since, self.index))
        value = self.next_value(self.logs[key], key)
        if isinstance(value, Exception):
            raise value
        return from_second(str(value), since)


class Clock:
    """A clock that moves only when the follow sleeps.

    Attributes:
        now: Current time in seconds.
    """

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        """Return the current time."""

        return self.now

    def sleep(self, seconds: float) -> None:
        """Move the clock forward."""

        self.now += seconds


def launch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake: FakeKubectl, *options: str
) -> int:
    """Run the command with these options against the fake, and return its status."""

    monkeypatch.setattr(job_evidence.kubectl, "run_json", fake.run_json)
    monkeypatch.setattr(job_evidence.kubectl, "run", fake.run)
    clock = Clock()
    argv = ["--out", str(tmp_path / "out"), "--poll", "15", *options]
    return follow_job.main(argv, clock=clock, sleep=clock.sleep)


def follow_fake(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    fake: FakeKubectl,
    *options: str,
) -> tuple[int, dict[str, Any]]:
    """Follow Job ``work`` against the fake, and return its status and the saved summary."""

    exit_status = launch(monkeypatch, tmp_path, fake, "--job", "work", *options)
    summary = json.loads((tmp_path / "out/summary.json").read_text())
    return exit_status, summary


def test_a_job_that_succeeds_leaves_its_logs_events_and_summary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The follow saves each log, the Pods, the Job events, and a summary. It exits 0."""

    fake = FakeKubectl(
        [
            (job(), [pod("work-a", waiting("main"))]),
            (job(), [pod("work-a", running("main"))]),
            (job("Complete"), [pod("work-a", ended("main", 0))]),
        ],
        {MAIN: [line(1, "done")]},
    )
    fake.events = {
        "work": [
            [
                {"metadata": {"uid": "e1"}, "involvedObject": {"uid": "uid-1"}, "reason": "A"},
                {"metadata": {"uid": "e0"}, "involvedObject": {"uid": "old"}, "reason": "Old"},
            ]
        ],
        "work-a": [
            [
                {
                    "metadata": {"uid": "e2"},
                    "involvedObject": {"uid": "work-a-uid"},
                    "reason": "B",
                }
            ]
        ],
    }

    exit_status, summary = follow_fake(monkeypatch, tmp_path, fake)

    out = tmp_path / "out"
    assert exit_status == 0
    assert summary["outcome"] == "succeeded"
    assert summary["uid"] == "uid-1"
    assert (out / "logs/work-a/main.log").read_text() == line(1, "done")
    assert (out / "pods/work-a.json").exists()
    assert (out / "job.json").exists()
    assert [e["reason"] for e in json.loads((out / "events.json").read_text())] == ["A", "B"]
    container = summary["pods"][0]["containers"][0]
    assert container["exit_code"] == 0
    assert container["logs"] == ["logs/work-a/main.log"]
    assert summary["errors"] == []
    assert summary["gaps"] == []
    assert all(isinstance(options.get("timeout"), int) for options in fake.options)


def test_a_log_is_read_at_its_start_after_log_every_and_at_its_end(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The follow reads a running log once, then after ``--log-every``, then at its end."""

    polls: list[Poll] = [(job(), [pod("work-a", running("main"))]) for _ in range(4)]
    polls.append((job("Complete"), [pod("work-a", ended("main", 0))]))
    fake = FakeKubectl(polls, {MAIN: [line(0, "a"), line(0, "a") + line(31, "b")]})

    follow_fake(monkeypatch, tmp_path, fake, "--log-every", "30")

    # Polls come at 0, 15, 30, 45, and 60 s. Reads come at 0 s, at 30 s, and at the end.
    assert [(read[3], read[4]) for read in fake.log_reads] == [
        (None, 0),
        ("2026-12-23T10:00:00Z", 2),
        ("2026-12-23T10:00:31Z", 4),
    ]
    assert (tmp_path / "out/logs/work-a/main.log").read_text() == line(0, "a") + line(31, "b")


def test_a_saved_log_only_grows_when_the_kubelet_rotates_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A read after a rotation appends its new lines, and a lost part leaves a gap marker."""

    first, second, third = line(1, "one"), line(2, "two"), line(3, "three")
    fourth, fifth, sixth = line(4, "four"), line(5, "five"), line(6, "six")
    polls: list[Poll] = [(job(), [pod("work-a", running("main"))]) for _ in range(3)]
    polls.append((job("Complete"), [pod("work-a", ended("main", 0))]))
    fake = FakeKubectl(
        polls,
        # The second file still holds line 2. The third file lost lines 3 and 4.
        {MAIN: [first + second, second + third, fifth, fifth + sixth]},
    )

    _status, summary = follow_fake(monkeypatch, tmp_path, fake, "--log-every", "15")

    assert (tmp_path / "out/logs/work-a/main.log").read_text() == (
        first + second + third + job_evidence.GAP_LINE + fifth + sixth
    )
    assert summary["gaps"] == ["logs/work-a/main.log"]
    assert fourth not in (tmp_path / "out/logs/work-a/main.log").read_text()


def test_lines_of_the_same_second_are_saved_once() -> None:
    """A read from the whole second repeats saved lines, and the cursor drops only those."""

    cursor = job_evidence.LogCursor(Path("main.log"))
    early, same_a, same_b = line(7, "early", 1), line(7, "a", 5), line(7, "b", 5)

    assert cursor.take(early + same_a, ended=False) == (early + same_a, False)
    assert cursor.take(early + same_a + same_b, ended=False) == (same_b, False)
    assert cursor.take(early + same_a + same_b, ended=False) == ("", False)
    assert cursor.since == "2026-12-23T10:00:07.000000005Z"


def test_a_carriage_return_stays_inside_its_line() -> None:
    """A progress line with ``\\r`` waits for its ``\\n`` and then saves whole."""

    cursor = job_evidence.LogCursor(Path("main.log"))
    start = line(1, "start")
    progress = line(2, "10%\r20%").rstrip("\n")

    assert cursor.take(start + progress, ended=False) == (start, False)
    assert cursor.take(start + progress + "\r30%\n", ended=False) == (
        progress + "\r30%\n",
        False,
    )


def test_a_progress_record_keeps_each_update() -> None:
    """Text mode turns ``\\r`` into line ends. Lines without a time stay with their record."""

    cursor = job_evidence.LogCursor(Path("main.log"))
    start, bar = line(1, "start"), line(2, "10%")

    assert cursor.take(start + bar + "20%", ended=False) == (start + bar, False)
    assert cursor.pending == "20%"
    assert cursor.take(start + bar + "20%\n30%\n" + line(3, "done"), ended=False) == (
        "20%\n30%\n" + line(3, "done"),
        False,
    )
    assert cursor.take(line(3, "done") + line(4, "next"), ended=False) == (
        line(4, "next"),
        False,
    )


def test_a_rotation_gap_is_recorded_once() -> None:
    """After a gap, the cursor counts only the lines that remain. The next read has no gap."""

    cursor = job_evidence.LogCursor(Path("main.log"))
    first, second, fifth, sixth = line(1, "1"), line(2, "2"), line(5, "5"), line(6, "6")
    cursor.take(first + second, ended=False)

    assert cursor.take(fifth, ended=False) == (fifth, True)
    assert cursor.take(fifth, ended=False) == ("", False)
    assert cursor.take(fifth + sixth, ended=False) == (sixth, False)

    # A rotation that leaves an empty file gives one gap, not one at each read.
    empty = job_evidence.LogCursor(Path("main.log"))
    empty.take(first, ended=False)
    assert empty.take("", ended=False) == ("", True)
    assert empty.take("", ended=False) == ("", False)


def test_only_a_read_of_the_current_log_can_end_after_a_time() -> None:
    """A read of the run before a restart cannot hold lines of the next run, so it passes."""

    cursor = job_evidence.LogCursor(Path("main.log"))
    cursor.take(line(9, "last"), ended=True)
    when = job_evidence.line_time(line(9, "last"))
    assert when is not None

    assert not cursor.ends_after(when[0] - 4)
    cursor.read_current = True
    assert cursor.ends_after(when[0] - 1)
    assert not cursor.ends_after(when[0])


def test_a_line_without_its_end_waits_while_the_run_goes_on() -> None:
    """The last line of a running container can still grow, so the next read saves it."""

    cursor = job_evidence.LogCursor(Path("main.log"))
    start = line(1, "start")
    partial = line(2, "half").rstrip("\n")

    assert cursor.take(start + partial, ended=False) == (start, False)
    assert cursor.take(start + partial + " done\n", ended=False) == (
        partial + " done\n",
        False,
    )
    last = line(3, "end").rstrip("\n")
    assert cursor.take(partial + " done\n" + last, ended=True) == (last, False)


@pytest.mark.parametrize(
    ("earlier", "later"),
    [
        ("2026-12-23T10:00:00.1234Z x", "2026-12-23T10:00:00.12345Z x"),
        ("2026-12-23T10:00:00.9Z x", "2026-12-23T10:00:01Z x"),
        ("2026-12-23T17:59:59Z x", "2026-12-23T10:00:00-08:00 x"),
    ],
)
def test_line_times_compare_as_times(earlier: str, later: str) -> None:
    """Times without trailing zeros, and times in other zones, compare as times, not text."""

    first, second = job_evidence.line_time(earlier), job_evidence.line_time(later)

    assert first is not None and second is not None
    assert first < second


def test_a_failed_job_keeps_the_log_of_each_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A restart closes the log of the run before it, and the next run gets its own file."""

    fake = FakeKubectl(
        [
            (job(), [pod("work-a", running("main", run="run-1"))]),
            (
                job("Failed"),
                [
                    pod(
                        "work-a",
                        ended(
                            "main",
                            1,
                            "Error",
                            run="run-2",
                            restarts=1,
                            last_run="run-1",
                            # The last line of the run comes after this end time.
                            last_finished="2026-12-23T10:00:01Z",
                        ),
                    )
                ],
            ),
        ],
        {
            MAIN: [line(1, "first"), line(9, "second")],
            MAIN_BEFORE: [line(1, "first") + line(2, "first ends")],
        },
    )

    exit_status, summary = follow_fake(monkeypatch, tmp_path, fake)

    logs = tmp_path / "out/logs/work-a"
    assert exit_status == 2
    assert summary["outcome"] == "failed"
    assert (logs / "main.log").read_text() == line(1, "first") + line(2, "first ends")
    assert (logs / "main.2.log").read_text() == line(9, "second")
    assert summary["pods"][0]["containers"][0]["logs"] == [
        "logs/work-a/main.log",
        "logs/work-a/main.2.log",
    ]
    assert summary["mixed"] == []


def test_a_crash_loop_wait_still_saves_the_run_that_crashed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A container in back-off before its first restart still has the log of its crash read."""

    fake = FakeKubectl(
        [
            (
                job("Failed"),
                [pod("work-a", waiting("main", "CrashLoopBackOff", last_run="run-1"))],
            )
        ],
        {MAIN_BEFORE: [line(1, "crash")]},
    )

    follow_fake(monkeypatch, tmp_path, fake)

    assert (tmp_path / "out/logs/work-a/main.log").read_text() == line(1, "crash")


def test_a_missing_job_exits_3(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A Job that does not exist gives status 3 and a summary without Pods."""

    exit_status, summary = follow_fake(monkeypatch, tmp_path, FakeKubectl([(None, [])]))

    assert exit_status == 3
    assert summary["outcome"] == "gone"
    assert summary["pods"] == []


def test_a_job_created_again_ends_the_follow_of_the_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A new Job with the same name has a new UID, so the follow of the first one ends at 3."""

    fake = FakeKubectl([(job(), []), (job(uid="uid-2"), [])])

    exit_status, summary = follow_fake(monkeypatch, tmp_path, fake)

    assert exit_status == 3
    assert summary["uid"] == "uid-1"
    assert json.loads((tmp_path / "out/job.json").read_text())["metadata"]["uid"] == "uid-1"


def test_a_follow_refuses_an_out_folder_that_holds_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A second follow into the same folder would mix two copies of each log, so it exits 2."""

    (tmp_path / "out").mkdir()
    (tmp_path / "out/summary.json").write_text("{}")
    fake = FakeKubectl([(job(), [])])

    with pytest.raises(SystemExit) as stopped:
        follow_fake(monkeypatch, tmp_path, fake)

    assert stopped.value.code == 2
    assert fake.index == -1


def test_a_follow_refuses_an_out_path_that_is_a_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An ``--out`` path that names a file gives a usage error with status 2."""

    (tmp_path / "out").write_text("")

    with pytest.raises(SystemExit) as stopped:
        follow_fake(monkeypatch, tmp_path, FakeKubectl([(job(), [])]))

    assert stopped.value.code == 2


def test_a_job_that_runs_past_the_timeout_exits_1_with_its_log(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """At ``--timeout`` the follow reads the open logs once more and exits 1."""

    fake = FakeKubectl(
        [(job(), [pod("work-a", running("main"))])],
        {MAIN: [line(0, "early"), line(0, "early") + line(50, "late")]},
    )

    exit_status, summary = follow_fake(monkeypatch, tmp_path, fake, "--timeout", "40")

    assert exit_status == 1
    assert summary["outcome"] == "running"
    log = (tmp_path / "out/logs/work-a/main.log").read_text()
    assert log == line(0, "early") + line(50, "late")


def test_the_last_read_keeps_a_last_line_without_an_end(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """At ``--timeout`` no later read comes, so the follow saves the unfinished last line."""

    unfinished = line(1, "37%").rstrip("\n")
    fake = FakeKubectl(
        [(job(), [pod("work-a", running("main"))])], {MAIN: [line(0, "a") + unfinished]}
    )

    follow_fake(monkeypatch, tmp_path, fake, "--timeout", "40")

    assert (tmp_path / "out/logs/work-a/main.log").read_text() == line(0, "a") + unfinished


def test_a_failed_last_read_still_saves_the_held_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """When the Pod is gone at the end, the follow writes the line that a read held back."""

    unfinished = line(1, "37%").rstrip("\n")
    gone = KubectlError(1, ["kubectl", "logs"], "", 'pods "work-a" not found')
    fake = FakeKubectl(
        [(job(), [pod("work-a", running("main"))])], {MAIN: [line(0, "a") + unfinished, gone]}
    )

    _status, summary = follow_fake(monkeypatch, tmp_path, fake, "--timeout", "40")

    assert (tmp_path / "out/logs/work-a/main.log").read_text() == line(0, "a") + unfinished
    assert "not found" in summary["errors"][0]


def test_a_read_error_goes_into_the_summary_and_the_follow_goes_on(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The summary records a failed log read, and the follow saves a later read of the log."""

    error = KubectlError(1, ["kubectl", "logs"], "", "connection reset by peer")
    fake = FakeKubectl(
        [
            (job(), [pod("work-a", running("main"))]),
            (job("Complete"), [pod("work-a", ended("main", 0))]),
        ],
        {MAIN: [error, line(1, "saved")]},
    )

    exit_status, summary = follow_fake(monkeypatch, tmp_path, fake)

    assert exit_status == 0
    assert len(summary["errors"]) == 1
    assert "connection reset by peer" in summary["errors"][0]
    assert (tmp_path / "out/logs/work-a/main.log").read_text() == line(1, "saved")


def test_a_forbidden_read_ends_the_follow_as_unread(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A later read cannot fix an authorization error, so the follow stops at once with 4."""

    fake = FakeKubectl([(job(), [])])
    fake.job_error = KubectlError(
        1, ["kubectl"], "", 'Error from server (Forbidden): jobs.batch "work" is forbidden'
    )

    exit_status, summary = follow_fake(monkeypatch, tmp_path, fake)

    assert exit_status == 4
    assert summary["outcome"] == "unread"
    assert len(summary["errors"]) == 1
    assert fake.log_reads == []


def test_a_job_that_cannot_be_read_for_30_minutes_ends_as_unread(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Reads that fail on each poll for 30 minutes end the follow with status 4."""

    fake = FakeKubectl([(job(), [])])
    fake.job_error = KubectlError(1, ["kubectl"], "", "connection refused")

    exit_status, summary = follow_fake(monkeypatch, tmp_path, fake)

    assert exit_status == 4
    # Polls come each 15 s, from 0 s to 1800 s.
    assert len(summary["errors"]) == 1800 // 15 + 1


def test_a_pod_that_is_deleted_gets_its_log_read_at_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A deletion time on the Pod makes its log due before ``--log-every``."""

    fake = FakeKubectl(
        [
            (job(), [pod("work-a", running("main"))]),
            (job(), [pod("work-a", running("main"), deleting=True)]),
            (job("Failed"), []),
        ],
        {MAIN: [line(1, "start"), line(1, "start") + line(16, "last words")]},
    )

    follow_fake(monkeypatch, tmp_path, fake)

    assert [read[4] for read in fake.log_reads[:2]] == [0, 1]
    assert (tmp_path / "out/logs/work-a/main.log").read_text() == (
        line(1, "start") + line(16, "last words")
    )


def test_events_are_read_on_the_log_interval_and_kept_after_they_expire(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An event that Kubernetes removes later stays in ``events.json``."""

    early = {"metadata": {"uid": "e1"}, "involvedObject": {"uid": "uid-1"}, "reason": "Early"}
    late = {"metadata": {"uid": "e2"}, "involvedObject": {"uid": "uid-1"}, "reason": "Late"}
    polls: list[Poll] = [(job(), []) for _ in range(3)]
    polls.append((job("Complete"), []))
    fake = FakeKubectl(polls)
    fake.events = {"work": [[early], [late]]}

    follow_fake(monkeypatch, tmp_path, fake, "--log-every", "30")

    saved = json.loads((tmp_path / "out/events.json").read_text())
    assert [event["reason"] for event in saved] == ["Early", "Late"]
    # Event reads come at 0 s, at 30 s, and at the end.
    assert fake.reads[("events", "work")] == 3


def test_a_waiting_container_has_no_log_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A container that never started gets no log read, and an init container comes first."""

    fake = FakeKubectl(
        [
            (
                job("Failed"),
                [pod("work-a", waiting("main"), init=(ended("setup", 1, "Error"),))],
            )
        ],
        {("work-a", "setup", False): [line(1, "setup failed")]},
    )

    exit_status, summary = follow_fake(monkeypatch, tmp_path, fake)

    assert exit_status == 2
    assert [read[:3] for read in fake.log_reads] == [("work-a", "setup", False)]
    assert [c["name"] for c in summary["pods"][0]["containers"]] == ["setup", "main"]


@pytest.mark.parametrize(
    "secret",
    [
        "https://user:hunter2@example.invalid/x",
        "postgresql://app:hunter2@db.invalid:5432/map",
        "s3://key:hunter2/x@bucket/x",
        "export PGPASSWORD=hunter2",
        'PGPASSWORD="hunter2" psql',
        "password: 'hunter2'",
        '{"db_password": "hunter2"}',
        "rclone --s3-secret-access-key hunter2",
        "Authorization: Bearer hunter2abc",
        "Authorization: Token hunter2abc",
        "glpat-hunter2abc",
        "glptt-hunter2abc",
        "gldt-hunter2abc",
    ],
)
def test_saved_logs_and_objects_lose_credentials(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, secret: str
) -> None:
    """URL credentials, GitLab tokens, and literal secret values never reach the evidence."""

    completed = job("Complete")
    completed["metadata"]["annotations"] = {
        "source": secret,
        job_evidence.LAST_APPLIED: '{"value": "hunter2"}',
    }
    env = [
        {"name": "DB_PASSWORD", "value": "hunter2"},
        {"name": "SLACK_WEBHOOK_URL", "value": "hunter2"},
        {"name": "MODE", "value": "fast"},
        {"name": "SETTINGS", "value": secret},
    ]
    finished = pod("work-a", ended("main", 0))
    finished["spec"]["automountServiceAccountToken"] = False
    finished["spec"]["volumes"] = [
        {"name": "creds", "secret": {"secretName": "s3-credentials"}}
    ]
    finished["spec"]["containers"] = [
        {
            "name": "main",
            "env": env,
            "command": ["sh", "-c", "PGPASSWORD=hunter2 psql"],
            "args": ["--password", "hunter2", "--mode", "fast"],
        }
    ]
    fake = FakeKubectl([(completed, [finished])], {MAIN: [line(1, secret)]})

    follow_fake(monkeypatch, tmp_path, fake)

    for path in (tmp_path / "out").rglob("*"):
        if path.is_file():
            assert "hunter2" not in path.read_text()
    saved = json.loads((tmp_path / "out/pods/work-a.json").read_text())
    container = saved["spec"]["containers"][0]
    assert container["env"][2] == {"name": "MODE", "value": "fast"}
    assert container["args"] == ["--password", "[REDACTED]", "--mode", "fast"]
    assert saved["spec"]["automountServiceAccountToken"] is False
    assert saved["spec"]["volumes"][0]["secret"]["secretName"] == "s3-credentials"


def done_job(**metadata: Any) -> list[Poll]:
    """Return the polls of a Job that runs once and succeeds, with this metadata."""

    return [
        (job(**metadata), [pod("work-a", running("main"))]),
        (job("Complete", **metadata), [pod("work-a", ended("main", 0))]),
    ]


CREATE = ("create", "job", "work", "--from=cronjob/nightly", "-o", "json")
FROM_CRONJOB = ("--job", "work", "--from-cronjob", "nightly")


def test_from_cronjob_makes_the_job_and_follows_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``--from-cronjob`` makes the Job with ``kubectl create job --from``, then follows it."""

    fake = FakeKubectl([(None, []), *done_job()], {MAIN: [line(1, "done")]})

    exit_status = launch(monkeypatch, tmp_path, fake, *FROM_CRONJOB)

    assert exit_status == 0
    assert fake.writes == [CREATE]
    assert json.loads((tmp_path / "out/summary.json").read_text())["uid"] == "uid-1"


def test_from_cronjob_refuses_a_job_that_exists(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A Job with the name exists already, so nothing is made or followed: status 2."""

    fake = FakeKubectl(done_job())

    assert launch(monkeypatch, tmp_path, fake, *FROM_CRONJOB) == 2
    assert fake.writes == []
    assert "exists already" in capsys.readouterr().err


@pytest.mark.parametrize(
    "refusal",
    [
        "(Forbidden) cronjobs nightly",
        'error: failed to create job: admission webhook "job.nrp-nautilus.io" denied the '
        "request: Your pods resources utilization is too low",
    ],
)
def test_a_create_that_fails_and_makes_nothing_exits_2(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    refusal: str,
) -> None:
    """A refused create, with no Job after it, gives status 2 and the kubectl error.

    An admission webhook gives no reason in parentheses, and its denial is a refusal too.
    """

    fake = FakeKubectl([(None, [])])
    fake.write_error = KubectlError(1, ["kubectl"], stderr=refusal)

    assert launch(monkeypatch, tmp_path, fake, *FROM_CRONJOB) == 2
    assert fake.writes == [CREATE]
    assert fake.job_names == ["work"]
    assert "kubectl create job" in capsys.readouterr().err


@pytest.mark.parametrize("second_read", ["no Job", "read error", "other Job"])
def test_an_unclear_create_failure_without_our_job_does_not_exit_2(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    second_read: str,
) -> None:
    """After a timeout the Job can still appear, so no Job or no read gives status 4.

    A Job of that name that is no manual run of the CronJob is not ours: status 2.
    """

    seen: dict[str, Poll] = {
        "no Job": (None, []),
        "read error": (None, []),
        "other Job": (job(), []),
    }
    fake = FakeKubectl([(None, []), seen[second_read]])
    fake.write_error = subprocess.TimeoutExpired(["kubectl"], 60)
    if second_read == "read error":
        first = fake.run_json

        def fail_second(*args: str, **options: object) -> Any:
            """Answer the first Job read, and fail each later one."""

            if args[:2] == ("get", "job") and fake.job_names:
                raise KubectlError(1, ["kubectl"], stderr="Unable to connect")
            return first(*args, **options)

        fake.run_json = fail_second  # type: ignore[method-assign]

    status = launch(monkeypatch, tmp_path, fake, *FROM_CRONJOB)

    assert status == (2 if second_read == "other Job" else 4)
    assert "kubectl create job" in capsys.readouterr().err


def test_a_timed_out_create_cannot_identify_a_concurrent_manual_job(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A peer can use the same name and CronJob. Never adopt its UID after a timeout."""

    peer = job(owner="cj-uid", manual=True)
    fake = FakeKubectl([(None, []), (peer, []), *done_job()], {MAIN: [line(1, "done")]})
    fake.write_error = subprocess.TimeoutExpired(["kubectl"], 60)

    assert launch(monkeypatch, tmp_path, fake, *FROM_CRONJOB, "--delete-on-success") == 4
    assert fake.writes == [CREATE]
    assert not fake.log_reads
    assert not (tmp_path / "out/summary.json").exists()
    record = json.loads((tmp_path / "out/launch.json").read_text())
    assert record["phase"] == "uncertain"
    assert "uid-1" in record["errors"][0]
    assert "timed out" in record["errors"][0]


def test_a_name_taken_during_creation_is_a_conflict(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A race with a second creator is different from an admission failure."""

    fake = FakeKubectl([(None, [])])
    fake.write_error = KubectlError(1, ["kubectl"], stderr="(AlreadyExists) work")
    assert launch(monkeypatch, tmp_path, fake, *FROM_CRONJOB) == 2
    assert json.loads((tmp_path / "out/launch.json").read_text())["phase"] == "conflict"
    assert fake.writes == [CREATE]


def test_cronjob_waits_for_its_next_run_and_follows_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``--cronjob`` reads the CronJob until a Job of its own starts at or after ``--since``.

    The time of the Job counts in whole seconds, as the API gives it.
    """

    fake = FakeKubectl(
        done_job(owner="cj-uid", created="2026-12-23T10:00:00Z"), {MAIN: [line(1, "done")]}
    )
    fake.cronjobs = [cronjob(), cronjob(active=("work",))]
    options = ("--cronjob", "nightly", "--since", "2026-12-23T10:00:00.5Z")

    exit_status = launch(monkeypatch, tmp_path, fake, *options)

    assert exit_status == 0
    assert fake.reads[("cronjob",)] == 2
    summary = json.loads((tmp_path / "out/summary.json").read_text())
    assert (summary["job"], summary["uid"]) == ("work", "uid-1")


@pytest.mark.parametrize(
    ("since", "created"),
    [
        ("2026-12-23T09:59:00Z", "2026-12-23T10:00:01Z"),
        ("2026-12-23T10:00:30Z", "2026-12-23T10:00:40Z"),
    ],
)
def test_cronjob_reads_the_job_of_its_last_scheduled_time(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, since: str, created: str
) -> None:
    """A run that ended between two reads has the name that the controller gives it.

    Its creation time decides, so a Job made late after the minute of its schedule counts.
    """

    fake = FakeKubectl(done_job(owner="cj-uid", created=created), {MAIN: [line(1, "done")]})
    fake.cronjobs = [cronjob(last="2026-12-23T10:00:00Z")]
    options = ("--cronjob", "nightly", "--since", since)

    assert launch(monkeypatch, tmp_path, fake, *options) == 0
    # 2026-12-23T10:00:00Z is minute 29,967,000 after the epoch.
    assert fake.job_names[0] == "nightly-29967000"


@pytest.mark.parametrize(
    ("owner", "created", "manual"),
    [
        ("cj-uid", "2026-12-23T09:59:59Z", False),
        ("old-cj-uid", "2026-12-23T10:00:00Z", False),
        ("cj-uid", "2026-12-23T10:00:00Z", True),
    ],
)
def test_cronjob_skips_an_early_manual_or_foreign_job(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    owner: str,
    created: str,
    manual: bool,
) -> None:
    """A Job made before ``--since``, a manual run, or a Job of another CronJob: exit 1."""

    fake = FakeKubectl(done_job(owner=owner, created=created, manual=manual))
    fake.cronjobs = [cronjob(active=("work",))]
    options = ("--cronjob", "nightly", "--since", "2026-12-23T10:00:00Z", "--timeout", "60")

    exit_status = launch(monkeypatch, tmp_path, fake, *options)

    assert exit_status == 1
    assert fake.job_names == ["work"]
    assert "no run" in capsys.readouterr().out
    assert not (tmp_path / "out/summary.json").exists()


@pytest.mark.parametrize(
    ("value", "status"),
    [
        (None, 3),
        (KubectlError(1, ["kubectl"], stderr="Error from server (Forbidden): cronjobs"), 4),
    ],
)
def test_cronjob_that_is_missing_or_forbidden_ends_the_wait(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, value: object, status: int
) -> None:
    """A CronJob that does not exist gives status 3, and a forbidden read status 4."""

    fake = FakeKubectl(done_job())
    fake.cronjobs = [value]

    assert launch(monkeypatch, tmp_path, fake, "--cronjob", "nightly") == status


DELETE = ("delete", "--raw", "/apis/batch/v1/namespaces/ihv-cenic/jobs/work", "-f", "-")


def test_delete_on_success_deletes_the_job_after_its_evidence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """After a success with no failed read, the Job goes, and the summary says so."""

    fake = FakeKubectl(done_job(), {MAIN: [line(1, "done")]})

    exit_status, summary = follow_fake(
        monkeypatch, tmp_path, fake, "--delete-on-success", "--cleanup-uid", "uid-1"
    )

    assert exit_status == 0
    assert fake.writes == [DELETE]
    assert summary["deletion"] == "deleted"
    assert (tmp_path / "out/logs/work-a/main.log").read_text() == line(1, "done")


@pytest.mark.parametrize(
    "case", ["failed", "failed pods", "read error", "new uid", "delete error"]
)
def test_delete_on_success_keeps_a_job_without_a_full_success(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, case: str
) -> None:
    """A failed Job, failed Pods, a failed read, a new UID, or a failed delete keeps the Job.

    The failed-Job archive must read a Job with failed Pods before the Job goes.
    """

    polls = done_job()
    logs: dict[LogKey, list[Any]] = {MAIN: [line(1, "done")]}
    if case == "failed":
        polls[-1] = (job("Failed"), [pod("work-a", ended("main", 1))])
    if case == "failed pods":
        done = job("Complete", failed=1, created="2026-12-23T09:59:00Z")
        polls[-1] = (done, [pod("work-a", ended("main", 0))])
    if case == "read error":
        logs = {MAIN: [KubectlError(1, ["kubectl"], stderr="timeout"), line(1, "done")]}
    if case == "new uid":
        polls.append((job("Complete", uid="uid-2"), []))
    fake = FakeKubectl(polls, logs)
    if case == "delete error":
        fake.write_error = KubectlError(1, ["kubectl"], stderr="(InternalError) etcd")

    _, summary = follow_fake(
        monkeypatch, tmp_path, fake, "--delete-on-success", "--cleanup-uid", "uid-1"
    )

    assert (
        summary["deletion"]
        == {
            "failed": "not deleted: the outcome is failed",
            "failed pods": "not deleted: a Pod failed, so the archive must read the Job first",
            "read error": "not deleted: 1 reads failed",
            "new uid": "not deleted: the Job is gone, or it has a new UID",
            "delete error": "not confirmed: the delete failed, so the Job can still exist",
        }[case]
    )
    assert len(summary["errors"]) == (0 if case in ("failed", "failed pods", "new uid") else 1)
    assert fake.writes == ([DELETE] if case in ("new uid", "delete error") else [])


def test_a_job_without_delete_on_success_has_no_deletion(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Without ``--delete-on-success`` the follow deletes nothing, and says so as ``None``."""

    fake = FakeKubectl(done_job(), {MAIN: [line(1, "done")]})

    _, summary = follow_fake(monkeypatch, tmp_path, fake)

    assert summary["deletion"] is None
    assert fake.writes == []


@pytest.mark.parametrize(
    "options",
    [
        ("--job", "work", "--cronjob", "nightly"),
        ("--from-cronjob", "nightly"),
        ("--cronjob", "nightly", "--from-cronjob", "nightly"),
        ("--job", "work", "--since", "2026-12-23T10:00:00Z"),
        ("--cronjob", "nightly", "--since", "yesterday"),
    ],
)
def test_launch_options_that_do_not_fit_are_a_usage_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, options: tuple[str, ...]
) -> None:
    """Exactly one of ``--job`` and ``--cronjob``, and each option with its partner."""

    with pytest.raises(SystemExit) as stop:
        launch(monkeypatch, tmp_path, FakeKubectl(done_job()), *options)

    assert stop.value.code == 2


@pytest.mark.parametrize(
    ("conditions", "state"),
    [
        ((), "running"),
        (("SuccessCriteriaMet",), "running"),
        (("FailureTarget",), "running"),
        (("SuccessCriteriaMet", "Complete"), "succeeded"),
        (("FailureTarget", "Failed"), "failed"),
    ],
)
def test_a_job_ends_only_at_complete_or_failed(
    conditions: tuple[str, ...], state: str
) -> None:
    """The early conditions of a Job come before its Pods stop, so it still runs."""

    assert job_evidence.job_state(job(*conditions)) == state


@pytest.mark.parametrize(
    ("final", "bundle"),
    [
        (job("Failed"), "s3://ihv-cenic/_logs/job/ihv-cenic/work/20261223T100100Z/"),
        (
            job("Complete", failed=2, created="2026-12-23T09:59:00Z"),
            "s3://ihv-cenic/_logs/job/ihv-cenic/work/20261223T095900Z-failed-pods-2/",
        ),
        # At the timeout the count of failed Pods can still grow, so no folder is final.
        (job(failed=1, created="2026-12-23T09:59:00Z"), None),
        (job("Complete"), None),
    ],
)
def test_the_summary_names_the_archive_bundle_folder_of_a_job_with_a_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    final: dict[str, Any],
    bundle: str | None,
) -> None:
    """A Job that failed, or that succeeded with a failed Pod, gets its S3 bundle folder."""

    fake = FakeKubectl(
        [
            (job(), [pod("work-a", running("main"))]),
            (final, [pod("work-a", ended("main", 0))]),
        ],
        {MAIN: [line(1, "done")]},
    )

    # A Job that never ends polls until the timeout, so a short one keeps the case fast.
    _, summary = follow_fake(monkeypatch, tmp_path, fake, "--timeout", "40")

    assert summary["bundle"] == bundle


def test_the_bundle_folder_is_the_prefix_of_the_deployed_archive() -> None:
    """The folder is the prefix that the archive gives with its bucket, prefix, and namespaces.

    A new bucket or prefix in the manifest fails this test, so ``BUNDLE_ROOT`` changes with it.
    """

    cronjob = manifest_resource("k8s/monitoring/failed-job-archive.yaml", "CronJob")
    (container,) = pod_spec_of(cronjob)["containers"]
    env = {row["name"]: row.get("value") for row in container["env"]}
    settings = FailureLogUploadSettings(
        bucket=env["LOG_S3_BUCKET"],
        prefix=env["LOG_S3_PREFIX"],
        endpoint_url="",
        access_key_id="",
        secret_access_key="",
        region="",
    )
    command = container["command"]
    swept = [command[i + 1] for i, part in enumerate(command) if part == "--namespace"]
    prefix = settings.object_prefix("job", "nrp-thingsboard", "work", "20261223T100100Z")

    assert follow_job.ARCHIVED_NAMESPACES == tuple(swept)
    assert follow_job.bundle_folder("nrp-thingsboard", job("Failed")) == (
        f"s3://{settings.bucket}/{prefix}/"
    )
    # The archive reads no other namespace, so no folder appears there.
    assert follow_job.bundle_folder("other", job("Failed")) is None


def stamp(when: datetime) -> str:
    """Return a time as the API server gives it."""

    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.mark.parametrize(
    ("started_ago", "first_after", "marked"),
    [
        # The follow begins 2 hours after the run, and the log starts 30 minutes in.
        (7200, 1800, True),
        (7200, 30, False),
        # The follow saw the start of the run, so a quiet start is no rotation.
        (10, 300, False),
    ],
)
def test_a_log_that_starts_late_in_a_run_older_than_the_follow_gets_a_mark(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    started_ago: int,
    first_after: int,
    marked: bool,
) -> None:
    """A log that starts long after an older run started gets a mark and goes into the gaps.

    A rotation before the follow began can have removed its start.
    """

    start = datetime.now(UTC).replace(microsecond=0) - timedelta(seconds=started_ago)
    first = f"{stamp(start + timedelta(seconds=first_after))} first\n"
    # Only the first lines of a run can start late. A later read gets no mark.
    later = f"{stamp(start + timedelta(seconds=first_after + 100))} later\n"
    fake = FakeKubectl(
        [
            (job(), [pod("work-a", running("main", started=stamp(start)))]),
            (job("Complete"), [pod("work-a", ended("main", 0, started=stamp(start)))]),
        ],
        {MAIN: [first, first + later]},
    )

    _, summary = follow_fake(monkeypatch, tmp_path, fake)

    mark = job_evidence.LATE_LINE.format(seconds=first_after) if marked else ""
    assert (tmp_path / "out/logs/work-a/main.log").read_text() == mark + first + later
    assert summary["gaps"] == (["logs/work-a/main.log"] if marked else [])


@pytest.mark.parametrize("next_start", ["", "2026-12-23T10:00:19Z"])
@pytest.mark.parametrize("status_shows", ["running", "ended"])
def test_a_status_that_lags_a_restart_gets_the_run_before_read_again(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status_shows: str, next_start: str
) -> None:
    """Lines of the next run in the file of the run before get one mark and a full read.

    The kubelet serves the log of the next run while the Pod status still shows the run before.
    """

    before = running("main") if status_shows == "running" else ended("main", 1, "Error")
    restarted = ended(
        "main",
        1,
        "Error",
        run="run-2",
        restarts=1,
        last_run="run-1",
        last_finished="2026-12-23T10:00:05Z",
        # The first line of the next run comes one second after the run starts.
        started=next_start,
    )
    fake = FakeKubectl(
        [
            (job(), [pod("work-a", running("main"))]),
            (job(), [pod("work-a", before)]),
            (job("Failed"), [pod("work-a", restarted)]),
        ],
        {
            MAIN: [line(1, "first"), line(20, "second")],
            # The last line comes after the end time. A read of the run before a restart
            # cannot get lines of the next run, so it gets no second mark.
            MAIN_BEFORE: [line(1, "first") + line(2, "ends") + line(6, "flushed")],
        },
    )

    _, summary = follow_fake(monkeypatch, tmp_path, fake, "--log-every", "15")

    logs = tmp_path / "out/logs/work-a"
    assert (logs / "main.log").read_text() == (
        line(1, "first")
        + job_evidence.GAP_LINE
        + line(20, "second")
        + job_evidence.MIXED_LINE.format(finished="2026-12-23T10:00:05Z")
        + line(1, "first")
        + line(2, "ends")
        + line(6, "flushed")
    )
    assert (logs / "main.2.log").read_text() == line(20, "second")
    assert summary["mixed"] == ["logs/work-a/main.log"]


# The first restart has no back-off, so the next run can start in the second after the end.
@pytest.mark.parametrize("next_start", ["", "2026-12-23T10:00:16Z", "2026-12-23T10:00:06Z"])
def test_a_last_line_just_after_the_end_of_a_run_is_no_lag(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, next_start: str
) -> None:
    """A run whose last line has a time one second after its end keeps one copy of its log.

    The Pod status shows the end in time, so the read of the current log gets this run.
    """

    restarted = running(
        "main",
        run="run-2",
        restarts=1,
        last_run="run-1",
        started=next_start,
        last_finished="2026-12-23T10:00:05Z",
    )
    fake = FakeKubectl(
        [
            (job(), [pod("work-a", running("main"))]),
            (job(), [pod("work-a", ended("main", 1, "Error"))]),
            (job("Failed"), [pod("work-a", restarted)]),
        ],
        {
            MAIN: [line(1, "first"), line(1, "first") + line(6, "flushed"), line(16, "next")],
            MAIN_BEFORE: [line(1, "first") + line(6, "flushed")],
        },
    )

    _, summary = follow_fake(monkeypatch, tmp_path, fake, "--log-every", "15")

    logs = tmp_path / "out/logs/work-a"
    assert (logs / "main.log").read_text() == line(1, "first") + line(6, "flushed")
    assert (logs / "main.2.log").read_text() == line(16, "next")
    assert summary["mixed"] == []


@pytest.mark.parametrize("investigating", [False, True])
def test_lost_restarts_are_a_capture_limit_not_an_investigation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, investigating: bool
) -> None:
    """Only the last two runs remain. An open investigation still needs the Job."""

    last = ended("main", 0, run="r4", restarts=3, last_run="r3")
    fake = FakeKubectl(
        [(job("Complete"), [pod("work-a", last)])],
        {MAIN: [line(4, "done")], MAIN_BEFORE: [line(3, "restart")]},
    )
    flags = ["--investigation-open"] if investigating else []
    status, summary = follow_fake(
        monkeypatch, tmp_path, fake, "--delete-on-success", "--cleanup-uid", "uid-1", *flags
    )
    assert status == 0
    assert summary["capture"] == "limited"
    assert summary["capture_limits"] == ["work-a/main: 2 earlier runs unavailable"]
    assert summary["investigation_open"] is investigating
    assert fake.writes == ([] if investigating else [DELETE])


def test_missing_pods_require_review_before_cleanup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An empty Pod list alone cannot explain missing evidence."""

    complete = job("Complete")
    complete["status"]["succeeded"] = 1
    fake = FakeKubectl([(complete, [])])
    status, summary = follow_fake(
        monkeypatch, tmp_path, fake, "--delete-on-success", "--cleanup-uid", "uid-1"
    )
    assert status == 0
    assert summary["capture"] == "unverified"
    assert "Pod" in summary["unresolved"][0]
    assert fake.writes == []


def test_cronjob_wait_errors_reach_cleanup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A recovered API failure must survive the handoff from wait to follow."""

    fake = FakeKubectl(
        done_job(owner="cj-uid", created="2026-12-23T10:00:00Z"),
        {MAIN: [line(1, "done")]},
    )
    fake.cronjobs = [KubectlError(1, ["kubectl"], stderr="retry"), cronjob(active=("work",))]
    assert (
        launch(
            monkeypatch,
            tmp_path,
            fake,
            "--cronjob",
            "nightly",
            "--since",
            "2026-12-23T09:59:00Z",
            "--delete-on-success",
            "--cleanup-uid",
            "uid-1",
        )
        == 0
    )
    summary = json.loads((tmp_path / "out/summary.json").read_text())
    assert "retry" in summary["errors"][0]
    assert fake.writes == []


@pytest.mark.parametrize("phase", ["wait", "refused", "uncertain"])
def test_early_failures_leave_a_redacted_launch_record(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    phase: str,
) -> None:
    """A launch failure has a reason and a phase even if no Job was followed."""

    fake = FakeKubectl([(None, [])])
    reason = "timeout" if phase == "uncertain" else "(Forbidden)"
    error = KubectlError(1, ["kubectl"], stderr=f"{reason} password=privatevalue")
    if phase == "wait":
        fake.cronjobs = [error]
        options: tuple[str, ...] = ("--cronjob", "nightly")
    else:
        fake.write_error = error
        options = FROM_CRONJOB
    assert launch(monkeypatch, tmp_path, fake, *options) == (2 if phase == "refused" else 4)
    streams = capsys.readouterr()
    record = (tmp_path / "out/launch.json").read_text()
    assert "privatevalue" not in streams.out + streams.err + record
    assert json.loads(record)["phase"] == phase
    assert reason in record


def test_summary_is_durable_before_delete(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A failed summary write leaves the Job unchanged."""

    fake = FakeKubectl(done_job(), {MAIN: [line(1, "done")]})
    original = job_evidence.Evidence.write_json

    def no_space(evidence: job_evidence.Evidence, name: str, value: object) -> Path:
        if name == "summary.json":
            raise OSError("out of space")
        return original(evidence, name, value)

    monkeypatch.setattr(job_evidence.Evidence, "write_json", no_space)
    with pytest.raises(OSError, match="out of space"):
        follow_fake(
            monkeypatch, tmp_path, fake, "--delete-on-success", "--cleanup-uid", "uid-1"
        )
    assert fake.writes == []


def test_unseen_sidecar_still_needs_review(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A complete primary log alone cannot establish a complete Pod capture."""

    partly_seen = pod("work-a", ended("main", 0))
    partly_seen["spec"]["containers"] = [{"name": "main"}, {"name": "helper"}]
    fake = FakeKubectl([(job("Complete"), [partly_seen])], {MAIN: [line(1, "done")]})
    _, summary = follow_fake(
        monkeypatch, tmp_path, fake, "--delete-on-success", "--cleanup-uid", "uid-1"
    )
    assert "work-a/helper: no container status" in summary["unresolved"]
    assert not fake.writes


@pytest.mark.parametrize("target", [("--job", "work"), ("--cronjob", "nightly")])
def test_cleanup_requires_proof_of_job_ownership(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, target: tuple[str, str]
) -> None:
    """Observation alone cannot authorize cleanup of a scheduled or an existing run."""

    fake = FakeKubectl(done_job(), {MAIN: [line(1, "done")]})
    with pytest.raises(SystemExit) as stop:
        launch(monkeypatch, tmp_path, fake, *target, "--delete-on-success")
    assert stop.value.code == 2
    assert fake.writes == []
    assert fake.options == []


def test_watch_accepts_a_fragmented_event_without_waiting_for_eof() -> None:
    """A watch is a stream. The first chunk can stop inside an event header."""

    script = (
        "import time\n"
        "print('{', end='', flush=True)\n"
        "time.sleep(.05)\n"
        'print(\'"type":"DELETED","object":{}}\', flush=True)\n'
        "time.sleep(10)"
    )
    assert follow_job.watch_stream([sys.executable, "-c", script], 3) == ("changed", "")


def test_stalled_stream_ends_at_the_local_deadline() -> None:
    """The local timeout also stops a kubectl process waiting for a server reply."""

    command = [sys.executable, "-c", "import time; time.sleep(10)"]
    assert follow_job.watch_stream(command, 0.1) == ("timeout", "")


def test_scheduled_wait_watches_the_cronjob_and_rechecks_its_uid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An event wakes the GET. It does not approve the replacement's identity."""

    first = cronjob()
    first["metadata"]["resourceVersion"] = "21"
    replacement = cronjob()
    replacement["metadata"]["uid"] = "new"
    replies = iter([first, replacement])
    monkeypatch.setattr(follow_job, "read_cronjob", lambda *_: next(replies))
    requests: list[Any] = []

    class Client:
        """Grant only the precise watch that is being checked."""

        prefix = ["--context", "pinned"]

        def check(self, request: Any) -> str:
            """Record the scope of the access review."""

            requests.append(request)
            return "allowed"

    monkeypatch.setattr(follow_job, "pinned_access", Client)
    monkeypatch.setattr(follow_job, "watch_stream", lambda *_: ("changed", ""))
    clock = Clock()
    watch = follow_job.RunWatch("team", "nightly", datetime.now(UTC))
    result = follow_job.wait_for_run(
        watch, deadline=500, poll_seconds=None, clock=clock, sleep=clock.sleep
    )
    assert result == "gone" and clock.now == 0
    assert requests == [
        follow_job.AccessRequest("watch", "cronjobs", "team", "batch", "nightly")
    ]
