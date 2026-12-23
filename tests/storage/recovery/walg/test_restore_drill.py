"""Tests of the WAL-G restore drill: plan and restore like the retention, and never purge."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import inspect
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest
import yaml

from common.io import kubectl
from common.io.kubectl import KubectlError
from k8s.jobs import derived_job
from k8s.nodes.native_probe import QUIET_ENV
from storage.recovery.walg import restore_drill

ROOT = Path(__file__).resolve().parents[4]
RUN_JSON = inspect.signature(kubectl.run_json)
NOW = datetime(2027, 1, 2, 8, 0, tzinfo=UTC)
ARCHIVE = "cvat-postgres-walg"
CLAIM = "cvat-postgres-walg-retention-scratch"


def tracked_retentions() -> dict[str, str]:
    """Return each tracked retention CronJob, by archive name, with its manifest."""

    paths = subprocess.run(
        ["git", "-C", str(ROOT), "grep", "-l", "-e", "-walg-retention$", "--", "*.yaml"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    found = {}
    for path in paths:
        for document in yaml.safe_load_all((ROOT / path).read_text()):
            if isinstance(document, dict) and document.get("kind") == "CronJob":
                name = document["metadata"]["name"]
                if name.endswith("-walg-retention"):
                    found[name.removesuffix("-retention")] = path
    return found


def test_the_drill_knows_each_retention_cronjob_of_the_repository() -> None:
    """A new archive must join ARCHIVES, so each archive can have a drill."""

    assert restore_drill.ARCHIVES == tracked_retentions()


@pytest.mark.parametrize("archive", sorted(restore_drill.ARCHIVES))
def test_each_drill_plans_and_restores_like_the_retention_and_only_prints_the_result(
    archive: str, tmp_path: Path
) -> None:
    """The drill keeps plan and restore, prints the result for purge, and sends nothing."""

    text = restore_drill.render(archive, f"{archive}-drill", "HEAD", tmp_path)
    job = json.loads(text)
    source = derived_job.read_source(
        restore_drill.ARCHIVES[archive], "HEAD", "CronJob", f"{archive}-retention"
    )
    template = source.workload["spec"]["jobTemplate"]["spec"]
    pod, kept = job["spec"]["template"]["spec"], template["template"]["spec"]

    assert [c["name"] for c in pod["initContainers"]] == ["plan", "restore"]
    for step, before in zip(pod["initContainers"], kept["initContainers"], strict=True):
        assert (step["command"], step.get("args")) == (before["command"], before.get("args"))
        assert step["image"] == before["image"]
    (purge,) = pod["containers"]
    assert purge["command"] == restore_drill.READ_RESULT
    assert "args" not in purge
    for container in [*pod["initContainers"], purge]:
        values = {row["name"]: row.get("value") for row in container["env"]}
        assert QUIET_ENV.items() <= values.items()
    assert pod["volumes"] == kept["volumes"]
    assert job["spec"]["activeDeadlineSeconds"] == template["activeDeadlineSeconds"]
    assert job["metadata"]["namespace"] == source.workload["metadata"]["namespace"]
    assert "ownerReferences" not in job["metadata"]


def drill_job() -> dict[str, Any]:
    """Return a drill Job with the three steps."""

    def step(name: str, command: list[str]) -> dict[str, Any]:
        return {"name": name, "command": command}

    pod = {
        "initContainers": [step("plan", ["plan"]), step("restore", ["sh", "restore.sh"])],
        "containers": [step("purge", restore_drill.READ_RESULT)],
    }
    return {"spec": {"activeDeadlineSeconds": 7200, "template": {"spec": pod}}}


def test_render_refuses_a_drill_that_would_still_purge(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Without the print of the result, the purge step stays, and render writes nothing."""

    monkeypatch.setattr(restore_drill, "drill_changes", derived_job.Changes)

    with pytest.raises(ValueError, match="Step purge can delete"):
        restore_drill.render(ARCHIVE, "drill", "HEAD", tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_check_drill_takes_the_drill() -> None:
    """Plan, restore, and a print of the result pass."""

    restore_drill.check_drill(drill_job())


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda pod: pod["initContainers"].pop(), "drill knows only"),
        (lambda pod: pod["containers"].append({"name": "more"}), "drill knows only"),
        (lambda pod: pod["initContainers"][0].update(name="list"), "drill knows only"),
        (lambda pod: pod["containers"][0].update(command=["purge"]), "Step purge can delete"),
        (lambda pod: pod["initContainers"][1].update(args=["--DELETE"]), "restore can delete"),
        (lambda pod: pod["initContainers"][0].update(command=["wal-g", "delete"]), "plan can"),
    ],
)
def test_check_drill_refuses_other_steps_and_each_delete(change: Any, message: str) -> None:
    """A renamed, missing, or extra step, or a word that deletes, stops the drill."""

    job = drill_job()
    change(job["spec"]["template"]["spec"])

    with pytest.raises(ValueError, match=message):
        restore_drill.check_drill(job)


@pytest.mark.parametrize("deadline", [None, 0])
def test_check_drill_refuses_a_job_without_a_deadline(deadline: int | None) -> None:
    """A drill without a deadline could hold the scratch claim past the monthly run."""

    job = drill_job()
    job["spec"]["activeDeadlineSeconds"] = deadline

    with pytest.raises(ValueError, match="no deadline"):
        restore_drill.check_drill(job)


def test_check_drill_redacts_the_words_that_it_quotes() -> None:
    """The message quotes the command, which can hold a secret option."""

    job = drill_job()
    job["spec"]["template"]["spec"]["containers"][0]["args"] = ["--delete", "--token=abc"]

    with pytest.raises(ValueError, match="Step purge can delete") as refused:
        restore_drill.check_drill(job)
    assert "abc" not in str(refused.value)


def at(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    """Return a UTC time."""

    return datetime(year, month, day, hour, minute, tzinfo=UTC)


@pytest.mark.parametrize(
    ("schedule", "zone", "start", "end", "times"),
    [
        ("37 10 2 * *", None, at(2027, 1, 1), at(2027, 1, 3), [at(2027, 1, 2, 10, 37)]),
        ("37 10 2 * *", None, at(2027, 1, 2, 10, 37), at(2027, 1, 3), []),
        ("37 10 2 * *", None, at(2027, 1, 1), at(2027, 1, 2, 10, 37), []),
        ("0 0 1 * *", None, at(2026, 12, 31), at(2027, 1, 2), [at(2027, 1, 1)]),
        ("0 0 31 * *", None, at(2027, 4, 1), at(2027, 5, 30), []),
        (
            "37 2 2 * *",
            "America/Los_Angeles",
            at(2027, 1, 2),
            at(2027, 1, 3),
            [at(2027, 1, 2, 10, 37)],
        ),
        (" 5 1 3 * * ", None, at(2027, 2, 3, 1), at(2027, 2, 3, 2), [at(2027, 2, 3, 1, 5)]),
        (
            "0 0 31 * *",
            None,
            at(2027, 1, 31),
            at(2027, 8, 1),
            [at(2027, 3, 31), at(2027, 5, 31), at(2027, 7, 31)],
        ),
        ("59 23 1 * *", None, at(2027, 1, 1), at(2027, 1, 2), [at(2027, 1, 1, 23, 59)]),
    ],
)
def test_monthly_times_lists_each_run_between_start_and_end(
    schedule: str, zone: str | None, start: datetime, end: datetime, times: list[datetime]
) -> None:
    """Both ends are open, a month without the day has no run, and a zone moves the time."""

    assert restore_drill.monthly_times(schedule, zone, start, end) == times


@pytest.mark.parametrize(
    ("schedule", "message"),
    [
        ("37 10 2 * 1", "reads only a schedule"),
        ("*/5 * * * *", "reads only a schedule"),
        ("@monthly", "reads only a schedule"),
        ("37 10 2 1 *", "reads only a schedule"),
        ("60 10 2 * *", "names no time"),
        ("37 24 2 * *", "names no time"),
        ("37 10 0 * *", "names no time"),
        ("37 10 32 * *", "names no time"),
    ],
)
def test_monthly_times_refuses_another_form_or_a_time_that_is_not_there(
    schedule: str, message: str
) -> None:
    """The drill cannot place another form, so it must not guess or search without end."""

    with pytest.raises(ValueError, match=message):
        restore_drill.monthly_times(schedule, None, NOW, NOW + timedelta(days=1))


def mounts(claim: str) -> dict[str, Any]:
    """Return a Pod spec that mounts a claim."""

    return {"volumes": [{"name": "s", "persistentVolumeClaim": {"claimName": claim}}]}


def job_of(name: str, claim: str = CLAIM, done: str | None = None) -> dict[str, Any]:
    """Return a Job that mounts a claim, running or with a final condition."""

    conditions = [{"type": done, "status": "True"}] if done else []
    return {
        "metadata": {"name": name},
        "spec": {"template": {"spec": mounts(claim)}},
        "status": {"conditions": conditions},
    }


def pod_of(name: str, phase: str, claim: str = CLAIM) -> dict[str, Any]:
    """Return a Pod in a phase that mounts a claim."""

    return {"metadata": {"name": name}, "spec": mounts(claim), "status": {"phase": phase}}


def cronjob(**spec: Any) -> dict[str, Any]:
    """Return the live retention CronJob with changed spec fields."""

    return {"spec": {"schedule": "37 10 2 * *", "startingDeadlineSeconds": 3600, **spec}}


class FakeKubectl:
    """A kubectl stand-in for the reads of the drill guard.

    Attributes:
        jobs: The Jobs of the namespace.
        pods: The Pods of the namespace.
        cronjob: The retention CronJob, else ``None``.
        error: An error that each read raises, else ``None``.
        calls: Arguments and options of each read.
    """

    def __init__(self) -> None:
        self.jobs: list[dict[str, Any]] = []
        self.pods: list[dict[str, Any]] = []
        self.cronjob: dict[str, Any] | None = cronjob()
        self.error: BaseException | None = None
        self.calls: list[tuple[tuple[str, ...], dict[str, Any]]] = []

    def run_json(self, *args: str, **options: Any) -> Any:
        """Answer a list of Jobs or Pods, or the read of the CronJob."""

        RUN_JSON.bind(*args, **options)
        self.calls.append((args, options))
        if self.error is not None:
            raise self.error
        if args[:2] == ("get", "jobs"):
            return {"items": self.jobs}
        if args[:2] == ("get", "pods"):
            return {"items": self.pods}
        assert args[:3] == ("get", "cronjob", f"{ARCHIVE}-retention")
        return self.cronjob


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeKubectl:
    """Replace kubectl with a fake for the guard."""

    stand_in = FakeKubectl()
    monkeypatch.setattr(kubectl, "run_json", stand_in.run_json)
    return stand_in


def free(when: datetime = NOW, deadline: int = 7200) -> None:
    """Run the guard for the CVAT archive."""

    restore_drill.check_free(ARCHIVE, "ihv-cenic", deadline, when)


def test_the_guard_reads_the_namespace_of_the_drill(fake: FakeKubectl) -> None:
    """Each read names the namespace and has time limits."""

    free()

    assert [args[:2] for args, _ in fake.calls] == [
        ("get", "jobs"),
        ("get", "pods"),
        ("get", "cronjob"),
    ]
    for _, options in fake.calls:
        assert options["namespace"] == "ihv-cenic"
        assert options["request_timeout"] and options["timeout"]


@pytest.mark.parametrize(
    ("jobs", "pods", "busy"),
    [
        ([job_of("monthly")], [], "Job monthly runs"),
        ([job_of("monthly", done="FailureTarget")], [], "Job monthly runs"),
        ([], [pod_of("drill-x", "Pending")], "Pod drill-x is Pending"),
        ([], [pod_of("drill-x", "Running")], "Pod drill-x is Running"),
        ([], [pod_of("drill-x", "Unknown")], "Pod drill-x is Unknown"),
    ],
)
def test_the_guard_refuses_while_another_run_uses_the_claim(
    fake: FakeKubectl, jobs: list[dict[str, Any]], pods: list[dict[str, Any]], busy: str
) -> None:
    """Each restore empties the scratch claim, so two restores must never share it."""

    fake.jobs, fake.pods = jobs, pods

    with pytest.raises(restore_drill.Busy, match=busy):
        free()


def test_the_guard_ignores_ended_runs_and_other_claims(fake: FakeKubectl) -> None:
    """Finished Jobs and Pods, and Jobs and Pods of other claims, leave the claim free."""

    fake.jobs = [
        job_of("done", done="Complete"),
        job_of("failed", done="Failed"),
        job_of("other", claim="other"),
    ]
    fake.pods = [pod_of("a", "Succeeded"), pod_of("b", "Failed"), pod_of("c", "Running", "x")]

    free()


@pytest.mark.parametrize(
    ("when", "busy"),
    [
        (at(2027, 1, 2, 10, 37) - timedelta(seconds=7200 + 600 - 1), True),
        (at(2027, 1, 2, 10, 37) - timedelta(seconds=7200 + 600), False),
        (at(2027, 1, 2, 10, 37) + timedelta(seconds=3600 + 600 - 1), True),
        (at(2027, 1, 2, 10, 37) + timedelta(seconds=3600 + 600), False),
    ],
)
def test_the_guard_refuses_when_a_monthly_run_can_start_while_the_drill_runs(
    fake: FakeKubectl, when: datetime, busy: bool
) -> None:
    """The window runs from the start deadline before now to the drill deadline after now."""

    if busy:
        with pytest.raises(restore_drill.Busy, match="2027-01-02T10:37:00"):
            free(when)
    else:
        free(when)


@pytest.mark.parametrize("live", [None, cronjob(suspend=True)])
def test_a_missing_or_suspended_cronjob_starts_no_monthly_run(
    fake: FakeKubectl, live: dict[str, Any] | None
) -> None:
    """With no CronJob or a held one, only the claim decides."""

    fake.cronjob = live

    free(at(2027, 1, 2, 10, 30))


def test_the_guard_reads_the_live_schedule_and_zone(fake: FakeKubectl) -> None:
    """The live CronJob decides when the monthly run starts, not the committed one."""

    fake.cronjob = cronjob(schedule="0 3 2 * *", timeZone="America/Los_Angeles")

    with pytest.raises(restore_drill.Busy, match="2027-01-02T03:00:00-08:00"):
        free(at(2027, 1, 2, 10, 30))
    free(at(2027, 1, 2, 12, 10))


def test_a_cronjob_without_a_start_deadline_blocks_the_drill_for_a_day(
    fake: FakeKubectl,
) -> None:
    """A missed run without startingDeadlineSeconds can start later, so the window is a day."""

    fake.cronjob = cronjob(startingDeadlineSeconds=None)
    run = at(2027, 1, 2, 10, 37)

    with pytest.raises(restore_drill.Busy):
        free(run + timedelta(days=1, minutes=10) - timedelta(seconds=1))
    free(run + timedelta(days=1, minutes=10))


def test_a_start_deadline_of_zero_counts_as_zero(fake: FakeKubectl) -> None:
    """Zero is a value, not a missing setting."""

    fake.cronjob = cronjob(startingDeadlineSeconds=0)

    free(at(2027, 1, 2, 10, 47))


@pytest.mark.parametrize("reply", [[], "text", {"kind": "CronJob"}])
def test_a_cronjob_reply_that_is_no_cronjob_is_a_read_error(
    fake: FakeKubectl, reply: object
) -> None:
    """Only an empty reply means that the CronJob is not there. Another must not pass."""

    fake.cronjob = reply  # type: ignore[assignment]

    with pytest.raises(ValueError, match="gave no CronJob"):
        free()


def test_an_unknown_time_zone_is_a_read_error(fake: FakeKubectl) -> None:
    """The drill cannot place the run, so it must not start."""

    fake.cronjob = cronjob(timeZone="Mars/Olympus_Mons")

    with pytest.raises(ValueError, match="time zone 'Mars/Olympus_Mons' is not known"):
        free()


def test_a_list_reply_without_items_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """A reply that is not a list must not read as a free claim."""

    monkeypatch.setattr(kubectl, "run_json", lambda *args, **options: {"kind": "Status"})

    with pytest.raises(ValueError, match="gave no list"):
        free()


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replace the run of derived_job, and return each call."""

    calls: list[dict[str, Any]] = []

    def run(text: str, out: Path, **options: Any) -> int:
        """Record the call, and end as a success."""

        calls.append({"text": text, "out": out, **options})
        return 0

    monkeypatch.setattr(derived_job, "run", run)
    return calls


def text() -> str:
    """Return the bytes of a drill Job."""

    job = {"metadata": {"namespace": "ihv-cenic"}, "spec": {"activeDeadlineSeconds": 7200}}
    return json.dumps(job)


def test_run_starts_the_drill_when_the_claim_is_free(
    fake: FakeKubectl, started: list[dict[str, Any]], tmp_path: Path
) -> None:
    """A free claim passes the Job, the dry run, and the timeout to derived_job."""

    status = restore_drill.run(ARCHIVE, text(), tmp_path, dry_run=True, timeout=60, now=NOW)

    assert status == 0
    assert started == [{"text": text(), "out": tmp_path, "dry_run": True, "timeout": 60}]


@pytest.mark.parametrize(
    ("setup", "status", "message"),
    [
        (lambda fake: fake.jobs.append(job_of("monthly")), 2, "does not start"),
        (
            lambda fake: setattr(fake, "error", KubectlError(1, ["k"], "", "token=abc")),
            4,
            "read of ihv-cenic failed",
        ),
        (lambda fake: setattr(fake, "cronjob", cronjob(schedule="@monthly")), 4, "reads only"),
    ],
)
def test_run_starts_nothing_when_the_claim_is_busy_or_unread(
    fake: FakeKubectl,
    started: list[dict[str, Any]],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    setup: Any,
    status: int,
    message: str,
) -> None:
    """A busy claim gives 2, and a failed read gives 4. Neither makes a Job."""

    setup(fake)

    assert restore_drill.run(ARCHIVE, text(), tmp_path, dry_run=False, timeout=1, now=NOW) == (
        status
    )
    error = capsys.readouterr().err
    assert message in error
    assert "abc" not in error
    assert started == []


def test_main_names_the_drill_by_archive_and_time(tmp_path: Path) -> None:
    """Without --job-name, the name holds the archive and the UTC minute."""

    out = tmp_path / "out"

    assert restore_drill.main(["render", f"--archive={ARCHIVE}", f"--out={out}"], now=NOW) == 0
    job = json.loads((out / "job.json").read_text())
    assert job["metadata"]["name"] == "cvat-postgres-walg-drill-202701020800"
    params = json.loads((out / "params.json").read_text())
    assert params["changes"]["commands"] == {"purge": restore_drill.READ_RESULT}


def test_main_exits_2_for_a_revision_that_is_not_there(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A wrong revision stops the drill before it writes a Job, and the error is redacted."""

    argv = [
        "render",
        f"--archive={ARCHIVE}",
        f"--out={tmp_path / 'out'}",
        "--ref=rev-token=abc",
    ]

    assert restore_drill.main(argv, now=NOW) == 2
    assert not (tmp_path / "out/job.json").exists()
    error = capsys.readouterr().err
    assert "rev-token=" in error
    assert "abc" not in error


@pytest.mark.parametrize(
    "argv",
    [
        ["render", "--archive=nope", "--out=x"],
        ["render", f"--archive={ARCHIVE}", "--out=x", "--dry-run"],
        ["run", f"--archive={ARCHIVE}", "--out=x", "--job-name=Bad"],
    ],
)
def test_a_bad_option_is_a_usage_error(argv: list[str]) -> None:
    """An unknown archive, a dry render, or a bad name stops the parser with status 2."""

    with pytest.raises(SystemExit) as stop:
        restore_drill.parse_args(argv, NOW)
    assert stop.value.code == 2


def test_the_drill_changes_are_new_each_call() -> None:
    """A caller that edits the changes of one drill does not change the next."""

    first = restore_drill.drill_changes()
    first.commands["purge"].append("x")

    assert restore_drill.drill_changes().commands["purge"] == restore_drill.READ_RESULT
    assert restore_drill.READ_RESULT == ["cat", "/work/plan.json", "/work/restore.txt"]
