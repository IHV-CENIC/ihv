"""Wait for a GitLab pipeline of IHV or mcp, read a job trace, and print image digests.

Run it from the repository root, ``wait`` in the background::

    python3 -m dev.tools.pipeline wait --commit REV [--job NAME ...] [--image NAME ...]
        [--timeout S] [--poll S] [--save-dir DIR]
    python3 -m dev.tools.pipeline wait --pipeline ID [...]
    python3 -m dev.tools.pipeline trace --job ID [--tail N] [--grep REGEX]
    python3 -m dev.tools.pipeline digest --pipeline ID | --job ID

Each command takes ``--repo PATH``, a checkout of another project, such as ``../mcp``. The
project comes from the upstream of main, or origin when no upstream is set. Without
``--repo`` the project is IHV. The mcp pipeline starts only from its Run pipeline form or the
API, and it runs only publish jobs, so a wait for mcp follows its ``web`` and ``api`` pipelines
and needs ``--image`` or ``--job``. When two runs hold the commit, the publish job is read
in the older one, so follow a later run with ``--pipeline``.

Each GitLab read is a ``glab api`` call, so the keychain login of ``glab`` holds the token and
our code never sees it.

``wait --commit REV`` reads the pipelines of pushes to ``main`` whose commit is REV or holds
it. Give the commit that we pushed: ``HEAD`` of a shared checkout can be a local commit of
another session. A later push makes a newer pipeline, and GitLab cancels the check jobs of the
older one, so the check jobs move to the newest pipeline. A publish job runs to the end in the
pipeline of the push that started it, so a publish job stays with the oldest pipeline that
holds REV. ``wait --pipeline ID`` follows one pipeline.

The wait judges the jobs that ``--job`` names, by default ``lint``, ``build``, ``test``, and
``titiler-cases``. ``--image NAME`` adds the publish job of that image, the matrix name of
``.gitlab-ci.yml``. A failed job with ``allow_failure`` counts as passed. The wait prints each
change of a job state. When a judged job fails, it prints the last lines of its trace, saves
the trace to ``--save-dir`` when given, and ends. When the judged jobs pass, it reads the
report of each publish job as ``digest`` does, and prints its image with the digest.

The exit status of ``wait`` and ``digest`` has the classes of ``k8s/jobs/follow_job.py``:

- 0: each judged job succeeded, and each report names a published or reused image.
- 1: a judged job still runs at ``--timeout``, or no pipeline holds the commit yet.
- 2: a judged job failed, the pipeline has no job of that name, or a report is bad. A usage
  error also gives 2.
- 3: a judged job was canceled, skipped, or waits for a manual start, and no newer pipeline
  holds the commit.
- 4: GitLab cannot be read: access is denied, reads failed for 30 minutes in a row, or a report
  cannot be read.

``trace`` prints the trace of a job without terminal codes, with credentials redacted, and
exits 4 when GitLab cannot be read. ``digest`` prints a line for each publish job: the matrix
name, the status, and the image with its digest from the report artifact
``image-review/<image>.json``. Its exit status is the largest of its lines, and 2 when the
pipeline has no publish job.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any, Literal
from urllib.parse import quote

from common.io.redaction import redact

CHECK_JOBS = ("lint", "build", "test", "titiler-cases")
PUBLISH_JOB = "publish-review-image"
REPORT_FOLDER = "image-review"
COMMAND_SECONDS = 120
UNREAD_SECONDS = 1800
TAIL_LINES = 40
DENIED = re.compile(r"\b(401|403)\b|Unauthorized|Forbidden", re.IGNORECASE)
# Terminal colors, line erases, and the section markers of the GitLab runner.
TERMINAL_CODES = re.compile(
    r"\x1b\[[0-9;]*[A-Za-z]|section_(?:start|end):\d+:[\w.-]+(?:\[[^\]\r\n]*\])?\r?|\r"
)
# Job states that do not change without our action.
STOPPED = frozenset({"canceled", "skipped", "manual"})
# The image reference of a report, with its digest.
IMMUTABLE_IMAGE = re.compile(r"[^\s@]+@sha256:[0-9a-f]{64}")
GOOD_REPORTS = frozenset({"published", "reused"})

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]
Outcome = Literal["succeeded", "running", "failed", "canceled", "unread"]
EXIT_STATUS: dict[Outcome, int] = {
    "succeeded": 0,
    "running": 1,
    "failed": 2,
    "canceled": 3,
    "unread": 4,
}


class GitLabError(RuntimeError):
    """A ``glab api`` call failed, or gave text that is not JSON."""


@dataclass(frozen=True)
class Project:
    """A GitLab project, and the pipelines on ``main`` that run the jobs we judge.

    Attributes:
        path: The project path, such as ``ihv-cenic1/ihv``.
        sources: The pipeline sources of those pipelines.
        check_jobs: The jobs that ``wait`` judges when no ``--job`` names one.
    """

    path: str
    sources: tuple[str, ...]
    check_jobs: tuple[str, ...]

    @property
    def api(self) -> str:
        """Return the API path prefix of the project."""

        return f"projects/{quote(self.path, safe='')}"


IHV = Project("ihv-cenic1/ihv", ("push",), CHECK_JOBS)
# The mcp pipeline starts only from its Run pipeline form or the API, and runs publish jobs.
MCP = Project("ihv-cenic1/mcp", ("web", "api"), ())
PROJECTS = {project.path: project for project in (IHV, MCP)}
# The last two path parts of an HTTPS or SSH remote URL, without ``.git``.
REMOTE_PROJECT = re.compile(r"[:/]([^/:@]+/[^/:@]+?)(?:\.git)?/*$")


def git_args(repo: str | None, *args: str) -> list[str]:
    """Return a Git command, run in ``repo`` when one is given."""

    return ["git", *(["-C", repo] if repo is not None else []), *args]


def main_remote(repo: str | None, *, run: Runner) -> str:
    """Return the remote of main, or origin for a clone without a tracking branch.

    Raises:
        ValueError: Git cannot read the configuration or main tracks a local branch.
    """

    result = run(git_args(repo, "config", "--get", "branch.main.remote"))
    if result.returncode == 1:
        return "origin"
    remote = result.stdout.strip()
    if result.returncode or remote in ("", ".") or remote.startswith("-"):
        raise ValueError("Cannot identify the upstream remote of main.")
    return remote


def project_of(repo: str | None, *, run: Runner) -> Project:
    """Return the project of a checkout from the upstream of main, IHV with no checkout.

    Raises:
        ValueError: If the remote names no project of ``PROJECTS``.
    """

    if repo is None:
        return IHV
    remote = main_remote(repo, run=run)
    result = run(git_args(repo, "remote", "get-url", remote))
    match = REMOTE_PROJECT.search(result.stdout.strip()) if result.returncode == 0 else None
    found = match.group(1) if match else None
    if found not in PROJECTS:
        named = found or "no project"
        raise ValueError(
            f"The upstream of {repo} names {named}, not one of {sorted(PROJECTS)}."
        )
    return PROJECTS[found]


def run_command(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Run a command and return its captured text output, without raising on its status."""

    return subprocess.run(
        list(args), capture_output=True, text=True, check=False, timeout=COMMAND_SECONDS
    )


def api_text(path: str, *, run: Runner = run_command) -> str:
    """Return the body of one GitLab API path, read with ``glab api``.

    Raises:
        GitLabError: If ``glab`` fails or takes too long.
    """

    try:
        result = run(["glab", "api", path, "--hostname", "gitlab.nrp-nautilus.io"])
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GitLabError(f"glab api {path}: {error}") from None
    if result.returncode != 0:
        lines = (result.stderr or result.stdout).strip().splitlines()
        reason = redact(lines[0]) if lines else "no output"
        raise GitLabError(f"glab api {path}: {reason}")
    return result.stdout


def api_json(path: str, *, run: Runner = run_command) -> Any:
    """Return the decoded JSON body of one GitLab API path.

    Raises:
        GitLabError: If ``glab`` fails, or the body is not JSON.
    """

    text = api_text(path, run=run)
    try:
        return json.loads(text)
    except ValueError:
        raise GitLabError(f"glab api {path}: the answer is not JSON") from None


def clean_trace(text: str) -> str:
    """Return a job trace without terminal codes and section markers, and without secrets."""

    return redact(TERMINAL_CODES.sub("", text))


def job_trace(job_id: int, *, run: Runner, project: Project = IHV) -> str:
    """Return the clean trace of one job.

    Raises:
        GitLabError: If the trace cannot be read.
    """

    return clean_trace(api_text(f"{project.api}/jobs/{job_id}/trace", run=run))


def publish_job_name(image: str) -> str:
    """Return the name of the publish job of one matrix image, as GitLab names it."""

    return f"{PUBLISH_JOB}: [{image}]"


def publish_job_image(name: str) -> str | None:
    """Return the matrix image of a publish job name, or ``None`` for another job."""

    prefix = f"{PUBLISH_JOB}: ["
    return name[len(prefix) : -1] if name.startswith(prefix) and name.endswith("]") else None


def passed(job: dict[str, Any]) -> bool:
    """Return whether a job succeeded, or failed with ``allow_failure``."""

    return job["status"] == "success" or (
        job["status"] == "failed" and bool(job.get("allow_failure"))
    )


def worst(outcomes: Iterable[Outcome]) -> Outcome:
    """Return the outcome with the largest exit status, or ``succeeded`` for none."""

    return max(outcomes, key=EXIT_STATUS.__getitem__, default="succeeded")


def resolve_commit(
    revision: str, *, run: Runner = run_command, repo: str | None = None
) -> str:
    """Return the full commit ID of a revision of the local repository.

    Raises:
        ValueError: If the revision names no commit.
    """

    result = run(git_args(repo, "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}"))
    commit = result.stdout.strip()
    if result.returncode != 0 or not commit:
        raise ValueError(f"{revision} is not a commit of this repository.")
    return commit


@dataclass
class Ancestry:
    """Tell whether a pipeline commit holds our commit, with one fetch for each unknown commit.

    Attributes:
        commit: Our full commit ID.
        run: Command runner for Git.
        repo: The checkout that Git runs in, else the current folder.
        fetched_for: Unknown commits that a fetch was done for.
    """

    commit: str
    run: Runner = run_command
    repo: str | None = None
    fetched_for: set[str] = field(default_factory=set)

    def holds(self, sha: str) -> bool:
        """Return whether commit ``sha`` is our commit or a descendant of it."""

        if sha == self.commit:
            return True
        result = self.run(git_args(self.repo, "merge-base", "--is-ancestor", self.commit, sha))
        if result.returncode == 128 and sha not in self.fetched_for:
            # A pipeline of another session's push can name a commit that we have not fetched.
            self.fetched_for.add(sha)
            remote = main_remote(self.repo, run=self.run)
            self.run(git_args(self.repo, "fetch", "-q", remote))
            result = self.run(
                git_args(self.repo, "merge-base", "--is-ancestor", self.commit, sha)
            )
        return result.returncode == 0


def holding_pipelines(
    ancestry: Ancestry, *, run: Runner = run_command, project: Project = IHV
) -> list[dict[str, Any]]:
    """Return the pipelines on ``main`` of the project's sources that hold ours, newest first.

    Raises:
        GitLabError: If the pipelines cannot be read.
    """

    rows: list[dict[str, Any]] = []
    for source in project.sources:
        path = (
            f"{project.api}/pipelines?ref=main&source={source}"
            "&order_by=id&sort=desc&per_page=20"
        )
        rows += [dict(row) for row in api_json(path, run=run)]
    rows.sort(key=lambda row: int(row["id"]), reverse=True)
    return [row for row in rows if ancestry.holds(str(row["sha"]))]


def pipeline_jobs(
    pipeline: int, *, run: Runner = run_command, project: Project = IHV
) -> list[dict[str, Any]]:
    """Return the latest try of each job of a pipeline.

    One page holds the jobs of a pipeline: the matrix has 34 images, and there are four checks.

    Raises:
        GitLabError: If the jobs cannot be read.
    """

    path = f"{project.api}/pipelines/{pipeline}/jobs?per_page=100"
    return [dict(job) for job in api_json(path, run=run)]


def utc_now() -> str:
    """Return the time now in UTC, as ``HH:MM:SSZ``."""

    return datetime.now(UTC).strftime("%H:%M:%SZ")


@dataclass
class PipelineWait:
    """The wait for the judged jobs of one pipeline, or of the pipelines that hold a commit.

    Attributes:
        judged: Names of the jobs that decide the outcome.
        project: The project of the pipelines.
        ancestry: Ancestry of our commit, for ``--commit``, else ``None``.
        pipeline: ID of the pipeline of the check jobs, when one holds the commit.
        home: ID of the pipeline of the publish jobs, when one holds the commit.
        states: Last state of each judged job.
        jobs: Last read of each judged job.
        last_error: The last read that failed.
        failing_since: Clock time of the first failed read in a row.
        failed_job: The job that failed, when one fails.
    """

    judged: tuple[str, ...]
    project: Project = IHV
    ancestry: Ancestry | None = None
    pipeline: int | None = None
    home: int | None = None
    states: dict[str, str] = field(default_factory=dict)
    jobs: dict[str, dict[str, Any]] = field(default_factory=dict)
    last_error: str = ""
    failing_since: float | None = None
    failed_job: dict[str, Any] | None = None

    def poll(self, now: float, *, run: Runner = run_command) -> Outcome:
        """Read the pipelines once, print each change, and return the outcome so far."""

        try:
            outcome = self.read(run=run)
        except GitLabError as error:
            self.last_error = str(error)
            self.failing_since = now if self.failing_since is None else self.failing_since
            denied = bool(DENIED.search(str(error)))
            return (
                "unread" if denied or now - self.failing_since >= UNREAD_SECONDS else "running"
            )
        self.failing_since = None
        return outcome

    def read(self, *, run: Runner) -> Outcome:
        """Read the judged jobs, and judge them.

        Raises:
            GitLabError: If a read fails.
        """

        if self.ancestry is not None and not self.follow_newest(run=run):
            return "running"
        pages: dict[int, dict[str, dict[str, Any]]] = {}
        for name in self.judged:
            source = self.source_of(name)
            if source not in pages:
                pages[source] = {
                    str(job["name"]): job
                    for job in pipeline_jobs(source, run=run, project=self.project)
                }
            job = pages[source].get(name)
            if job is None:
                print(f"{utc_now()} pipeline {source} has no job {name}.")
                return "failed"
            self.jobs[name] = job
            if self.states.get(name) != job["status"]:
                self.states[name] = str(job["status"])
                print(f"{utc_now()} pipeline {source} {name}: {job['status']}")
        for job in self.jobs.values():
            if job["status"] == "failed" and not job.get("allow_failure"):
                self.failed_job = job
                return "failed"
        if any(job["status"] in STOPPED for job in self.jobs.values()):
            if self.ancestry is not None and self.follow_newest(run=run, moved_only=True):
                return "running"
            return "canceled"
        return "succeeded" if all(passed(job) for job in self.jobs.values()) else "running"

    def source_of(self, name: str) -> int:
        """Return the pipeline of a judged job: the home pipeline for a publish job."""

        source = self.home if publish_job_image(name) is not None else self.pipeline
        assert source is not None
        return source

    def follow_newest(self, *, run: Runner, moved_only: bool = False) -> bool:
        """Move the check jobs to the newest pipeline that holds the commit.

        The first read that finds a pipeline also sets the home pipeline: the oldest of the
        pipelines that hold the commit.

        Returns:
            Whether the wait follows a pipeline. With ``moved_only``, whether it moved to a
            newer one.

        Raises:
            GitLabError: If the pipelines cannot be read.
        """

        assert self.ancestry is not None
        holding = holding_pipelines(self.ancestry, run=run, project=self.project)
        if not holding or int(holding[0]["id"]) == self.pipeline:
            return self.pipeline is not None and not moved_only
        newest = holding[0]
        found = f"{utc_now()} pipeline {newest['id']} holds the commit"
        if self.pipeline is not None:
            print(f"{found} and replaces {self.pipeline}.")
        else:
            self.home = int(holding[-1]["id"])
            print(f"{found}: {newest.get('web_url', '')}")
        self.pipeline = int(newest["id"])
        self.states, self.jobs = {}, {}
        return True


def wait(
    pipeline_wait: PipelineWait,
    *,
    timeout: float,
    poll_seconds: float,
    run: Runner = run_command,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Outcome:
    """Poll until the judged jobs end, a job fails, or ``timeout`` passes."""

    deadline = clock() + timeout
    while True:
        outcome = pipeline_wait.poll(clock(), run=run)
        if outcome != "running" or clock() >= deadline:
            return outcome
        sleep(poll_seconds)


def report_failure(
    job: dict[str, Any], save_dir: Path | None, *, run: Runner, project: Project = IHV
) -> None:
    """Print the last lines of the trace of a failed job, and save the whole trace."""

    name, job_id = str(job["name"]), int(job["id"])
    print(f"Job {job_id} ({name}) failed: {job.get('web_url', '')}")
    try:
        trace = job_trace(job_id, run=run, project=project)
    except GitLabError as error:
        print(f"Its trace cannot be read: {error}")
        return
    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
        path = save_dir / f"{job_id}-{re.sub(r'[^A-Za-z0-9_.-]+', '_', name)}.log"
        path.write_text(trace)
        print(f"Trace: {path}")
    print("\n".join(trace.splitlines()[-TAIL_LINES:]))


def digest_row(
    job: dict[str, Any], *, run: Runner, project: Project = IHV
) -> tuple[str, Outcome]:
    """Return the digest line of one publish job, and its outcome."""

    image = publish_job_image(str(job["name"])) or str(job["name"])
    status = str(job["status"])
    if status != "success":
        stopped: Outcome = "canceled" if status in STOPPED else "running"
        return f"{image} {status}", "failed" if status == "failed" else stopped
    path = f"{project.api}/jobs/{job['id']}/artifacts/{REPORT_FOLDER}/{image}.json"
    try:
        report = api_json(path, run=run)
    except GitLabError as error:
        return f"{image} success, but its report cannot be read: {error}", "unread"
    fields = report if isinstance(report, dict) else {}
    reference, result = fields.get("immutable_image"), fields.get("status")
    if not isinstance(reference, str) or not IMMUTABLE_IMAGE.fullmatch(reference):
        return f"{image} success, but its report names no image with a digest", "failed"
    return f"{image} {result} {reference}", "succeeded" if result in GOOD_REPORTS else "failed"


def run_wait(
    args: argparse.Namespace,
    project: Project,
    *,
    run: Runner,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> int:
    """Run the ``wait`` command, and return its exit status."""

    images = tuple(publish_job_name(image) for image in args.image)
    judged = tuple(args.job or project.check_jobs) + images
    if not judged:
        print(f"{project.path} has no check jobs: name a --job or --image.", file=sys.stderr)
        return 2
    if args.commit is not None:
        try:
            commit = resolve_commit(args.commit, run=run, repo=args.repo)
        except ValueError as error:
            print(error, file=sys.stderr)
            return 2
        ancestry = Ancestry(commit, run=run, repo=args.repo)
        pipeline_wait = PipelineWait(judged, project, ancestry=ancestry)
    else:
        pipeline_wait = PipelineWait(
            judged, project, pipeline=args.pipeline, home=args.pipeline
        )
    outcome = wait(
        pipeline_wait,
        timeout=args.timeout,
        poll_seconds=args.poll,
        run=run,
        clock=clock,
        sleep=sleep,
    )
    if pipeline_wait.failed_job is not None:
        report_failure(pipeline_wait.failed_job, args.save_dir, run=run, project=project)
    if outcome == "succeeded":
        rows = [
            digest_row(pipeline_wait.jobs[name], run=run, project=project) for name in images
        ]
        for line, _ in rows:
            print(line)
        outcome = worst(found for _, found in rows)
    if outcome == "running" and pipeline_wait.pipeline is None:
        print("No pipeline on main holds the commit yet.")
    if outcome == "canceled":
        print("A judged job was canceled, skipped, or waits for a manual start.")
    if outcome == "unread" and pipeline_wait.last_error:
        print(f"GitLab cannot be read: {pipeline_wait.last_error}")
    print(f"Pipeline {pipeline_wait.pipeline or 'none'}: {outcome}")
    return EXIT_STATUS[outcome]


def run_trace(args: argparse.Namespace, project: Project, *, run: Runner) -> int:
    """Run the ``trace`` command, and return its exit status."""

    try:
        trace = job_trace(args.job, run=run, project=project)
    except GitLabError as error:
        print(error, file=sys.stderr)
        return EXIT_STATUS["unread"]
    lines = trace.splitlines()
    if args.grep is not None:
        lines = [line for line in lines if args.grep.search(line)]
    if args.tail is not None:
        lines = lines[-args.tail :] if args.tail else []
    for line in lines:
        print(line)
    return 0


def run_digest(args: argparse.Namespace, project: Project, *, run: Runner) -> int:
    """Run the ``digest`` command, and return its exit status."""

    try:
        if args.job is not None:
            jobs = [dict(api_json(f"{project.api}/jobs/{args.job}", run=run))]
        else:
            jobs = pipeline_jobs(args.pipeline, run=run, project=project)
    except GitLabError as error:
        print(error, file=sys.stderr)
        return EXIT_STATUS["unread"]
    publish = [job for job in jobs if publish_job_image(str(job["name"])) is not None]
    if not publish:
        print("No publish job.")
        return EXIT_STATUS["failed"]
    rows = [digest_row(job, run=run, project=project) for job in publish]
    for line, _ in rows:
        print(line)
    return EXIT_STATUS[worst(found for _, found in rows)]


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse the command line."""

    parser = argparse.ArgumentParser(
        prog="python3 -m dev.tools.pipeline", description=__doc__.split("\n", 1)[0]
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--repo", help="checkout of mcp, such as ../mcp; use the upstream of main"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    wait_parser = commands.add_parser(
        "wait", parents=[common], help="wait for the judged jobs of a pipeline"
    )
    target = wait_parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--commit", help="follow the pipelines on main that hold REV")
    target.add_argument("--pipeline", type=int, help="follow one pipeline")
    wait_parser.add_argument("--job", action="append", help="judged job name, repeatable")
    wait_parser.add_argument(
        "--image", action="append", default=[], help="judge the publish job of this image"
    )
    wait_parser.add_argument(
        "--timeout", type=float, default=3600, help="seconds (default 1 h)"
    )
    wait_parser.add_argument(
        "--poll", type=float, default=30, help="seconds between two reads"
    )
    wait_parser.add_argument(
        "--save-dir", type=Path, help="folder for the trace of a failed job"
    )
    trace_parser = commands.add_parser(
        "trace", parents=[common], help="print the trace of a job"
    )
    trace_parser.add_argument("--job", type=int, required=True)
    trace_parser.add_argument("--tail", type=int, help="print only the last N lines")
    trace_parser.add_argument("--grep", type=re.compile, help="print only lines that match")
    digest_parser = commands.add_parser(
        "digest", parents=[common], help="print the image of each publish job"
    )
    source = digest_parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--pipeline", type=int)
    source.add_argument("--job", type=int)
    return parser.parse_args(list(argv))


def main(
    argv: Sequence[str] | None = None,
    *,
    run: Runner = run_command,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Run one command, and return its exit status."""

    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        project = project_of(args.repo, run=run)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    if args.command == "wait":
        return run_wait(args, project, run=run, clock=clock, sleep=sleep)
    if args.command == "trace":
        return run_trace(args, project, run=run)
    return run_digest(args, project, run=run)


if __name__ == "__main__":
    # A background wait writes to a file or a pipe, so each line must reach it at once.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)
    raise SystemExit(main())
