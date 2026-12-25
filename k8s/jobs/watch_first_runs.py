"""Follow the first scheduled run of each CronJob after a rollout, and save its evidence.

Run it in the background from the repository root::

    python -m k8s.jobs.watch_first_runs --applied FILE --out FOLDER [--timeout S] [--poll S]
    python -m k8s.jobs.watch_first_runs --cronjob NS/NAME [...] --since TIME [--image REF]
        --out FOLDER

``python -m k8s.images.apply_image_pin REF --apply --applied FILE`` writes FILE. It lists each
object that the command applied, with the new image, context fingerprint and apply time.
Every row must match the pinned context. For an older receipt without that fingerprint,
verify the original target independently, set ``NRP_CONTEXT`` and use the explicit
``--cronjob``, ``--since`` and ``--image`` options above.

For each CronJob, the watch waits for the first scheduled run of the new image. It takes the
earliest Job that the CronJob made at or after the apply time. It skips a Job whose Pod
template does not name the image. With an image, the watch starts ``SKEW_SECONDS`` before
the apply time, so a small clock skew cannot hide a run. A manual run does not count. The
watch then follows the run to its end, as ``follow_job --cronjob`` does.

One loop keeps a separate deadline for each target. Only the next due target opens a
bounded watch, so a quiet target cannot block other reads. Use the timing controls of
``follow_job`` to supply an expected Job duration, poll at a fixed interval or disable
watches. A suspended CronJob
starts no run, so without a run since the apply its watch ends as ``suspended``. A
Deployment or a StatefulSet in FILE is not watched: check it with ``kubectl rollout status``.
The clock of the watch stops while a Mac sleeps, so run the watch under ``caffeinate -i``
there. Pick a first stage whose CronJobs run within ``--timeout``.

The evidence of each run goes to ``FOLDER/<namespace>/<cronjob>/``, in the layout of
``k8s/jobs/job_evidence.py``, with its own ``summary.json``. ``FOLDER/summary.json`` gives
the outcome, the schedule, and the skipped Jobs of each CronJob. An outcome is one of these:

- ``succeeded`` or ``failed``: the run ended so.
- ``running``: no run started, or the run still runs, at ``--timeout``.
- ``gone``: the CronJob does not exist, or the Job of its run was made again.
- ``unread``: the watch cannot read the CronJob.
- ``suspended``: the CronJob is suspended, and no run started since the apply.
- ``unpinned``: the job template of the CronJob names the image in no container, for example
  only in an environment variable. No run can show the new image, so the watch ends at its
  first read.

The exit status is the highest status of the outcomes, in the classes of ``follow_job``:

- 0: each run succeeded, or its CronJob is suspended or unpinned.
- 1: a run did not start or end, or no run succeeded.
- 2: a run failed, or a usage error.
- 3: a CronJob does not exist.
- 4: the watch cannot read a CronJob.

So a watch without one succeeded run never gives 0. The ``--out`` folder must be new or
empty. A staged rollout applies one stage, watches its first runs, and then applies the
rest::

    python -m k8s.images.apply_image_pin REF --apply --only NS/NAME --applied stage-1.json &&
      python -m k8s.jobs.watch_first_runs --applied stage-1.json --out stage-1 &&
      python -m k8s.images.apply_image_pin REF --apply --applied stage-2.json
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys
import time
from typing import Any, Literal

from common.io import kubectl
from k8s.jobs.follow_job import (
    EXIT_STATUS,
    SKEW_SECONDS,
    Follower,
    FollowTiming,
    Outcome,
    RunWatch,
    since_option,
    timing_options,
    uid_of,
    wait_for_change,
)
from k8s.jobs.job_evidence import Evidence, dns_label, new_folder, object_option

WatchOutcome = Outcome | Literal["suspended", "unpinned"]
WATCH_STATUS: dict[WatchOutcome, int] = {
    outcome: status for outcome, status in EXIT_STATUS.items()
}
WATCH_STATUS["suspended"] = 0
WATCH_STATUS["unpinned"] = 0


def images_of(job: Mapping[str, Any]) -> list[str]:
    """Return the image of each container and init container of the Pod template of a Job."""

    spec = job.get("spec", {}).get("template", {}).get("spec", {})
    rows = [*(spec.get("initContainers") or []), *(spec.get("containers") or [])]
    return [str(row.get("image", "")) for row in rows]


@dataclass
class CronJobWatch:
    """The watch of one CronJob: the wait for its first run, then the follow of that run.

    Attributes:
        run_watch: The wait for the first scheduled run since the apply.
        evidence: Evidence folder of the run.
        image: Image reference that the run must name, else ``None``.
        follower: Follow of the run, after it starts.
        outcome: Outcome of the watch, after it ends.
        next_at: Monotonic time when this target needs another read.
    """

    run_watch: RunWatch
    evidence: Evidence
    image: str | None = None
    follower: Follower | None = None
    outcome: WatchOutcome | None = None
    next_at: float = 0

    def step(
        self,
        *,
        log_every: float,
        clock: Callable[[], float],
        expected_duration: float | None = None,
        watch: bool = True,
    ) -> None:
        """Read the CronJob until its run starts, and then poll the run once."""

        if self.follower is None:
            found = self.run_watch.poll(clock())
            if isinstance(found, str):
                self.outcome = found
                return
            if self.unpinned():
                self.outcome = "unpinned"
                print(f"{self.label}: its job template names {self.image} in no container.")
                return
            if found is None:
                if self.run_watch.suspended:
                    self.outcome = "suspended"
                return
            name = str(found["metadata"]["name"])
            if self.image is not None and self.image not in images_of(found):
                self.run_watch.rejected.add(name)
                print(f"{self.label}: Job {name} does not run the new image. We wait on.")
                return
            self.follower = Follower(
                namespace=self.run_watch.namespace,
                name=name,
                evidence=self.evidence,
                log_every=log_every,
                clock=clock,
                uid=uid_of(found),
                timing=FollowTiming(expected_duration, watch=watch),
            )
        outcome = self.follower.poll()
        if outcome != "running":
            self.follower.finish(outcome)
            self.outcome = outcome

    def unpinned(self) -> bool:
        """Return whether a read found a job template that names the image in no container."""

        if self.image is None or self.run_watch.owner is None:
            return False
        return self.image not in images_of(self.run_watch.job_template)

    @property
    def label(self) -> str:
        """Return ``CronJob NAMESPACE/NAME``."""

        return f"CronJob {self.run_watch.namespace}/{self.run_watch.cronjob}"

    def end(self) -> dict[str, Any]:
        """End the watch, and return its row of the summary.

        A watch that still waits or follows at the timeout ends as ``running``. A run that
        still runs gets its summary then.
        """

        if self.outcome is None:
            self.outcome = "running"
            if self.follower is not None:
                self.follower.finish("running")
        return {
            "namespace": self.run_watch.namespace,
            "cronjob": self.run_watch.cronjob,
            "since": self.run_watch.since.isoformat(),
            "image": self.image,
            "schedule": self.run_watch.schedule,
            "outcome": self.outcome,
            "job": self.follower.name if self.follower is not None else None,
            "skipped_jobs": sorted(self.run_watch.rejected),
            "evidence": str(self.evidence.folder),
            "errors": self.run_watch.errors,
        }


def new_watch(
    namespace: str, cronjob: str, since: datetime, image: str | None, out: Path
) -> CronJobWatch:
    """Return the watch of one CronJob, with its evidence folder below ``out``.

    The start time is in whole seconds, as the creation time of a Job is. With an image, the
    watch starts ``SKEW_SECONDS`` earlier, because the image check keeps out an older run.
    """

    start = since.replace(microsecond=0)
    if image is not None:
        start -= timedelta(seconds=SKEW_SECONDS)
    return CronJobWatch(
        RunWatch(namespace, cronjob, start), Evidence(out / namespace / cronjob), image
    )


def watch_all(
    watches: Sequence[CronJobWatch],
    *,
    timeout: float,
    poll_seconds: float | None,
    expected_duration: float | None = None,
    use_watch: bool = True,
    log_every: float,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> list[dict[str, Any]]:
    """Read each target on its own schedule, sharing a single bounded event stream.

    Returns:
        The summary row of each watch, in order.
    """

    deadline = clock() + timeout
    for watch in watches:
        watch.run_watch.timing.watch = use_watch
    while True:
        for watch in watches:
            if watch.outcome is not None or clock() < watch.next_at:
                continue
            watch.step(
                log_every=log_every,
                clock=clock,
                expected_duration=expected_duration,
                watch=use_watch,
            )
            if watch.outcome is None:
                target = watch.follower or watch.run_watch
                watch.next_at = min(deadline, target.next_read(clock(), poll_seconds))
        pending = [watch for watch in watches if watch.outcome is None]
        if not pending or clock() >= deadline:
            break
        next_watch = min(pending, key=lambda item: item.next_at)
        wait_for_change(
            next_watch.follower or next_watch.run_watch,
            until=next_watch.next_at,
            poll_seconds=poll_seconds,
            clock=clock,
            sleep=sleep,
        )
        next_watch.next_at = clock()
    return [watch.end() for watch in watches]


def read_applied(path: Path, out: Path) -> tuple[list[CronJobWatch], list[str]]:
    """Return the watch of each CronJob of an applied file, and the other objects.

    Raises:
        ValueError: If the file is not a list of objects with a kind, a namespace, a name,
            an apply time and a matching context fingerprint.
        argparse.ArgumentTypeError: If a name is not a DNS label, or a time is not ISO 8601.
    """

    entries = json.loads(path.read_text())
    if not isinstance(entries, list):
        raise ValueError(f"{path} holds no list of applied objects.")
    # Check each row before the first watch makes its evidence folder.
    rows: list[tuple[str, str, datetime, str | None]] = []
    others: list[str] = []
    context_ids: set[str] = set()
    for entry in entries:
        try:
            kind, namespace, name = entry["kind"], entry["namespace"], entry["name"]
            applied_at = entry["applied_at"]
        except (KeyError, TypeError) as error:
            raise ValueError(f"{path} has an entry without {error}: {entry!r}") from None
        context_id = entry.get("context_id")
        if not isinstance(context_id, str) or not context_id:
            raise ValueError(
                "Missing context_id. Verify the original target, set NRP_CONTEXT and use "
                "--cronjob NS/NAME --since TIME --image REF."
            )
        context_ids.add(context_id)
        if kind == "CronJob":
            image = entry.get("image")
            when = since_option(applied_at)
            rows.append((dns_label(namespace), dns_label(name), when, image))
        else:
            others.append(f"{kind} {namespace}/{name}")
    if context_ids and context_ids != {kubectl.context_id()}:
        raise ValueError("Every applied object must match the pinned Kubernetes context.")
    return [new_watch(*row, out) for row in rows], others


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse the command line. ``--out`` must be a new or empty folder."""

    parser = argparse.ArgumentParser(
        prog="python -m k8s.jobs.watch_first_runs",
        description="Follow the first scheduled run of each CronJob after a rollout.",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--applied", type=Path, help="file of apply_image_pin --applied")
    source.add_argument(
        "--cronjob", type=object_option, action="append", help="NAMESPACE/NAME, repeatable"
    )
    parser.add_argument("--since", type=since_option, help="with --cronjob: time of the apply")
    parser.add_argument("--image", help="with --cronjob: image reference that a run must name")
    parser.add_argument("--out", type=new_folder, required=True, help="new or empty folder")
    parser.add_argument(
        "--timeout", type=float, default=172800, help="seconds to watch (default 48 h)"
    )
    timing_options(parser)
    parser.add_argument(
        "--log-every",
        type=float,
        default=300,
        help="seconds between two log and event reads of a running Job",
    )
    args = parser.parse_args(list(argv))
    if args.cronjob and args.since is None:
        parser.error("--cronjob needs --since, the time of the apply.")
    if args.applied and (args.since is not None or args.image is not None):
        parser.error("--since and --image go with --cronjob. The applied file holds both.")
    return args


def main(
    argv: Sequence[str] | None = None,
    *,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Watch the CronJobs of the command line, print each outcome, and return the status."""

    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.applied:
        try:
            watches, others = read_applied(args.applied, args.out)
        except (OSError, ValueError, argparse.ArgumentTypeError) as error:
            print(f"--applied {args.applied}: {error}", file=sys.stderr)
            return 2
    else:
        watches = [
            new_watch(namespace, name, args.since, args.image, args.out)
            for namespace, name in args.cronjob
        ]
        others = []
    for label in others:
        print(f"{label}: not watched. Check it with kubectl rollout status.")
    for watch in watches:
        if watch.image is None:
            print(f"{watch.label}: no image given, so only the time decides which run counts.")
    rows = watch_all(
        watches,
        timeout=args.timeout,
        poll_seconds=args.poll,
        expected_duration=args.expected_duration,
        use_watch=not args.no_watch,
        log_every=args.log_every,
        clock=clock,
        sleep=sleep,
    )
    Evidence(args.out).write_json(
        "summary.json",
        {"context_id": kubectl.active_context(), "cronjobs": rows, "not_watched": others},
    )
    for row in rows:
        job = f", run {row['job']}" if row["job"] else ""
        print(f"CronJob {row['namespace']}/{row['cronjob']}: {row['outcome']}{job}.")
    print(f"Evidence: {args.out}")
    status = max((WATCH_STATUS[row["outcome"]] for row in rows), default=0)
    if not any(row["outcome"] == "succeeded" for row in rows):
        print("No run of the new image succeeded.")
        status = max(status, EXIT_STATUS["running"])
    return status


if __name__ == "__main__":
    kubectl.enable_access()
    raise SystemExit(main())
