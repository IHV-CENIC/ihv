"""Behavior of ``k8s.images.verify_image``: a smoke Job of a new image from a consumer.

A fake runner stands in for Git: it resolves the revision, finds the files that name the image,
and serves the committed manifests. A test of ``run`` replaces ``derived_job.run``.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest
import yaml

from k8s.images import verify_image
from k8s.jobs import derived_job
from k8s.jobs.derived_job import QUIET_ENV

REPOSITORY = "registry.test/ihv/ihv-failure-runtime"
NEW = f"{REPOSITORY}@sha256:{'b' * 64}"
OLD = f"{REPOSITORY}@sha256:{'a' * 64}"
COMMIT = "c" * 40
NOW = datetime(2026, 12, 24, 2, 5, tzinfo=UTC)


def pod(*containers: tuple[str, str], init: tuple[str, str] | None = None) -> dict[str, Any]:
    """Return a Pod template of named containers with images, and an init container."""

    spec: dict[str, Any] = {
        "containers": [
            {"name": name, "image": image, "command": ["work"]} for name, image in containers
        ]
    }
    if init is not None:
        spec["initContainers"] = [{"name": init[0], "image": init[1], "command": ["install"]}]
    return {"spec": spec}


def workload(
    kind: str, name: str, template: dict[str, Any], namespace: str | None = "ihv-cenic"
) -> dict[str, Any]:
    """Return a CronJob, Job, Deployment, or StatefulSet with a Pod template."""

    metadata = {"name": name} | ({"namespace": namespace} if namespace else {})
    if kind == "CronJob":
        spec: dict[str, Any] = {
            "schedule": "1 2 * * *",
            "jobTemplate": {"spec": {"template": template}},
        }
    else:
        spec = {"template": template}
    return {"apiVersion": "v1", "kind": kind, "metadata": metadata, "spec": spec}


class GitRunner:
    """Answer ``git rev-parse``, ``git grep``, and ``git show`` from set files.

    Attributes:
        files: Text of each committed path.
        known: Whether the revision names a commit.
        grep_error: Error of a failed ``git grep``, else empty.
    """

    def __init__(self, files: dict[str, list[dict[str, Any]]]) -> None:
        self.files = {path: yaml.safe_dump_all(docs) for path, docs in files.items()}
        self.known = True
        self.grep_error = ""

    def __call__(
        self, args: Sequence[str], stdin: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Answer one Git command."""

        words = list(args)
        if "rev-parse" in words:
            return subprocess.CompletedProcess(
                words, 0 if self.known else 1, COMMIT if self.known else "", ""
            )
        if "grep" in words and self.grep_error:
            return subprocess.CompletedProcess(words, 128, "", self.grep_error)
        if "grep" in words:
            reference = words[words.index("-e") + 1]
            paths = [path for path, text in self.files.items() if reference in text]
            return subprocess.CompletedProcess(
                words, 0 if paths else 1, "".join(f"{COMMIT}:{p}\n" for p in paths), ""
            )
        if "cat-file" in words:
            return subprocess.CompletedProcess(words, 1, "", "")
        assert "show" in words, words
        return subprocess.CompletedProcess(
            words, 0, self.files[words[-1].split(":", 1)[1]], ""
        )


def standard_files() -> dict[str, list[dict[str, Any]]]:
    """Return manifests with consumers, templates, and workloads of other images."""

    return {
        "storage/k8s/backup.yaml": [
            workload(
                "CronJob",
                "zeta-backup",
                pod(("backup", "rclone:1"), init=("install-runtime-scripts", NEW)),
            ),
            workload("CronJob", "alpha-health", pod(("health", NEW))),
            workload("CronJob", "old-image", pod(("health", OLD))),
        ],
        "k8s/jobs/templates.yaml": [
            workload("Job", "__PLACEHOLDER__", pod(("check", NEW))),
            workload("Job", "no-namespace", pod(("check", NEW)), namespace=None),
            workload("StatefulSet", "db", pod(("db", NEW))),
            workload("Deployment", "beta-web", pod(("web", NEW), ("proxy", "nginx:1"))),
        ],
        "notebooks/k8s/check.yaml": [
            workload("Job", "gamma-check", pod(("check", NEW)), namespace="nrp-thingsboard")
        ],
    }


@pytest.fixture(autouse=True)
def no_cluster(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail a test that would create a Job, unless the test replaces ``derived_job.run``."""

    def refuse(*args: object, **options: object) -> int:
        """Refuse the cluster call."""

        raise AssertionError("A test must not create a Job.")

    monkeypatch.setattr(derived_job, "run", refuse)


def launch(runner: GitRunner, *argv: str) -> int:
    """Run the command against the fake runner at a fixed time."""

    return verify_image.main(list(argv), run=runner, now=lambda: NOW)


def test_list_prints_each_consumer_in_order_and_skips_templates(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Only a CronJob, Job, or Deployment with a namespace and a real name counts."""

    assert launch(GitRunner(standard_files()), "list", NEW) == 0

    assert capsys.readouterr().out.splitlines() == [
        "ihv-cenic/alpha-health CronJob storage/k8s/backup.yaml health",
        "ihv-cenic/beta-web Deployment k8s/jobs/templates.yaml web (others: proxy)",
        "ihv-cenic/zeta-backup CronJob storage/k8s/backup.yaml install-runtime-scripts"
        " (others: backup)",
        "nrp-thingsboard/gamma-check Job notebooks/k8s/check.yaml check",
    ]


def test_list_of_an_image_that_no_workload_uses_exits_1(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A reference that the commit does not name lists nothing."""

    other = f"{REPOSITORY}@sha256:{'d' * 64}"

    assert launch(GitRunner(standard_files()), "list", other) == 1
    assert capsys.readouterr().out == ""


def test_a_revision_that_names_no_commit_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    """The command reads no file of an unknown revision, and names it on standard error."""

    runner = GitRunner(standard_files())
    runner.known = False

    assert launch(runner, "list", NEW, "--commit", "nope") == 2
    assert "nope is not a commit" in capsys.readouterr().err


def test_a_git_error_exits_2_not_as_an_image_without_consumers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A failed search is an error, so ``list`` must not report it with status 1."""

    runner = GitRunner(standard_files())
    runner.grep_error = "fatal: bad object"

    assert launch(runner, "list", NEW) == 2
    assert "git grep failed: fatal: bad object" in capsys.readouterr().err


def render(runner: GitRunner, tmp_path: Path, *argv: str) -> int:
    """Render the smoke Job with a check into ``tmp_path / "out"``."""

    out = str(tmp_path / "out")
    return launch(
        runner, "render", NEW, "--check", '["sh", "-c", "ls /opt"]', "--out", out, *argv
    )


def rendered_job(tmp_path: Path) -> dict[str, Any]:
    """Return the Job that ``render`` wrote."""

    return dict(json.loads((tmp_path / "out/job.json").read_text()))


def test_render_takes_the_first_consumer_with_only_the_image(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The check replaces the command, the Job is quiet, and the deadline is 900 s."""

    assert render(GitRunner(standard_files()), tmp_path) == 0

    job = rendered_job(tmp_path)
    assert job["metadata"]["name"] == "verify-alpha-health-12240205"
    assert (
        job["metadata"]["annotations"][derived_job.SOURCE_ANNOTATION]
        == f"storage/k8s/backup.yaml@{COMMIT}"
    )
    (container,) = job["spec"]["template"]["spec"]["containers"]
    assert container["command"] == ["sh", "-c", "ls /opt"]
    assert {row["name"]: row["value"] for row in container["env"]} == QUIET_ENV
    assert job["spec"]["activeDeadlineSeconds"] == verify_image.DEADLINE_SECONDS
    assert "from CronJob ihv-cenic/alpha-health" in capsys.readouterr().out


def test_render_takes_the_first_consumer_when_each_has_other_containers(
    tmp_path: Path,
) -> None:
    """With no consumer of only the image, the first one takes a command for each other."""

    files = {
        "a.yaml": [
            workload(
                "CronJob", "zeta-backup", pod(("backup", "rclone:1"), init=("install", NEW))
            )
        ]
    }

    assert render(GitRunner(files), tmp_path, "--command", 'backup=["true"]') == 0

    pod_spec = rendered_job(tmp_path)["spec"]["template"]["spec"]
    assert pod_spec["initContainers"][0]["command"] == ["sh", "-c", "ls /opt"]
    assert pod_spec["containers"][0]["command"] == ["true"]


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ([], None),
        (
            ["--resources", "100m,128Mi"],
            {
                "requests": {"cpu": "100m", "memory": "128Mi"},
                "limits": {"cpu": "100m", "memory": "128Mi"},
            },
        ),
    ],
)
def test_resources_option_sets_each_container_else_keeps_the_consumer(
    argv: list[str], expected: dict[str, Any] | None, tmp_path: Path
) -> None:
    """The option sizes the checked init container and the other container alike."""

    files = {
        "a.yaml": [
            workload(
                "CronJob", "zeta-backup", pod(("backup", "rclone:1"), init=("install", NEW))
            )
        ]
    }

    assert render(GitRunner(files), tmp_path, "--command", 'backup=["true"]', *argv) == 0

    pod_spec = rendered_job(tmp_path)["spec"]["template"]["spec"]
    for container in pod_spec["initContainers"] + pod_spec["containers"]:
        assert container.get("resources") == expected


def test_a_consumer_with_another_container_and_no_command_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The other container would do the work of the consumer, so the command writes no Job."""

    status = render(
        GitRunner(standard_files()), tmp_path, "--consumer", "ihv-cenic/zeta-backup"
    )

    assert status == 2
    assert "ihv-cenic/zeta-backup also runs backup." in capsys.readouterr().err
    assert not (tmp_path / "out/job.json").exists()


def test_a_command_for_a_container_with_the_image_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A container with the image runs the check, not another command."""

    status = render(GitRunner(standard_files()), tmp_path, "--command", 'health=["true"]')

    assert status == 2
    assert "health: the image is in it, so it runs the check." in capsys.readouterr().err


@pytest.mark.parametrize("name", ["ihv-cenic/nothing", "ihv-cenic/old-image"])
def test_a_consumer_that_does_not_use_the_image_exits_2(
    name: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--consumer`` must name a workload that uses the image."""

    assert render(GitRunner(standard_files()), tmp_path, "--consumer", name) == 2
    assert f"0 consumers named {name} use the image." in capsys.readouterr().err


def test_render_of_an_image_that_no_workload_uses_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With no consumer to copy, the command writes no Job and exits 2."""

    assert (
        render(GitRunner({"a.yaml": [workload("CronJob", "x", pod(("x", OLD)))]}), tmp_path)
        == 2
    )
    assert (
        "No CronJob, Job, or Deployment of the commit uses the image."
        in capsys.readouterr().err
    )


def test_a_deadline_that_derived_job_refuses_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The Pod deadline is 60 s before the Job deadline, so 120 s is too short."""

    assert render(GitRunner(standard_files()), tmp_path, "--deadline", "120") == 2
    assert "The deadline must be more than 120 s." in capsys.readouterr().err


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("a" * 70, "verify-" + "a" * 47 + "-12240205"),
        ("a" * 46 + "-" + "b" * 20, "verify-" + "a" * 46 + "-12240205"),
    ],
)
def test_a_long_consumer_name_gives_a_job_name_of_63_characters(
    name: str, expected: str, tmp_path: Path
) -> None:
    """The name is cut to fit the stamp, without a hyphen before it."""

    files = {"a.yaml": [workload("CronJob", name, pod(("x", NEW)))]}

    assert render(GitRunner(files), tmp_path) == 0
    assert rendered_job(tmp_path)["metadata"]["name"] == expected


def test_the_default_skips_a_first_consumer_with_other_containers(tmp_path: Path) -> None:
    """A later consumer of only the image needs no extra command, so it comes first."""

    files = {
        "a.yaml": [
            workload(
                "CronJob", "a-backup", pod(("backup", "rclone:1"), init=("install", NEW))
            ),
            workload("CronJob", "b-health", pod(("health", NEW))),
        ]
    }

    assert render(GitRunner(files), tmp_path) == 0
    assert rendered_job(tmp_path)["metadata"]["name"] == "verify-b-health-12240205"


def test_the_default_takes_a_recurring_consumer_before_a_one_off_job(tmp_path: Path) -> None:
    """A one-off Job can need an input that a run makes, so a CronJob comes first."""

    files = {
        "a.yaml": [
            workload("Job", "a-readback", pod(("readback", NEW))),
            workload("CronJob", "b-backup", pod(("backup", NEW))),
        ]
    }

    assert render(GitRunner(files), tmp_path) == 0
    assert rendered_job(tmp_path)["metadata"]["name"] == "verify-b-backup-12240205"


def test_a_recurring_consumer_with_other_containers_comes_before_a_one_off_job(
    tmp_path: Path,
) -> None:
    """A CronJob that also runs another image still comes first, and takes a command for it."""

    files = {
        "a.yaml": [
            workload("Job", "a-readback", pod(("readback", NEW))),
            workload(
                "CronJob", "b-backup", pod(("backup", "rclone:1"), init=("install", NEW))
            ),
        ]
    }

    assert render(GitRunner(files), tmp_path, "--command", 'backup=["true"]') == 0
    assert rendered_job(tmp_path)["metadata"]["name"] == "verify-b-backup-12240205"


def test_the_default_takes_a_one_off_job_when_no_other_consumer_exists(tmp_path: Path) -> None:
    """With only Jobs, the first Job of only the image is the copy."""

    files = {
        "a.yaml": [
            workload("Job", "a-readback", pod(("readback", "rclone:1"), init=("i", NEW))),
            workload("Job", "b-readback", pod(("readback", NEW))),
        ]
    }

    assert render(GitRunner(files), tmp_path) == 0
    assert rendered_job(tmp_path)["metadata"]["name"] == "verify-b-readback-12240205"


def test_two_consumers_of_one_name_need_another_choice(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A CronJob and a Deployment can share a name, so ``--consumer`` cannot pick one."""

    files = {
        "a.yaml": [workload("CronJob", "web", pod(("x", NEW)))],
        "b.yaml": [workload("Deployment", "web", pod(("x", NEW)))],
    }

    assert render(GitRunner(files), tmp_path, "--consumer", "ihv-cenic/web") == 2
    assert "2 consumers named ihv-cenic/web use the image." in capsys.readouterr().err


def test_a_job_name_option_replaces_the_default(tmp_path: Path) -> None:
    """``--job-name`` names the Job."""

    assert render(GitRunner(standard_files()), tmp_path, "--job-name", "smoke-1") == 0
    assert rendered_job(tmp_path)["metadata"]["name"] == "smoke-1"


def test_run_creates_and_follows_the_rendered_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``run`` hands the rendered bytes to ``derived_job.run``, and gives back its status."""

    calls: list[tuple[str, Path, bool, float]] = []

    def fake_run(text: str, out: Path, *, dry_run: bool, timeout: float) -> int:
        """Record the call, and give the status of a failed Job."""

        assert verify_image.kubectl._pinned
        calls.append((text, out, dry_run, timeout))
        return 2

    monkeypatch.setattr(verify_image.kubectl, "_pinned", False)
    monkeypatch.setattr(derived_job, "run", fake_run)
    out = tmp_path / "out"
    argv = [
        "run",
        NEW,
        "--check",
        '["true"]',
        "--out",
        str(out),
        "--dry-run",
        "--timeout",
        "60",
    ]

    assert launch(GitRunner(standard_files()), *argv) == 2
    assert calls == [((out / "job.json").read_text(), out, True, 60.0)]


@pytest.mark.parametrize(
    "argv",
    [
        ["list", f"{REPOSITORY}:latest"],
        ["render", NEW, "--out", "x"],
        ["render", NEW, "--check", '["true"]'],
        ["render", NEW, "--check", '["true"]', "--out", "x", "--dry-run"],
        ["render", NEW, "--check", "true", "--out", "x"],
        ["render", NEW, "--check", "[]", "--out", "x"],
        ["render", NEW, "--check", '["sh", 1]', "--out", "x"],
        ["render", NEW, "--check", '["true"]', "--out", "x", "--command", "c=[]"],
        ["render", NEW, "--check", '["true"]', "--out", "x", "--resources", "100m"],
        ["render", NEW, "--check", '["true"]', "--out", "x", "--resources", "1x,2Gi"],
    ],
)
def test_usage_errors_exit_2(
    argv: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tag, a missing check or folder, a dry render, a bad command, or bad sizes stop."""

    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as stopped:
        launch(GitRunner(standard_files()), *argv)
    assert stopped.value.code == 2
