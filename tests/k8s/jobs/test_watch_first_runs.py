"""Behavior of ``k8s/jobs/watch_first_runs.py``, which follows the first run of each CronJob.

A fake cluster stands in for kubectl. It holds several CronJobs, their Jobs, Pods, and logs,
and it answers each read by namespace and name.
"""

from __future__ import annotations

from collections import Counter
import inspect
import json
from collections.abc import Sequence
from pathlib import Path
import re
from subprocess import CompletedProcess
from typing import Any

import pytest
import yaml

from common.io import kubectl
from common.io.kubectl import KubectlError
from k8s.images import apply_image_pin
from k8s.jobs import follow_job, job_evidence, watch_first_runs

RUN = inspect.signature(kubectl.run)
RUN_JSON = inspect.signature(kubectl.run_json)
NAMESPACE = "ihv-cenic"
CONTEXT_ID = "c" * 64
APPLIED_AT = "2026-12-23T10:00:00+00:00"
# With an image, the watch starts SKEW_SECONDS before the apply.
SKEWED = "2026-12-23T09:59:55+00:00"
IMAGE = f"registry.test/ihv/ihv-failure-runtime@sha256:{'b' * 64}"
OLD_IMAGE = f"registry.test/ihv/ihv-failure-runtime@sha256:{'a' * 64}"
FORBIDDEN = KubectlError(1, ["kubectl"], stderr="Error from server (Forbidden): cronjobs")


@pytest.fixture(autouse=True)
def fake_context(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fake apply and watch share a target without loading a kubeconfig."""

    monkeypatch.setattr(kubectl, "context_id", lambda: CONTEXT_ID)
    monkeypatch.setattr(kubectl, "active_context", lambda: CONTEXT_ID)


def cronjob(
    name: str,
    *,
    active: tuple[str, ...] = (),
    last: str = "",
    suspend: bool = False,
    pinned: bool = True,
) -> dict[str, Any]:
    """Return a CronJob with these running Jobs and this last scheduled time.

    Its job template names the new image in the init container. Without ``pinned``, it names
    the image only in an environment variable.
    """

    status: dict[str, Any] = {"active": [{"kind": "Job", "name": job} for job in active]}
    if last:
        status["lastScheduleTime"] = last
    init: dict[str, Any] = {
        "name": "install-runtime-scripts",
        "image": IMAGE if pinned else OLD_IMAGE,
    }
    if not pinned:
        init["env"] = [{"name": "RUNTIME_IMAGE", "value": IMAGE}]
    template = {"spec": {"template": {"spec": {"initContainers": [init]}}}}
    return {
        "metadata": {"name": name, "uid": f"{name}-uid"},
        "spec": {"suspend": suspend, "schedule": "*/30 * * * *", "jobTemplate": template},
        "status": status,
    }


def job(
    name: str, owner: str, created: str, *conditions: str, image: str = IMAGE
) -> dict[str, Any]:
    """Return a Job of CronJob ``owner``, made at ``created``, with these true conditions.

    The image is that of the init container, as in the failure runtime.
    """

    template = {
        "initContainers": [{"name": "install-runtime-scripts", "image": image}],
        "containers": [{"name": "main", "image": "registry.test/ihv/work@sha256:" + "c" * 64}],
    }
    return {
        "spec": {"template": {"spec": template}},
        "metadata": {
            "name": name,
            "uid": f"{name}-uid",
            "creationTimestamp": created,
            "ownerReferences": [{"kind": "CronJob", "name": owner, "uid": f"{owner}-uid"}],
        },
        "status": {
            "conditions": [
                {"type": kind, "status": "True", "lastTransitionTime": "2026-12-23T10:06:00Z"}
                for kind in conditions
            ],
        },
    }


def pod(name: str, exit_code: int) -> dict[str, Any]:
    """Return a Pod whose container ``main`` ended with this exit code."""

    detail = {
        "exitCode": exit_code,
        "containerID": f"containerd://{name}",
        "startedAt": "2026-12-23T10:05:00Z",
    }
    return {
        "metadata": {"name": name, "uid": f"{name}-uid"},
        "spec": {"nodeName": "node-a"},
        "status": {
            "phase": "Succeeded" if exit_code == 0 else "Failed",
            "containerStatuses": [
                {"name": "main", "restartCount": 0, "state": {"terminated": detail}}
            ],
        },
    }


class Cluster:
    """A kubectl stand-in for several CronJobs, by namespace and name.

    A CronJob or a Job gives the next of its values at each read, and the last value repeats.
    An exception value raises. A missing object gives ``None``, as ``--ignore-not-found`` does.

    Attributes:
        cronjobs: Values of each CronJob, by namespace and name.
        jobs: Values of each Job, by namespace and name.
        pods: Pods of each Job, by the UID of the Job.
        logs: Log of each container, by Pod and container name.
        reads: Count of the reads of each object.
        order: Name of each CronJob read, in order.
    """

    def __init__(self) -> None:
        self.cronjobs: dict[tuple[str, str], list[Any]] = {}
        self.jobs: dict[tuple[str, str], list[Any]] = {}
        self.pods: dict[str, list[dict[str, Any]]] = {}
        self.logs: dict[tuple[str, str], str] = {}
        self.reads: Counter[tuple[str, str, str]] = Counter()
        self.order: list[str] = []

    def next_value(self, kind: str, values: dict[tuple[str, str], list[Any]], key: Any) -> Any:
        """Return the value of this read of an object, or raise its exception."""

        found = values.get(key, [None])
        count = self.reads[(kind, *key)]
        self.reads[(kind, *key)] += 1
        value = found[min(count, len(found) - 1)]
        if isinstance(value, Exception):
            raise value
        return value

    def run_json(self, *args: str, **options: Any) -> Any:
        """Answer the reads of CronJobs, Jobs, Pods, and events."""

        RUN_JSON.bind(*args, **options)
        namespace = str(options["namespace"])
        if args[:2] == ("get", "cronjob"):
            self.order.append(args[2])
            return self.next_value("cronjob", self.cronjobs, (namespace, args[2]))
        if args[:2] == ("get", "job"):
            return self.next_value("job", self.jobs, (namespace, args[2]))
        if args[:2] == ("get", "pods"):
            uid = args[3].split("=", 1)[1]
            return {"items": self.pods.get(uid, [])}
        assert args[:2] == ("get", "events"), args
        return {"items": []}

    def run(self, *args: str, **options: Any) -> str:
        """Answer a log read with the lines from ``--since-time`` on."""

        RUN.bind(*args, **options)
        assert args[0] == "logs" and "--timestamps" in args
        text = self.logs.get((args[1], args[3]), "")
        since = next((a.split("=", 1)[1] for a in args if a.startswith("--since-time=")), None)
        start = job_evidence.line_time(f"{since} ") if since else None
        return "".join(
            row
            for row in re.split(r"(?<=\n)", text)
            if start is None or (when := job_evidence.line_time(row)) is None or when >= start
        )


class Clock:
    """A clock that moves only when the watch sleeps.

    Attributes:
        now: Current time in seconds.
        sleeps: Length of each sleep.
    """

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        """Return the current time."""

        return self.now

    def sleep(self, seconds: float) -> None:
        """Move the clock forward."""

        self.sleeps.append(seconds)
        self.now += seconds


def applied_file(tmp_path: Path, *rows: tuple[str, str], image: str | None = IMAGE) -> Path:
    """Write an applied file of apply_image_pin with these kinds and names, and return it.

    Each row names ``image``. With ``None``, the rows have no image, as in a hand-made file.
    """

    path = tmp_path / "stage.json"
    path.write_text(
        json.dumps(
            [
                {
                    "kind": kind,
                    "context_id": CONTEXT_ID,
                    "namespace": NAMESPACE,
                    "name": name,
                    "path": "k8s/x.yaml",
                    "applied_at": APPLIED_AT,
                    **({"image": image} if image else {}),
                }
                for kind, name in rows
            ]
        )
    )
    return path


def launch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cluster: Cluster, *options: str
) -> tuple[int, dict[str, Any], Clock]:
    """Run the watch against the cluster, and return its status, its summary, and the clock."""

    monkeypatch.setattr(job_evidence.kubectl, "run_json", cluster.run_json)
    monkeypatch.setattr(job_evidence.kubectl, "run", cluster.run)
    clock = Clock()
    argv = ["--out", str(tmp_path / "out"), "--poll", "60", "--timeout", "600", *options]
    status = watch_first_runs.main(argv, clock=clock, sleep=clock.sleep)
    summary = json.loads((tmp_path / "out/summary.json").read_text())
    return status, summary, clock


def outcomes(summary: dict[str, Any]) -> dict[str, tuple[str, str | None]]:
    """Return the outcome and the run of each CronJob of a summary."""

    return {row["cronjob"]: (row["outcome"], row["job"]) for row in summary["cronjobs"]}


def test_one_loop_follows_each_first_run_and_saves_its_evidence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each CronJob gets its own evidence folder, and the worst outcome gives the status."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "alpha")] = [
        cronjob("alpha"),
        cronjob("alpha", active=("a1",)),
    ]
    cluster.jobs[(NAMESPACE, "a1")] = [job("a1", "alpha", "2026-12-23T10:05:00Z", "Complete")]
    cluster.pods["a1-uid"] = [pod("a1-pod", 0)]
    cluster.logs[("a1-pod", "main")] = "2026-12-23T10:05:01Z alpha done\n"
    cluster.cronjobs[(NAMESPACE, "beta")] = [cronjob("beta", active=("b1",))]
    cluster.jobs[(NAMESPACE, "b1")] = [
        job("b1", "beta", "2026-12-23T10:00:00Z"),
        job("b1", "beta", "2026-12-23T10:00:00Z", "Failed"),
    ]
    applied = applied_file(tmp_path, ("CronJob", "alpha"), ("CronJob", "beta"))

    status, summary, clock = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert status == 2
    assert outcomes(summary) == {"alpha": ("succeeded", "a1"), "beta": ("failed", "b1")}
    assert summary["not_watched"] == []
    assert cluster.order == ["alpha", "beta", "alpha"]
    assert clock.sleeps == [60]
    alpha = tmp_path / "out" / NAMESPACE / "alpha"
    assert (alpha / "logs/a1-pod/main.log").read_text() == "2026-12-23T10:05:01Z alpha done\n"
    assert json.loads((alpha / "summary.json").read_text())["outcome"] == "succeeded"
    beta = json.loads((tmp_path / "out" / NAMESPACE / "beta/summary.json").read_text())
    assert (beta["job"], beta["outcome"]) == ("b1", "failed")
    row = summary["cronjobs"][0]
    assert (row["namespace"], row["since"], row["image"]) == (NAMESPACE, SKEWED, IMAGE)
    assert (row["schedule"], row["skipped_jobs"]) == ("*/30 * * * *", [])
    assert row["evidence"] == str(alpha)
    out = capsys.readouterr().out
    assert f"CronJob {NAMESPACE}/alpha: succeeded, run a1." in out
    assert f"CronJob {NAMESPACE}/beta: failed, run b1." in out


def test_a_run_from_before_the_apply_does_not_count(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A Job made over SKEW_SECONDS before the apply does not count, whatever its image."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "alpha")] = [cronjob("alpha", active=("old",))]
    cluster.jobs[(NAMESPACE, "old")] = [
        job("old", "alpha", "2026-12-23T09:59:54Z", "Complete")
    ]
    applied = applied_file(tmp_path, ("CronJob", "alpha"))

    status, summary, clock = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert status == 1
    assert outcomes(summary) == {"alpha": ("running", None)}
    assert cluster.reads[("job", NAMESPACE, "old")] == 1
    assert clock.now >= 600


def test_a_suspended_cronjob_ends_at_its_first_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A suspended CronJob starts no run, so it ends as suspended and gives status 0."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "held")] = [cronjob("held", suspend=True)]
    cluster.cronjobs[(NAMESPACE, "alpha")] = [
        cronjob("alpha"),
        cronjob("alpha", active=("a1",)),
    ]
    cluster.jobs[(NAMESPACE, "a1")] = [job("a1", "alpha", "2026-12-23T10:05:00Z", "Complete")]
    applied = applied_file(tmp_path, ("CronJob", "held"), ("CronJob", "alpha"))

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert status == 0
    assert outcomes(summary) == {"held": ("suspended", None), "alpha": ("succeeded", "a1")}
    assert cluster.order == ["held", "alpha", "alpha"]


def test_a_suspended_cronjob_with_a_run_since_the_apply_follows_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A run that started before the suspend still gets its follow."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "held")] = [cronjob("held", active=("h1",), suspend=True)]
    cluster.jobs[(NAMESPACE, "h1")] = [job("h1", "held", "2026-12-23T10:01:00Z", "Failed")]
    applied = applied_file(tmp_path, ("CronJob", "held"))

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert (status, outcomes(summary)) == (2, {"held": ("failed", "h1")})


def test_the_timeout_ends_each_open_watch_as_running(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """At the timeout, a run that still runs gets its summary, and no run gives none."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "slow")] = [cronjob("slow", active=("s1",))]
    cluster.jobs[(NAMESPACE, "s1")] = [job("s1", "slow", "2026-12-23T10:00:30Z")]
    cluster.cronjobs[(NAMESPACE, "idle")] = [cronjob("idle")]
    applied = applied_file(tmp_path, ("CronJob", "slow"), ("CronJob", "idle"))

    status, summary, clock = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert status == 1
    assert outcomes(summary) == {"slow": ("running", "s1"), "idle": ("running", None)}
    assert clock.sleeps == [60] * 10
    slow = json.loads((tmp_path / "out" / NAMESPACE / "slow/summary.json").read_text())
    assert (slow["job"], slow["outcome"]) == ("s1", "running")
    assert not (tmp_path / "out" / NAMESPACE / "idle/summary.json").exists()


def test_a_missing_cronjob_is_gone_and_a_forbidden_read_is_unread(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Neither ends the other watches, and the status is the highest of the outcomes."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "denied")] = [FORBIDDEN]
    applied = applied_file(tmp_path, ("CronJob", "missing"), ("CronJob", "denied"))

    status, summary, clock = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert status == 4
    assert outcomes(summary) == {"missing": ("gone", None), "denied": ("unread", None)}
    assert clock.sleeps == []
    denied = summary["cronjobs"][1]
    assert denied["errors"] == [f"read of the CronJob: {FORBIDDEN}"]


def test_a_brief_read_error_does_not_end_the_watch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A failed read that a later read fixes keeps the watch, and its error stays listed."""

    cluster = Cluster()
    error = KubectlError(1, ["kubectl"], stderr="Unable to connect to the server")
    cluster.cronjobs[(NAMESPACE, "alpha")] = [error, cronjob("alpha", active=("a1",))]
    cluster.jobs[(NAMESPACE, "a1")] = [job("a1", "alpha", "2026-12-23T10:05:00Z", "Complete")]
    applied = applied_file(tmp_path, ("CronJob", "alpha"))

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert (status, outcomes(summary)) == (0, {"alpha": ("succeeded", "a1")})
    assert summary["cronjobs"][0]["errors"] == [f"read of the CronJob: {error}"]


def test_read_errors_for_too_long_end_the_watch_as_unread(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Reads that fail for UNREAD_SECONDS in a row give up, before the timeout."""

    cluster = Cluster()
    error = KubectlError(1, ["kubectl"], stderr="Unable to connect to the server")
    cluster.cronjobs[(NAMESPACE, "alpha")] = [error]
    applied = applied_file(tmp_path, ("CronJob", "alpha"))

    status, summary, clock = launch(
        monkeypatch, tmp_path, cluster, "--applied", str(applied), "--timeout", "7200"
    )

    assert (status, outcomes(summary)) == (4, {"alpha": ("unread", None)})
    assert clock.now == follow_job.UNREAD_SECONDS


def test_a_good_read_ends_a_streak_of_read_errors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Errors between good reads never add up to UNREAD_SECONDS, so the watch keeps going."""

    cluster = Cluster()
    error = KubectlError(1, ["kubectl"], stderr="Unable to connect to the server")
    cluster.cronjobs[(NAMESPACE, "alpha")] = [error, cronjob("alpha")] * 4
    applied = applied_file(tmp_path, ("CronJob", "alpha"))
    options = ("--applied", str(applied), "--poll", "600", "--timeout", "4200")

    status, summary, clock = launch(monkeypatch, tmp_path, cluster, *options)

    assert (status, outcomes(summary)) == (1, {"alpha": ("running", None)})
    assert len(summary["cronjobs"][0]["errors"]) == 4
    assert clock.now == 4200


def test_a_job_made_again_after_the_find_is_gone(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The follow keeps the UID of the run that the find chose, not a new Job of its name."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "alpha")] = [cronjob("alpha", active=("a1",))]
    again = job("a1", "alpha", "2026-12-23T10:06:00Z", "Complete")
    again["metadata"]["uid"] = "a1-uid-2"
    cluster.jobs[(NAMESPACE, "a1")] = [job("a1", "alpha", "2026-12-23T10:05:00Z"), again]
    applied = applied_file(tmp_path, ("CronJob", "alpha"))

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert (status, outcomes(summary)) == (3, {"alpha": ("gone", "a1")})


def test_a_run_without_the_new_image_is_skipped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A Job made in the second of the apply can still run the old image, so it waits on."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "alpha")] = [
        cronjob("alpha", active=("early",)),
        cronjob("alpha", active=("early", "next")),
    ]
    early = job("early", "alpha", "2026-12-23T10:00:00Z", "Complete", image=OLD_IMAGE)
    cluster.jobs[(NAMESPACE, "early")] = [early]
    cluster.jobs[(NAMESPACE, "next")] = [
        job("next", "alpha", "2026-12-23T10:30:00Z", "Failed")
    ]
    applied = applied_file(tmp_path, ("CronJob", "alpha"))

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert (status, outcomes(summary)) == (2, {"alpha": ("failed", "next")})
    assert summary["cronjobs"][0]["skipped_jobs"] == ["early"]
    assert cluster.reads[("job", NAMESPACE, "early")] == 1
    out = capsys.readouterr().out
    assert f"CronJob {NAMESPACE}/alpha: Job early does not run the new image." in out


def test_an_image_lets_a_run_inside_the_clock_skew_count(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """With ``--image``, a run of the new image up to SKEW_SECONDS before the apply counts."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "alpha")] = [cronjob("alpha", active=("a1",))]
    cluster.jobs[(NAMESPACE, "a1")] = [job("a1", "alpha", "2026-12-23T09:59:55Z", "Complete")]
    options = ("--cronjob", f"{NAMESPACE}/alpha", "--since", APPLIED_AT, "--image", IMAGE)

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, *options)

    assert (status, outcomes(summary)) == (0, {"alpha": ("succeeded", "a1")})
    assert summary["cronjobs"][0]["since"] == SKEWED


def test_a_run_that_ended_between_two_reads_is_found_by_its_schedule(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A short run leaves ``status.active`` before the next read. Its scheduled name stays."""

    scheduled = "2026-12-23T10:30:00Z"
    name = follow_job.scheduled_name("alpha", follow_job.api_time(scheduled))
    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "alpha")] = [
        cronjob("alpha"),
        cronjob("alpha", last=scheduled),
    ]
    cluster.jobs[(NAMESPACE, name)] = [job(name, "alpha", "2026-12-23T10:30:01Z", "Complete")]
    applied = applied_file(tmp_path, ("CronJob", "alpha"))

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert (status, outcomes(summary)) == (0, {"alpha": ("succeeded", name)})


@pytest.mark.parametrize(
    "rows",
    [
        (),
        (("Deployment", "web"),),
        (("CronJob", "held"),),
    ],
)
def test_a_watch_without_a_succeeded_run_exits_1(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    rows: tuple[tuple[str, str], ...],
) -> None:
    """An empty stage, a stage of Deployments, or a suspended CronJob proves no new image."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "held")] = [cronjob("held", suspend=True)]
    applied = applied_file(tmp_path, *rows)

    status, _, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert status == 1
    assert "No run of the new image succeeded." in capsys.readouterr().out


def test_a_deployment_or_a_statefulset_is_listed_as_not_watched(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only a CronJob starts runs, so the watch names each other object and reads nothing."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "alpha")] = [cronjob("alpha", active=("a1",))]
    cluster.jobs[(NAMESPACE, "a1")] = [job("a1", "alpha", "2026-12-23T10:05:00Z", "Complete")]
    rows = (("Deployment", "web"), ("StatefulSet", "db"), ("CronJob", "alpha"))
    applied = applied_file(tmp_path, *rows)

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    others = [f"Deployment {NAMESPACE}/web", f"StatefulSet {NAMESPACE}/db"]
    assert (status, summary["not_watched"]) == (0, others)
    assert cluster.order == ["alpha"]
    assert f"Deployment {NAMESPACE}/web: not watched." in capsys.readouterr().out


def test_the_file_of_apply_image_pin_feeds_the_watch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The applied file that apply_image_pin writes is the file that the watch reads."""

    manifest = {
        "kind": "CronJob",
        "metadata": {"name": "alpha", "namespace": NAMESPACE},
        "spec": {"jobTemplate": {"spec": {"template": {"spec": {"image": IMAGE}}}}},
    }

    def run_pin(args: Sequence[str], stdin: str | None = None) -> CompletedProcess[str]:
        """Answer git grep, git show, kubectl get, diff, and apply for one new CronJob."""

        words = list(args)
        if words[:2] == ["kubectl", "get"]:
            return CompletedProcess(words, 0, "", "")
        if "grep" in words:
            return CompletedProcess(words, 0, "HEAD:k8s/alpha.yaml\n", "")
        if "cat-file" in words:
            return CompletedProcess(words, 1, "", "")
        if "show" in words:
            return CompletedProcess(words, 0, yaml.safe_dump(manifest), "")
        if words[:2] == ["kubectl", "diff"]:
            diff = f"--- a\n+++ b\n-  image: {OLD_IMAGE}\n+  image: {IMAGE}\n"
            return CompletedProcess(words, 1, diff, "")
        return CompletedProcess(words, 0, "cronjob.batch/alpha configured", "")

    applied = tmp_path / "stage-1.json"
    assert (
        apply_image_pin.main([IMAGE, "--apply", "--applied", str(applied)], run=run_pin) == 0
    )
    applied_at = json.loads(applied.read_text())[0]["applied_at"]
    assert json.loads(applied.read_text())[0]["context_id"] == CONTEXT_ID
    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "alpha")] = [cronjob("alpha", active=("a1",))]
    cluster.jobs[(NAMESPACE, "a1")] = [job("a1", "alpha", applied_at, "Complete")]

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert (status, outcomes(summary)) == (0, {"alpha": ("succeeded", "a1")})
    assert summary["cronjobs"][0]["image"] == IMAGE
    assert summary["context_id"] == CONTEXT_ID


@pytest.mark.parametrize("context_id", ["b" * 64, "", None])
def test_each_receipt_must_match_before_the_first_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, context_id: str | None
) -> None:
    """Even the last, unwatched Deployment must be from the pinned cluster."""

    cluster = Cluster()
    monkeypatch.setattr(kubectl, "run_json", cluster.run_json)
    path = applied_file(tmp_path, ("CronJob", "alpha"), ("Deployment", "web"))
    rows = json.loads(path.read_text())
    if context_id is None:
        del rows[1]["context_id"]
    else:
        rows[1]["context_id"] = context_id
    path.write_text(json.dumps(rows))
    out = tmp_path / "out"
    assert watch_first_runs.main(["--out", str(out), "--applied", str(path)]) == 2
    assert not cluster.order and not out.exists()


def test_cronjob_options_share_one_since_in_whole_seconds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``--since`` floors to whole seconds, as the creation time of a Job counts them."""

    cluster = Cluster()
    cluster.cronjobs[("other", "alpha")] = [cronjob("alpha", active=("a1",))]
    cluster.jobs[("other", "a1")] = [job("a1", "alpha", "2026-12-23T10:00:00Z", "Complete")]
    options = ("--cronjob", "other/alpha", "--since", "2026-12-23T10:00:00.5Z")

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, *options)

    assert (status, outcomes(summary)) == (0, {"alpha": ("succeeded", "a1")})
    assert summary["cronjobs"][0]["since"] == APPLIED_AT
    assert (tmp_path / "out/other/alpha/summary.json").exists()


@pytest.mark.parametrize(
    "options",
    [
        ("--cronjob", "ihv-cenic/alpha"),
        ("--cronjob", "alpha", "--since", APPLIED_AT),
        ("--cronjob", "ihv-cenic/Alpha", "--since", APPLIED_AT),
        ("--applied", "stage.json", "--since", APPLIED_AT),
        ("--applied", "stage.json", "--cronjob", "ihv-cenic/alpha"),
        ("--applied", "stage.json", "--image", IMAGE),
        (),
    ],
)
def test_a_usage_error_exits_2(tmp_path: Path, options: tuple[str, ...]) -> None:
    """Refuse a missing or extra --since, a bad CronJob name, and two sources."""

    with pytest.raises(SystemExit) as exit_info:
        watch_first_runs.main(["--out", str(tmp_path / "out"), *options])
    assert exit_info.value.code == 2


def test_an_out_folder_that_holds_files_is_refused(tmp_path: Path) -> None:
    """Evidence of an earlier watch stays, because the watch needs a new or empty folder."""

    out = tmp_path / "out"
    out.mkdir()
    (out / "summary.json").write_text("{}\n")
    applied = applied_file(tmp_path, ("CronJob", "alpha"))

    with pytest.raises(SystemExit) as exit_info:
        watch_first_runs.main(["--out", str(out), "--applied", str(applied)])
    assert exit_info.value.code == 2
    assert (out / "summary.json").read_text() == "{}\n"


@pytest.mark.parametrize(
    "text",
    [
        "{}",
        "[{}]",
        '[{"kind": "CronJob", "namespace": "ihv-cenic", "name": "alpha"}]',
        '[{"kind": "CronJob", "namespace": "ihv-cenic", "name": "Alpha",'
        f' "applied_at": "{APPLIED_AT}"}}]',
        '[{"kind": "CronJob", "namespace": "ihv-cenic", "name": "alpha", "applied_at": "x"}]',
        "not json",
        '["alpha"]',
    ],
)
def test_a_bad_applied_file_exits_2_and_reads_nothing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    text: str,
) -> None:
    """An applied file that is not a list of full entries stops the watch before a read."""

    cluster = Cluster()
    monkeypatch.setattr(job_evidence.kubectl, "run_json", cluster.run_json)
    path = tmp_path / "stage.json"
    path.write_text(text)

    status = watch_first_runs.main(["--out", str(tmp_path / "out"), "--applied", str(path)])

    assert status == 2
    assert cluster.order == []
    assert f"--applied {path}:" in capsys.readouterr().err
    assert not (tmp_path / "out/summary.json").exists()


def test_a_row_without_an_image_warns_and_counts_by_time_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A hand-made file without images still works, and the watch says what it cannot check."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "alpha")] = [cronjob("alpha", active=("a1",))]
    old_run = job("a1", "alpha", "2026-12-23T10:00:00Z", "Complete", image=OLD_IMAGE)
    cluster.jobs[(NAMESPACE, "a1")] = [old_run]
    applied = applied_file(tmp_path, ("CronJob", "alpha"), image=None)

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert (status, outcomes(summary)) == (0, {"alpha": ("succeeded", "a1")})
    assert summary["cronjobs"][0]["since"] == APPLIED_AT
    out = capsys.readouterr().out
    assert f"CronJob {NAMESPACE}/alpha: no image given, so only the time decides" in out


def test_a_cronjob_without_the_image_in_a_container_ends_as_unpinned(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """No run can show an image outside each container, so the watch ends at its first read."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "probe")] = [cronjob("probe", pinned=False)]
    cluster.cronjobs[(NAMESPACE, "alpha")] = [cronjob("alpha", active=("a1",))]
    cluster.jobs[(NAMESPACE, "a1")] = [job("a1", "alpha", "2026-12-23T10:05:00Z", "Complete")]
    applied = applied_file(tmp_path, ("CronJob", "probe"), ("CronJob", "alpha"))

    status, summary, clock = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert (status, outcomes(summary)) == (
        0,
        {"probe": ("unpinned", None), "alpha": ("succeeded", "a1")},
    )
    assert cluster.order == ["probe", "alpha"]
    assert clock.sleeps == []
    out = capsys.readouterr().out
    assert f"CronJob {NAMESPACE}/probe: its job template names {IMAGE} in no container." in out


def test_a_stage_of_unpinned_cronjobs_exits_1(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An unpinned CronJob proves no new image, so it alone cannot pass the stage."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "probe")] = [cronjob("probe", pinned=False)]
    applied = applied_file(tmp_path, ("CronJob", "probe"))

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert (status, outcomes(summary)) == (1, {"probe": ("unpinned", None)})


def test_a_failed_first_read_does_not_count_as_unpinned(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Before a good read, the watch knows no job template, so it waits for one."""

    cluster = Cluster()
    error = KubectlError(1, ["kubectl"], stderr="Unable to connect to the server")
    cluster.cronjobs[(NAMESPACE, "alpha")] = [error, cronjob("alpha", active=("a1",))]
    cluster.jobs[(NAMESPACE, "a1")] = [job("a1", "alpha", "2026-12-23T10:05:00Z", "Complete")]
    applied = applied_file(tmp_path, ("CronJob", "alpha"))

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert (status, outcomes(summary)) == (0, {"alpha": ("succeeded", "a1")})


def test_without_an_image_the_job_template_is_not_checked(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A row without an image cannot be unpinned, and the time alone picks the run."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "probe")] = [cronjob("probe", pinned=False, active=("p1",))]
    cluster.jobs[(NAMESPACE, "p1")] = [job("p1", "probe", "2026-12-23T10:05:00Z", "Complete")]
    applied = applied_file(tmp_path, ("CronJob", "probe"), image=None)

    status, summary, _ = launch(monkeypatch, tmp_path, cluster, "--applied", str(applied))

    assert (status, outcomes(summary)) == (0, {"probe": ("succeeded", "p1")})


def test_adaptive_stages_do_not_reread_every_job_for_the_fastest_target(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A long Job uses its own estimate while an idle CronJob backs off independently."""

    cluster = Cluster()
    cluster.cronjobs[(NAMESPACE, "alpha")] = [cronjob("alpha")]
    cluster.cronjobs[(NAMESPACE, "beta")] = [cronjob("beta", active=("b1",))]
    cluster.jobs[(NAMESPACE, "b1")] = [job("b1", "beta", "2026-12-23T10:00:00Z")]
    monkeypatch.setattr(job_evidence.kubectl, "run_json", cluster.run_json)
    monkeypatch.setattr(job_evidence.kubectl, "run", cluster.run)
    clock = Clock()
    stage = applied_file(tmp_path, ("CronJob", "alpha"), ("CronJob", "beta"))
    argv = [
        "--applied",
        str(stage),
        "--out",
        str(tmp_path / "out"),
        "--no-watch",
        "--timeout",
        "260",
        "--expected-duration",
        "7000",
    ]
    assert watch_first_runs.main(argv, clock=clock, sleep=clock.sleep) == 1
    assert clock.now == 260
    assert 114 <= clock.sleeps[0] <= 120
    assert cluster.reads[("cronjob", NAMESPACE, "alpha")] == 3
    assert cluster.reads[("job", NAMESPACE, "b1")] == 3  # Find, initial read and timeout.
