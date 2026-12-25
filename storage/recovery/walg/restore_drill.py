"""Run the restore check of a WAL-G archive as a drill: plan and restore, and never purge.

Run it from the repository root::

    python -m storage.recovery.walg.restore_drill render|run --archive NAME --out FOLDER
        [--job-name NAME] [--ref HEAD] [--dry-run] [--timeout SECONDS]

The drill is a Job from the committed CronJob ``<archive>-retention``, which
``k8s/jobs/derived_job.py`` makes. Its ``plan`` and ``restore`` steps run as in the monthly
run. Its ``purge`` step only prints ``plan.json`` and ``restore.txt``, so a drill never deletes
a backup or a WAL segment. Each container gets ``QUIET_ENV``, so a drill sends no email or
Slack message. The Job has no CronJob owner, so the CronJob alerts do not count it.

``run`` first reads the namespace. It refuses while another Job or Pod uses the claim
``<archive>-retention-scratch``, because each restore first empties that claim. It also
refuses when a monthly run can start while the drill runs: from ``startingDeadlineSeconds``
before now to the Job deadline after now, with a margin of 10 minutes on each side. Without
``startingDeadlineSeconds``, a missed run can start later, so the window starts one day
before now. A live drill needs our approval first. ``--dry-run`` sends the Job with
``--dry-run=server`` only.

Exit status: the status of ``derived_job``, else 2 when the drill refuses to start, and 4
when the read of the namespace fails.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from common.io import kubectl
from common.io.redaction import redact
from k8s.jobs import derived_job
from k8s.jobs.follow_job import EXIT_STATUS, READ_ERRORS
from k8s.jobs.job_evidence import (
    PROCESS_SECONDS,
    REQUEST_SECONDS,
    dns_label,
    job_state,
    new_folder,
)

# The manifest of each archive. Its CronJob <archive>-retention is the source of the drill.
ARCHIVES = {
    "cvat-postgres-walg": "vision/cvat/k8s/cvat-postgres-walg.yaml",
    "ihv-alert-audit-postgres-walg": "k8s/monitoring/alert-audit-postgres-walg.yaml",
    "label-studio-postgres-walg": "vision/label-studio/k8s/label-studio-postgres-walg.yaml",
    "map-postgis-west-walg": "map/k8s/postgis-west-walg.yaml",
    "thingsboard-native-postgres-walg": "sensors/thingsboard/k8s/native/postgres-walg.yaml",
    "thingsboard-timescaledb-walg": "sensors/influxdb/runtime/timescaledb-walg.yaml",
}
INIT_STEPS = ["plan", "restore"]
MAIN_STEPS = ["purge"]
# The drill replaces the purge with a print of the plan and of the restore result.
READ_RESULT = ["cat", "/work/plan.json", "/work/restore.txt"]
# A word in the command or the arguments of a drill step that can delete data.
DELETE_WORD = re.compile(r"purge|delete", re.IGNORECASE)
# The one form of schedule that the drill reads: minute, hour, and day of each month.
MONTHLY = re.compile(r"(\d{1,2}) (\d{1,2}) (\d{1,2}) \* \*")
MARGIN = timedelta(minutes=10)
# A missed run without startingDeadlineSeconds can start later: the drill waits one day.
NO_START_DEADLINE = timedelta(days=1)


class Busy(RuntimeError):
    """Another run can use the scratch claim while the drill runs."""


def retention_name(archive: str) -> str:
    """Return the name of the retention CronJob of an archive."""

    return f"{archive}-retention"


def scratch_claim(archive: str) -> str:
    """Return the name of the scratch claim of an archive."""

    return f"{archive}-retention-scratch"


def drill_changes() -> derived_job.Changes:
    """Return the changes that make a retention Job a drill."""

    return derived_job.Changes(commands={"purge": list(READ_RESULT)}, quiet=True)


def check_drill(job: Mapping[str, Any]) -> None:
    """Refuse a drill without a deadline, with other steps, or with a step that can delete.

    Raises:
        ValueError: If the Job has no deadline, the containers differ from the steps of the
            retention, or a command or an argument names a purge or a delete.
    """

    if not job["spec"].get("activeDeadlineSeconds"):
        raise ValueError("The retention Job has no deadline, so a drill could run on.")
    pod = job["spec"]["template"]["spec"]
    init = [container["name"] for container in pod.get("initContainers", [])]
    main = [container["name"] for container in pod.get("containers", [])]
    if init != INIT_STEPS or main != MAIN_STEPS:
        raise ValueError(
            f"The retention runs {init} then {main}. The drill knows only "
            f"{INIT_STEPS} then {MAIN_STEPS}."
        )
    for container in [*pod["initContainers"], *pod["containers"]]:
        words = [*container.get("command", []), *container.get("args", [])]
        if any(DELETE_WORD.search(word) for word in words):
            raise ValueError(f"Step {container['name']} can delete: {redact(' '.join(words))}")


def render(archive: str, job_name: str, ref: str, out: Path) -> str:
    """Write the drill Job and its parameters to ``out``, and return the bytes of the Job."""

    source = derived_job.read_source(
        ARCHIVES[archive], ref, "CronJob", retention_name(archive)
    )
    return derived_job.render(source, job_name, drill_changes(), out, check=check_drill)


def monthly_times(
    schedule: str, zone: str | None, start: datetime, end: datetime
) -> list[datetime]:
    """Return the times of a monthly schedule after ``start`` and before ``end``.

    A schedule without a time zone runs in UTC, the zone of the controller. A month without
    the day, such as April for day 31, has no run.

    Raises:
        ValueError: If the schedule is not ``M H D * *`` with a minute, an hour, and a day of
            a month, or the zone is not known.
    """

    match = MONTHLY.fullmatch(schedule.strip())
    if match is None:
        raise ValueError(f"The drill reads only a schedule 'M H D * *', not {schedule!r}.")
    minute, hour, day = (int(group) for group in match.groups())
    if minute > 59 or hour > 23 or not 1 <= day <= 31:
        raise ValueError(f"The schedule {schedule!r} names no time of a month.")
    try:
        zone_info = ZoneInfo(zone) if zone else UTC
    except ZoneInfoNotFoundError as error:
        raise ValueError(f"The time zone {zone!r} is not known.") from error
    local = start.astimezone(zone_info)
    year, month = local.year, local.month
    times: list[datetime] = []
    while True:
        try:
            time = datetime(year, month, day, hour, minute, tzinfo=zone_info)
        except ValueError:
            time = None
        if time is not None and time >= end:
            return times
        if time is not None and time > start:
            times.append(time)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def uses_claim(pod: Mapping[str, Any], claim: str) -> bool:
    """Return whether a Pod spec mounts a claim."""

    return any(
        (volume.get("persistentVolumeClaim") or {}).get("claimName") == claim
        for volume in pod.get("volumes", [])
    )


def list_items(namespace: str, kind: str) -> list[dict[str, Any]]:
    """Return the objects of a kind in a namespace."""

    found = kubectl.run_json(
        "get",
        kind,
        "-o",
        "json",
        namespace=namespace,
        request_timeout=REQUEST_SECONDS,
        timeout=PROCESS_SECONDS,
    )
    items = found.get("items") if isinstance(found, dict) else None
    if not isinstance(items, list):
        raise ValueError(f"kubectl get {kind} gave no list.")
    return items


def check_free(archive: str, namespace: str, deadline: int, now: datetime) -> None:
    """Refuse a drill while another run uses the scratch claim, or can start before it ends.

    Raises:
        Busy: If a Job or a Pod that runs uses the claim, or a monthly run can start.
        KubectlError, subprocess.TimeoutExpired, ValueError: If a read fails.
    """

    claim = scratch_claim(archive)
    for job in list_items(namespace, "jobs"):
        if job_state(job) == "running" and uses_claim(job["spec"]["template"]["spec"], claim):
            raise Busy(f"Job {job['metadata']['name']} runs and uses {claim}.")
    for pod in list_items(namespace, "pods"):
        phase = (pod.get("status") or {}).get("phase")
        if phase not in ("Succeeded", "Failed") and uses_claim(pod["spec"], claim):
            raise Busy(f"Pod {pod['metadata']['name']} is {phase} and uses {claim}.")
    cronjob = kubectl.run_json(
        "get",
        "cronjob",
        retention_name(archive),
        "--ignore-not-found",
        "-o",
        "json",
        namespace=namespace,
        request_timeout=REQUEST_SECONDS,
        timeout=PROCESS_SECONDS,
    )
    if cronjob is None:
        return
    if not isinstance(cronjob, dict) or not isinstance(cronjob.get("spec"), dict):
        raise ValueError(f"kubectl get cronjob {retention_name(archive)} gave no CronJob.")
    spec = cronjob["spec"]
    if spec.get("suspend"):
        return
    start = spec.get("startingDeadlineSeconds")
    late = NO_START_DEADLINE if start is None else timedelta(seconds=start)
    times = monthly_times(
        spec["schedule"],
        spec.get("timeZone"),
        now - late - MARGIN,
        now + timedelta(seconds=deadline) + MARGIN,
    )
    if times:
        raise Busy(
            f"The monthly run of {times[0].isoformat()} can start while the drill runs."
        )


def run(
    archive: str, text: str, out: Path, *, dry_run: bool, timeout: float, now: datetime
) -> int:
    """Start the drill when the claim is free, follow it, and return the exit status."""

    job = json.loads(text)
    namespace = job["metadata"]["namespace"]
    try:
        check_free(archive, namespace, job["spec"]["activeDeadlineSeconds"], now)
    except Busy as busy:
        print(f"The drill of {archive} does not start: {busy}", file=sys.stderr)
        return EXIT_STATUS["failed"]
    except READ_ERRORS as error:
        print(f"The read of {namespace} failed: {redact(str(error))}", file=sys.stderr)
        return EXIT_STATUS["unread"]
    return derived_job.run(text, out, dry_run=dry_run, timeout=timeout)


def parse_args(argv: Sequence[str], now: datetime) -> argparse.Namespace:
    """Return the options of the command line."""

    parser = argparse.ArgumentParser(
        prog="python -m storage.recovery.walg.restore_drill",
        description="Run the restore check of a WAL-G archive, and never purge.",
    )
    parser.add_argument("action", choices=("render", "run"))
    parser.add_argument("--archive", choices=sorted(ARCHIVES), required=True)
    parser.add_argument("--out", type=new_folder, required=True, help="evidence folder")
    parser.add_argument(
        "--job-name", type=dns_label, help="default: <archive>-drill-<UTC time>"
    )
    parser.add_argument("--ref", default="HEAD", help="Git revision (default: HEAD)")
    parser.add_argument("--dry-run", action="store_true", help="with run: server dry run only")
    parser.add_argument(
        "--timeout", type=float, default=derived_job.FOLLOW_SECONDS, help="seconds to follow"
    )
    args = parser.parse_args(argv)
    if args.dry_run and args.action != "run":
        parser.error("--dry-run needs run.")
    if args.job_name is None:
        args.job_name = f"{args.archive}-drill-{now:%Y%m%d%H%M}"
    return args


def main(argv: Sequence[str] | None = None, *, now: datetime | None = None) -> int:
    """Render or run the drill of the command line, and return the exit status."""

    now = now or datetime.now(UTC)
    args = parse_args(sys.argv[1:] if argv is None else argv, now)
    try:
        text = render(args.archive, args.job_name, args.ref, args.out)
    except (LookupError, ValueError, subprocess.CalledProcessError) as error:
        print(redact(str(error)), file=sys.stderr)
        return 2
    if args.action == "render":
        print(f"Drill {args.job_name}: rendered in {args.out / 'job.json'}.")
        return 0
    return run(
        args.archive, text, args.out, dry_run=args.dry_run, timeout=args.timeout, now=now
    )


if __name__ == "__main__":
    kubectl.enable_access()
    raise SystemExit(main())
