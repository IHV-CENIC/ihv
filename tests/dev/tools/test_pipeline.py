"""Behavior of ``dev/tools/pipeline.py``: wait for a pipeline, read a trace, print digests.

A fake runner stands in for ``glab api`` and Git. Each API path gives the next of its answers
at each read, and the last answer repeats.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

from dev.tools import pipeline

PROJECT = "projects/ihv-cenic1%2Fihv"
COMMIT = "c" * 40
NEWER = "d" * 40
OTHER = "e" * 40
TOKEN = "glpat-" + "x" * 20
IMAGE = "gitlab-registry.test/ihv/ihv-failure-runtime@sha256:" + "b" * 64


class Failure:
    """An answer of ``glab api`` with a nonzero exit status.

    Attributes:
        stderr: The error text.
    """

    def __init__(self, stderr: str) -> None:
        self.stderr = stderr


class FakeRunner:
    """Answer ``glab api`` from set answers and Git from a set ancestry, and record each call.

    Attributes:
        answers: The answers of each API path, in order. A ``Failure`` fails that read.
        reads: Count of the reads of each path.
        calls: Each command, in order.
        holds: Commits that hold ``COMMIT``, as ``git merge-base --is-ancestor`` sees them.
        unknown: Commits that Git knows only after a fetch.
        lost: Commits that Git does not know, also after a fetch.
        revisions: Commit of each revision that ``git rev-parse`` knows.
        remote: The URL of the selected remote.
        upstream: Configured remote of main, if any.
    """

    def __init__(self) -> None:
        self.answers: dict[str, list[Any]] = {}
        self.reads: Counter[str] = Counter()
        self.calls: list[list[str]] = []
        self.holds: set[str] = {COMMIT}
        self.unknown: set[str] = set()
        self.lost: set[str] = set()
        self.revisions: dict[str, str] = {"HEAD": COMMIT}
        self.upstream = ""
        self.remote = "https://gitlab.test/ihv-cenic1/ihv.git"

    def __call__(self, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        """Answer one command."""

        words = list(args)
        self.calls.append(words)
        if words[:2] == ["glab", "api"]:
            path = words[2]
            found = self.answers[path]
            answer = found[min(self.reads[path], len(found) - 1)]
            self.reads[path] += 1
            if isinstance(answer, Failure):
                return subprocess.CompletedProcess(words, 1, "", answer.stderr)
            text = answer if isinstance(answer, str) else json.dumps(answer)
            return subprocess.CompletedProcess(words, 0, text, "")
        if words[:2] == ["git", "-C"]:
            words = ["git", *words[3:]]
        if words[1:] == ["config", "--get", "branch.main.remote"]:
            return subprocess.CompletedProcess(
                words, 0 if self.upstream else 1, self.upstream, ""
            )
        if words[1:3] == ["remote", "get-url"]:
            return subprocess.CompletedProcess(words, 0, self.remote + "\n", "")
        if words[1] == "rev-parse":
            commit = self.revisions.get(words[-1].removesuffix("^{commit}"), "")
            return subprocess.CompletedProcess(words, 0 if commit else 1, commit, "")
        if words[1] == "fetch":
            self.unknown.clear()
            return subprocess.CompletedProcess(words, 0, "", "")
        assert words[1:3] == ["merge-base", "--is-ancestor"], words
        sha = words[-1]
        unknown = sha in self.unknown | self.lost
        code = 128 if unknown else 0 if sha in self.holds else 1
        return subprocess.CompletedProcess(words, code, "", "")


class Clock:
    """A clock that moves only when the wait sleeps.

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


def jobs(state: str = "success", **states: str) -> list[dict[str, Any]]:
    """Return the check jobs in ``state``, with the states that ``states`` names."""

    rows = []
    for number, name in enumerate(pipeline.CHECK_JOBS, 1):
        key = name.replace("-", "_")
        url = f"https://gitlab.test/jobs/{number}"
        rows.append(
            {"id": number, "name": name, "status": states.get(key, state), "web_url": url}
        )
    return rows


def pipelines_path() -> str:
    """Return the API path of the list of push pipelines on ``main``."""

    return f"{PROJECT}/pipelines?ref=main&source=push&order_by=id&sort=desc&per_page=20"


def jobs_path(pipeline_id: int) -> str:
    """Return the API path of the jobs of a pipeline."""

    return f"{PROJECT}/pipelines/{pipeline_id}/jobs?per_page=100"


def publish_job(job_id: int, image: str, state: str = "success") -> dict[str, Any]:
    """Return a publish job of one matrix image."""

    return {"id": job_id, "name": f"publish-review-image: [{image}]", "status": state}


def report_path(job_id: int, image: str) -> str:
    """Return the API path of the report artifact of a publish job."""

    return f"{PROJECT}/jobs/{job_id}/artifacts/image-review/{image}.json"


def launch(runner: FakeRunner, *argv: str) -> tuple[int, Clock]:
    """Run the command against the fake runner, and return its status and the clock."""

    clock = Clock()
    status = pipeline.main(list(argv), run=runner, clock=clock, sleep=clock.sleep)
    return status, clock


def test_wait_prints_each_change_and_ends_when_each_check_passes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A state that does not change prints nothing more, and three successes give 0."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [jobs("pending"), jobs("running"), jobs("running"), jobs()]

    status, clock = launch(runner, "wait", "--pipeline", "7", "--poll", "10")

    assert status == 0
    assert clock.now == 30
    out = capsys.readouterr().out
    assert out.count("pipeline 7 lint-build:") == 3
    assert out.count("lint-build: running") == 1
    assert out.rstrip().endswith("Pipeline 7: succeeded")


def test_a_failed_check_prints_and_saves_its_trace_without_secrets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The wait ends at the first failed job, with its trace cleaned of codes and a token."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [jobs("running", lint_build="failed")]
    trace = (
        "section_start:1798074920:step_script[collapsed=true]\r\x1b[0K"
        "\x1b[32;1mRunning\x1b[0;m\n"
        f"token={TOKEN}\nE   assert 1 == 2\r\n"
        "section_end:1798074920:step_script\r\x1b[0KERROR: Job failed\n"
    )
    runner.answers[f"{PROJECT}/jobs/1/trace"] = [trace]

    status, _ = launch(runner, "wait", "--pipeline", "7", "--save-dir", str(tmp_path / "t"))

    assert status == 2
    saved = (tmp_path / "t/1-lint-build.log").read_bytes().decode()
    assert saved == "Running\ntoken=[REDACTED]\nE   assert 1 == 2\nERROR: Job failed\n"
    out = capsys.readouterr().out
    assert "Job 1 (lint-build) failed: https://gitlab.test/jobs/1" in out
    assert "E   assert 1 == 2" in out
    assert TOKEN not in out
    assert out.rstrip().endswith("Pipeline 7: failed")


def test_a_failed_job_that_can_fail_counts_as_passed() -> None:
    """GitLab marks a job that can fail with ``allow_failure``, and its failure passes."""

    runner = FakeRunner()
    done = jobs(test="failed")
    next(job for job in done if job["name"] == "test")["allow_failure"] = True
    runner.answers[jobs_path(7)] = [done]

    status, clock = launch(runner, "wait", "--pipeline", "7")

    assert (status, clock.now) == (0, 0)


def test_a_job_that_still_runs_at_the_timeout_gives_1(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The wait names the pipeline that it follows."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [jobs(test="running")]

    status, clock = launch(runner, "wait", "--pipeline", "7", "--timeout", "60")

    assert (status, clock.now) == (1, 60)
    out = capsys.readouterr().out
    assert "No pipeline on main holds the commit yet." not in out
    assert out.rstrip().endswith("Pipeline 7: running")


def test_a_missing_judged_job_fails_the_wait(capsys: pytest.CaptureFixture[str]) -> None:
    """A publish job that the push did not start never comes, so the wait ends at once."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [jobs()]

    status, _ = launch(runner, "wait", "--pipeline", "7", "--image", "dagster")

    assert status == 2
    assert "pipeline 7 has no job publish-review-image: [dagster]." in capsys.readouterr().out


def test_an_image_adds_its_publish_job_and_prints_its_digest(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``--image`` judges the publish job too, and reads its report when the jobs pass."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [
        [*jobs(), publish_job(9, "dagster", "running")],
        [*jobs(), publish_job(9, "dagster")],
    ]
    runner.answers[report_path(9, "dagster")] = [
        {"status": "published", "immutable_image": IMAGE}
    ]

    status, clock = launch(runner, "wait", "--pipeline", "7", "--image", "dagster")

    assert (status, clock.now) == (0, 30)
    assert capsys.readouterr().out.splitlines()[-2:] == [
        f"dagster published {IMAGE}",
        "Pipeline 7: succeeded",
    ]


@pytest.mark.parametrize(
    ("answer", "status"),
    [({"status": "failed", "immutable_image": IMAGE}, 2), (Failure("404 Not Found"), 4)],
)
def test_a_publish_job_without_a_good_report_fails_the_wait(answer: Any, status: int) -> None:
    """A publish job that succeeded with a bad report gives 2, and an unread report gives 4."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [[*jobs(), publish_job(9, "dagster")]]
    runner.answers[report_path(9, "dagster")] = [answer]

    assert launch(runner, "wait", "--pipeline", "7", "--image", "dagster")[0] == status


def test_a_publish_job_stays_with_the_pipeline_of_our_push(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A later push without an image moves the checks, and the publish job runs on in ours."""

    runner = FakeRunner()
    runner.holds |= {NEWER}
    first, newer = {"id": 7, "sha": COMMIT}, {"id": 8, "sha": NEWER}
    runner.answers[pipelines_path()] = [[first], [newer, first]]
    runner.answers[jobs_path(7)] = [
        [*jobs("running"), publish_job(9, "dagster", "running")],
        [*jobs("canceled"), publish_job(9, "dagster")],
    ]
    runner.answers[jobs_path(8)] = [jobs()]
    runner.answers[report_path(9, "dagster")] = [
        {"status": "reused", "immutable_image": IMAGE}
    ]

    status, _ = launch(runner, "wait", "--commit", "HEAD", "--image", "dagster")

    assert status == 0
    out = capsys.readouterr().out
    assert "pipeline 8 lint-build: success" in out
    assert "pipeline 7 publish-review-image: [dagster]: success" in out
    assert out.rstrip().endswith(f"dagster reused {IMAGE}\nPipeline 8: succeeded")


def test_job_names_replace_the_default_checks() -> None:
    """``--job`` judges only the named jobs."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [jobs("running", lint_build="success")]

    status, _ = launch(runner, "wait", "--pipeline", "7", "--job", "lint-build")

    assert status == 0


def test_the_first_read_puts_the_publish_jobs_in_the_oldest_pipeline() -> None:
    """When a later push came before our first read, the checks follow the newest pipeline."""

    runner = FakeRunner()
    runner.holds |= {NEWER}
    runner.answers[pipelines_path()] = [[{"id": 8, "sha": NEWER}, {"id": 7, "sha": COMMIT}]]
    runner.answers[jobs_path(7)] = [[*jobs("canceled"), publish_job(9, "dagster")]]
    runner.answers[jobs_path(8)] = [jobs()]
    runner.answers[report_path(9, "dagster")] = [
        {"status": "reused", "immutable_image": IMAGE}
    ]

    assert launch(runner, "wait", "--commit", "HEAD", "--image", "dagster")[0] == 0


@pytest.mark.parametrize("state", ["canceled", "skipped", "manual"])
def test_a_canceled_check_of_one_pipeline_gives_3(
    state: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--pipeline`` cannot move to a newer pipeline, so a canceled check ends the wait."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [jobs("running", test=state)]

    status, _ = launch(runner, "wait", "--pipeline", "7")

    assert status == 3
    assert "canceled, skipped, or waits for a manual start." in capsys.readouterr().out


def test_commit_waits_for_its_pipeline_and_moves_to_a_newer_one(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A later push cancels the checks of the first pipeline, and the newer one holds ours."""

    runner = FakeRunner()
    runner.holds |= {NEWER}
    first = {"id": 7, "sha": COMMIT, "web_url": "https://gitlab.test/pipelines/7"}
    newer = {"id": 8, "sha": NEWER, "web_url": "https://gitlab.test/pipelines/8"}
    foreign = {"id": 6, "sha": OTHER}
    runner.answers[pipelines_path()] = [[foreign], [first, foreign], [first], [newer, first]]
    runner.answers[jobs_path(7)] = [jobs("running"), jobs(test="canceled")]
    runner.answers[jobs_path(8)] = [jobs()]

    status, _ = launch(runner, "wait", "--commit", "HEAD")

    assert status == 0
    out = capsys.readouterr().out
    assert "pipeline 7 holds the commit: https://gitlab.test/pipelines/7" in out
    assert "pipeline 8 holds the commit and replaces 7." in out
    assert out.count("holds the commit") == 2
    assert "pipeline 8 lint-build: success" in out
    assert out.rstrip().endswith("Pipeline 8: succeeded")


def test_commit_fetches_once_for_a_pipeline_commit_that_git_does_not_know() -> None:
    """Another session's push can name a commit that we have not fetched yet."""

    runner = FakeRunner()
    runner.holds |= {NEWER}
    runner.unknown = {NEWER}
    runner.answers[pipelines_path()] = [[{"id": 8, "sha": NEWER}]]
    runner.answers[jobs_path(8)] = [jobs()]

    status, _ = launch(runner, "wait", "--commit", "HEAD")

    assert status == 0
    assert runner.calls.count(["git", "fetch", "-q", "origin"]) == 1


def test_ancestry_fetches_once_for_each_unknown_commit() -> None:
    """A later push of another session can name a second commit that we have not fetched."""

    runner = FakeRunner()
    runner.lost = {OTHER, NEWER}
    ancestry = pipeline.Ancestry(COMMIT, run=runner)

    assert [ancestry.holds(OTHER), ancestry.holds(OTHER), ancestry.holds(NEWER)] == [False] * 3
    assert runner.calls.count(["git", "fetch", "-q", "origin"]) == 2


def test_commit_fetches_once_also_when_a_commit_stays_unknown() -> None:
    """A commit that a force push removed stays unknown after the fetch, so we fetch once."""

    runner = FakeRunner()
    runner.lost = {OTHER}
    runner.answers[pipelines_path()] = [[{"id": 9, "sha": OTHER}, {"id": 8, "sha": COMMIT}]]
    runner.answers[jobs_path(8)] = [jobs("running"), jobs()]

    status, _ = launch(runner, "wait", "--commit", "HEAD")

    assert status == 0
    assert runner.calls.count(["git", "fetch", "-q", "origin"]) == 1


def test_commit_with_a_canceled_check_and_no_newer_pipeline_gives_3() -> None:
    """With no newer pipeline to follow, a canceled check of the commit ends the wait."""

    runner = FakeRunner()
    runner.answers[pipelines_path()] = [[{"id": 8, "sha": COMMIT}]]
    runner.answers[jobs_path(8)] = [jobs(test="canceled")]

    status, clock = launch(runner, "wait", "--commit", "HEAD")

    assert (status, clock.now) == (3, 0)


def test_commit_without_a_pipeline_times_out_with_1(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """No pipeline holds a commit that was not pushed, so the wait says so at the timeout."""

    runner = FakeRunner()
    runner.answers[pipelines_path()] = [[{"id": 6, "sha": OTHER}]]

    status, clock = launch(runner, "wait", "--commit", "HEAD", "--timeout", "90")

    assert (status, clock.now) == (1, 90)
    out = capsys.readouterr().out
    assert "No pipeline on main holds the commit yet." in out
    assert out.rstrip().endswith("Pipeline none: running")
    assert runner.calls.count(["git", "fetch", "-q", "origin"]) == 0


def test_a_revision_that_names_no_commit_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    """A typo in ``--commit`` reads no pipeline."""

    runner = FakeRunner()

    status, _ = launch(runner, "wait", "--commit", "nope")

    assert status == 2
    assert "nope is not a commit" in capsys.readouterr().err
    assert not any(call[:2] == ["glab", "api"] for call in runner.calls)


def test_a_brief_read_error_does_not_end_the_wait() -> None:
    """A read that a later read fixes keeps the wait."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [Failure("connection reset by peer"), jobs()]

    status, _ = launch(runner, "wait", "--pipeline", "7")

    assert status == 0


def test_a_denied_read_ends_the_wait_with_4(capsys: pytest.CaptureFixture[str]) -> None:
    """A login that ended or a forbidden project does not heal, so the wait stops at once."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [Failure("HTTP 401 Unauthorized")]

    status, clock = launch(runner, "wait", "--pipeline", "7")

    assert (status, clock.now) == (4, 0)
    assert "GitLab cannot be read: glab api" in capsys.readouterr().out


def test_read_errors_for_too_long_end_the_wait_with_4() -> None:
    """Reads that fail for UNREAD_SECONDS in a row give up before the timeout."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [Failure("connection reset by peer")]

    status, clock = launch(runner, "wait", "--pipeline", "7", "--timeout", "7200")

    assert (status, clock.now) == (4, pipeline.UNREAD_SECONDS)


def test_a_good_read_ends_a_streak_of_read_errors() -> None:
    """Errors between good reads never add up to UNREAD_SECONDS."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [Failure("reset"), jobs("running")] * 4
    options = ("--poll", "600", "--timeout", "4200")

    status, clock = launch(runner, "wait", "--pipeline", "7", *options)

    assert (status, clock.now) == (1, 4200)


def test_trace_prints_the_clean_lines_that_match(capsys: pytest.CaptureFixture[str]) -> None:
    """``--grep`` picks lines, ``--tail`` keeps the last of them, and a token never prints.

    ``--tail 0`` prints nothing.
    """

    runner = FakeRunner()
    trace = f"\x1b[0Kstep one\nFAILED a\nFAILED b\nauthorization: Bearer {TOKEN}\nFAILED c\n"
    runner.answers[f"{PROJECT}/jobs/5/trace"] = [trace]

    status, _ = launch(runner, "trace", "--job", "5", "--grep", "FAILED", "--tail", "2")

    assert (status, capsys.readouterr().out) == (0, "FAILED b\nFAILED c\n")
    assert launch(runner, "trace", "--job", "5")[0] == 0
    out = capsys.readouterr().out
    assert out.startswith("step one\n")
    assert TOKEN not in out
    assert launch(runner, "trace", "--job", "5", "--tail", "0")[0] == 0
    assert capsys.readouterr().out == ""


def test_trace_of_a_job_that_cannot_be_read_exits_4(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The error of glab goes to standard error."""

    runner = FakeRunner()
    runner.answers[f"{PROJECT}/jobs/5/trace"] = [Failure("404 Not Found")]

    status, _ = launch(runner, "trace", "--job", "5")

    assert status == 4
    assert "404 Not Found" in capsys.readouterr().err


def test_digest_prints_each_published_image(capsys: pytest.CaptureFixture[str]) -> None:
    """Each publish job of the pipeline gives its image from its report artifact."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [[*jobs(), publish_job(9, "failure-runtime")]]
    receipt = {"status": "published", "immutable_image": IMAGE}
    runner.answers[report_path(9, "failure-runtime")] = [receipt]

    status, _ = launch(runner, "digest", "--pipeline", "7")

    assert (status, capsys.readouterr().out) == (0, f"failure-runtime published {IMAGE}\n")


def test_digest_of_one_job(capsys: pytest.CaptureFixture[str]) -> None:
    """``--job`` reads one publish job."""

    runner = FakeRunner()
    runner.answers[f"{PROJECT}/jobs/9"] = [publish_job(9, "dagster")]
    receipt = {"status": "reused", "immutable_image": IMAGE}
    runner.answers[report_path(9, "dagster")] = [receipt]

    status, _ = launch(runner, "digest", "--job", "9")

    assert (status, capsys.readouterr().out) == (0, f"dagster reused {IMAGE}\n")


def test_digest_of_a_report_that_did_not_publish_exits_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A report can name an image with a digest and still give a status that is not good."""

    runner = FakeRunner()
    runner.answers[f"{PROJECT}/jobs/9"] = [publish_job(9, "dagster")]
    runner.answers[report_path(9, "dagster")] = [
        {"status": "failed", "immutable_image": IMAGE}
    ]

    status, _ = launch(runner, "digest", "--job", "9")

    assert (status, capsys.readouterr().out) == (2, f"dagster failed {IMAGE}\n")


def test_digest_exits_2_when_a_publish_job_gives_no_good_image(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A failed job, a bad report, and a report that did not publish each give 2.

    An unread report gives 4, the largest status of the lines.
    """

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [
        [
            publish_job(9, "a"),
            publish_job(10, "b", "failed"),
            publish_job(11, "c"),
            publish_job(12, "d"),
            publish_job(13, "e"),
            publish_job(14, "f"),
            publish_job(15, "g"),
        ]
    ]
    runner.answers[report_path(9, "a")] = [{"status": "published", "immutable_image": IMAGE}]
    runner.answers[report_path(11, "c")] = [Failure("404 Not Found")]
    runner.answers[report_path(12, "d")] = [{"status": "pending"}]
    runner.answers[report_path(13, "e")] = [[IMAGE]]
    runner.answers[report_path(14, "f")] = [{"status": "failed", "immutable_image": IMAGE}]
    tagged = {"status": "published", "immutable_image": "gitlab-registry.test/ihv/g:latest"}
    runner.answers[report_path(15, "g")] = [tagged]

    status, _ = launch(runner, "digest", "--pipeline", "7")

    assert status == 4
    assert capsys.readouterr().out.splitlines() == [
        f"a published {IMAGE}",
        "b failed",
        f"c success, but its report cannot be read: glab api {report_path(11, 'c')}: "
        "404 Not Found",
        "d success, but its report names no image with a digest",
        "e success, but its report names no image with a digest",
        f"f failed {IMAGE}",
        "g success, but its report names no image with a digest",
    ]


@pytest.mark.parametrize(
    ("state", "status"),
    [("running", 1), ("pending", 1), ("failed", 2), ("canceled", 3), ("manual", 3)],
)
def test_digest_of_a_publish_job_that_did_not_end_well(
    state: str, status: int, capsys: pytest.CaptureFixture[str]
) -> None:
    """A publish job that still runs gives 1, a failed one gives 2, and one that stopped 3."""

    runner = FakeRunner()
    runner.answers[f"{PROJECT}/jobs/9"] = [publish_job(9, "dagster", state)]

    assert launch(runner, "digest", "--job", "9")[0] == status
    assert capsys.readouterr().out == f"dagster {state}\n"


def test_digest_of_a_pipeline_without_a_publish_job_exits_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A push without REVIEW_IMAGE_FILTER publishes nothing."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [jobs()]

    assert launch(runner, "digest", "--pipeline", "7")[0] == 2
    assert capsys.readouterr().out == "No publish job.\n"


def test_digest_that_cannot_read_the_pipeline_exits_4() -> None:
    """A failed read of the job list is an unread outcome."""

    runner = FakeRunner()
    runner.answers[jobs_path(7)] = [Failure("HTTP 403 Forbidden")]

    assert launch(runner, "digest", "--pipeline", "7")[0] == 4


def test_api_json_refuses_text_that_is_not_json() -> None:
    """An HTML error page with status 0 is an error, not an empty answer."""

    runner = FakeRunner()
    runner.answers["x"] = ["<html>"]

    with pytest.raises(pipeline.GitLabError, match="not JSON"):
        pipeline.api_json("x", run=runner)


def test_api_text_turns_a_missing_glab_and_its_errors_into_one_error() -> None:
    """A missing ``glab`` or a timeout gives GitLabError, with redacted error text."""

    def missing(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        """Fail as a missing program does."""

        raise FileNotFoundError("glab")

    with pytest.raises(pipeline.GitLabError, match="glab"):
        pipeline.api_text("x", run=missing)
    runner = FakeRunner()
    runner.answers["x"] = [Failure(f"bad token {TOKEN}\nsecond line"), Failure("")]
    with pytest.raises(pipeline.GitLabError) as error:
        pipeline.api_text("x", run=runner)
    assert str(error.value) == "glab api x: bad token [REDACTED]"
    with pytest.raises(pipeline.GitLabError, match="no output"):
        pipeline.api_text("x", run=runner)


def test_publish_names_go_both_ways() -> None:
    """A matrix image gives the publish job name, and the name gives the image back."""

    assert pipeline.publish_job_name("dagster") == "publish-review-image: [dagster]"
    assert pipeline.publish_job_image("publish-review-image: [dagster]") == "dagster"
    assert pipeline.publish_job_image("lint") is None
    assert pipeline.publish_job_image("publish-review-image: [dagster") is None


def test_the_failure_report_prints_the_last_lines_of_the_trace(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Without a save folder, the report prints the link and the last TAIL_LINES lines."""

    runner = FakeRunner()
    runner.answers[f"{PROJECT}/jobs/3/trace"] = ["".join(f"line {n}\n" for n in range(50))]
    job = {"id": 3, "name": "test", "web_url": "https://gitlab.test/jobs/3"}

    pipeline.report_failure(job, None, run=runner)

    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "Job 3 (test) failed: https://gitlab.test/jobs/3"
    assert lines[1:] == [f"line {n}" for n in range(50 - pipeline.TAIL_LINES, 50)]


def test_the_failure_report_says_when_the_trace_cannot_be_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A trace that cannot be read saves no file."""

    runner = FakeRunner()
    runner.answers[f"{PROJECT}/jobs/3/trace"] = [Failure("404 Not Found")]

    pipeline.report_failure({"id": 3, "name": "test"}, tmp_path / "t", run=runner)

    assert "Its trace cannot be read: glab api" in capsys.readouterr().out
    assert not (tmp_path / "t").exists()


MCP = "projects/ihv-cenic1%2Fmcp"


def mcp_pipelines_path(source: str) -> str:
    """Return the API path of the list of mcp pipelines on ``main`` from one source."""

    return f"{MCP}/pipelines?ref=main&source={source}&order_by=id&sort=desc&per_page=20"


def mcp_runner() -> FakeRunner:
    """Return a runner whose ``--repo`` checkout is a clone of mcp."""

    runner = FakeRunner()
    runner.remote = "https://gitlab.test/ihv-cenic1/mcp.git"
    return runner


def test_wait_with_repo_follows_the_web_and_api_pipelines_of_mcp(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """mcp runs from its form or the API: the wait merges both sources, newest first.

    The newest holding pipeline comes from ``api``, and the publish job stays in the oldest,
    from ``web``. Git runs in the mcp checkout.
    """

    runner = mcp_runner()
    runner.answers[mcp_pipelines_path("web")] = [[{"id": 29, "sha": COMMIT}]]
    runner.answers[mcp_pipelines_path("api")] = [
        [{"id": 31, "sha": COMMIT}, {"id": 30, "sha": OTHER}]
    ]
    runner.answers[f"{MCP}/pipelines/29/jobs?per_page=100"] = [
        [publish_job(5, "mcp-gpu", "running")],
        [publish_job(5, "mcp-gpu")],
    ]
    runner.answers[f"{MCP}/pipelines/31/jobs?per_page=100"] = [[]]
    runner.answers[f"{MCP}/jobs/5/artifacts/image-review/mcp-gpu.json"] = [
        {"status": "published", "immutable_image": IMAGE}
    ]
    runner.holds.discard(OTHER)

    status, _ = launch(
        runner, "wait", "--repo", "../mcp", "--commit", "HEAD", "--image", "mcp-gpu"
    )

    out = capsys.readouterr().out
    assert status == 0
    assert "pipeline 31 holds the commit" in out
    assert "pipeline 29 publish-review-image: [mcp-gpu]: success" in out
    assert f"mcp-gpu published {IMAGE}" in out
    git = [call for call in runner.calls if call[0] == "git"]
    assert git and all(call[1:3] == ["-C", "../mcp"] for call in git)


def test_wait_for_mcp_needs_a_judged_job(capsys: pytest.CaptureFixture[str]) -> None:
    """mcp has no check jobs, so a wait with no ``--job`` or ``--image`` is a usage error."""

    status, _ = launch(mcp_runner(), "wait", "--repo", "../mcp", "--commit", "HEAD")

    assert status == 2
    assert "--job or --image" in capsys.readouterr().err


def test_repo_of_an_unknown_project_is_a_usage_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A checkout whose upstream is outside the project table gives 2 and reads no GitLab."""

    runner = FakeRunner()
    runner.remote = "git@gitlab.test:someone/else.git"

    status, _ = launch(runner, "digest", "--repo", "../else", "--pipeline", "4")

    assert status == 2
    assert "someone/else" in capsys.readouterr().err
    assert not [call for call in runner.calls if call[0] == "glab"]


def test_digest_and_trace_with_repo_read_that_project(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``--repo`` moves each job, trace, and artifact read to the project of the checkout."""

    runner = mcp_runner()
    runner.answers[f"{MCP}/pipelines/40/jobs?per_page=100"] = [[publish_job(6, "mcp")]]
    runner.answers[f"{MCP}/jobs/6/artifacts/image-review/mcp.json"] = [
        {"status": "reused", "immutable_image": IMAGE}
    ]
    runner.answers[f"{MCP}/jobs/6/trace"] = ["built mcp\n"]

    digest_status, _ = launch(runner, "digest", "--repo", "../mcp", "--pipeline", "40")
    trace_status, _ = launch(runner, "trace", "--repo", "../mcp", "--job", "6")

    assert (digest_status, trace_status) == (0, 0)
    assert capsys.readouterr().out == f"mcp reused {IMAGE}\nbuilt mcp\n"


def test_mcp_uses_configured_upstream_for_identity_and_fetch() -> None:
    """A checkout with no origin follows the configured GitLab upstream."""

    runner = mcp_runner()
    runner.upstream = "gitlab"
    runner.unknown.add(NEWER)
    assert pipeline.project_of("../mcp", run=runner) == pipeline.MCP
    pipeline.Ancestry(COMMIT, run=runner, repo="../mcp").holds(NEWER)
    assert ["git", "-C", "../mcp", "remote", "get-url", "gitlab"] in runner.calls
    assert ["git", "-C", "../mcp", "fetch", "-q", "gitlab"] in runner.calls
    assert all("origin" not in call for call in runner.calls)


def test_api_uses_nrp_with_more_than_one_git_host() -> None:
    """A second Git host in the checkout cannot change the GitLab API destination."""

    runner = FakeRunner()
    runner.answers["projects"] = [[]]
    pipeline.api_text("projects", run=runner)
    assert runner.calls == [
        ["glab", "api", "projects", "--hostname", "gitlab.nrp-nautilus.io"]
    ]
