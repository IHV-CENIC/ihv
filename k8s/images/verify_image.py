"""Run a smoke check of a new image in the Pod template of a committed workload that uses it.

Run it from the repository root, after the commit of ``dev.tools.image_pins update``::

    python3 -m k8s.images.verify_image list REFERENCE [--commit REV] [--repo DIR]
    python3 -m k8s.images.verify_image render|run REFERENCE --check JSON --out FOLDER
        [--commit REV] [--repo DIR] [--consumer NAMESPACE/NAME] [--command CONTAINER=JSON ...]
        [--job-name NAME] [--deadline SECONDS] [--resources CPU,MEMORY] [--dry-run]
        [--timeout SECONDS]

REFERENCE is an image with its digest, such as ``NAME@sha256:<64 hex>``. The command reads each
YAML file of the commit that names it, never the working tree. A consumer is a CronJob, Job, or
Deployment of those files whose Pod template has a container or init container with that
image. The command skips a template: a document without a namespace, or with a
``__PLACEHOLDER__`` name. ``list`` prints the consumers in order of namespace, name, and path.

``render`` and ``run`` take the consumer that ``--consumer`` names. Else they take a CronJob or
a Deployment before a one-off Job, whose copy can wait for an input that a run makes. Then
they take a Pod with only containers of the image before one with other containers. They make
a one-off Job of it with ``k8s/jobs/derived_job.py``. The Job keeps the Pod template of the
consumer: env, secrets, volumes, placement, and resources, so the check runs as the workload
runs. Each container with the image runs the ``--check`` command, a JSON list such as
``["python3", "-c", "import boto3"]``. Each other container would do the work of the consumer,
so each needs ``--command CONTAINER=JSON``, such as ``["true"]``, else the command refuses the
consumer. A command needs one or more words, because an empty one keeps the work of the image.
The Job sends no email or Slack message, and its deadline is ``--deadline`` seconds.
The option ``--resources``, such as ``100m,256Mi``, sets the CPU and memory requests and limits
of each container, so a short check of a large consumer does not hold its large requests.

``render`` writes the Job to ``FOLDER/job.json`` and its source to ``FOLDER/params.json``.
``run`` also creates the Job and follows it into ``FOLDER/follow``, and ``--dry-run`` sends it
with ``--dry-run=server`` only. ``run`` has the exit statuses of ``derived_job run``. ``list``
exits 1 when no workload of the commit uses the image. A usage error, a Git error, a consumer
that is not there, or a refused change gives 2.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
import sys
from typing import Any

from common.io import kubectl
from common.io.redaction import redact
from k8s.dev.apply_committed import NotCommitted, Runner, resolve, run_command
from k8s.images.apply_image_pin import DIGEST_REFERENCE, committed_documents, reference_paths
from k8s.jobs import derived_job
from k8s.jobs.derived_job import (
    KINDS,
    Changes,
    Source,
    all_containers,
    command_pair,
    cpu_memory,
    json_command,
)
from k8s.jobs.job_evidence import dns_label, new_folder, object_option

DEADLINE_SECONDS = 900
# The Job name is the consumer name, cut to fit, and the UTC time of the render.
STAMP = "%m%d%H%M"
# A Job name is a DNS label of at most 63 characters.
NAME_LIMIT = 63


@dataclass(frozen=True)
class Consumer:
    """A committed workload whose Pod template uses the image.

    Attributes:
        source: The workload, as ``derived_job`` takes it.
        namespace: Namespace of the workload.
        checked: Names of the containers with the image.
        others: Names of the other containers and init containers.
    """

    source: Source
    namespace: str
    checked: tuple[str, ...]
    others: tuple[str, ...]

    def label(self) -> str:
        """Return ``NAMESPACE/NAME``."""

        return f"{self.namespace}/{self.source.name}"


def pod_spec(document: dict[str, Any]) -> dict[str, Any]:
    """Return the Pod spec of a CronJob, Job, or Deployment document."""

    spec = document.get("spec") or {}
    if document.get("kind") == "CronJob":
        spec = (spec.get("jobTemplate") or {}).get("spec") or {}
    return dict((spec.get("template") or {}).get("spec") or {})


def consumers(
    reference: str, *, repo: str, ref: str, run: Runner = run_command
) -> list[Consumer]:
    """Return each consumer of the image in a commit, in order of namespace, name, and path.

    Args:
        reference: Image with its digest.
        repo: Repository folder.
        ref: Revision to read.
        run: Runner of Git commands.

    Raises:
        NotCommitted: If the revision names no commit.
        SystemExit: If Git cannot search or read the commit.
    """

    commit = resolve(Path(repo), ref, run=run)
    found = []
    for path in reference_paths(run, repo, commit, reference):
        for document in committed_documents(run, repo, commit, path):
            if not isinstance(document, dict) or document.get("kind") not in KINDS:
                continue
            metadata = document.get("metadata") or {}
            namespace, name = metadata.get("namespace"), str(metadata.get("name") or "")
            if not namespace or not name or "__" in name:
                continue
            pod = pod_spec(document)
            containers = all_containers(pod)
            checked = tuple(c["name"] for c in containers if c.get("image") == reference)
            if checked:
                others = tuple(c["name"] for c in containers if c["name"] not in checked)
                source = Source(path, ref, commit, str(document["kind"]), name, document)
                found.append(Consumer(source, str(namespace), checked, others))
    return sorted(found, key=lambda c: (c.namespace, c.source.name, c.source.path))


def choose(found: Sequence[Consumer], wanted: tuple[str, str] | None) -> Consumer:
    """Return the consumer to copy.

    Args:
        found: Consumers in order.
        wanted: Namespace and name from ``--consumer``, else ``None`` for the first CronJob or
            Deployment before the first Job, and in each, a Pod that runs only the image first.

    Raises:
        LookupError: If no consumer uses the image, or the count of consumers with the wanted
            name is not exactly one.
    """

    if wanted is not None:
        named = [c for c in found if (c.namespace, c.source.name) == wanted]
        if len(named) != 1:
            label = "/".join(wanted)
            raise LookupError(f"{len(named)} consumers named {label} use the image.")
        return named[0]
    if not found:
        raise LookupError("No CronJob, Job, or Deployment of the commit uses the image.")
    # A one-off Job can mount a ConfigMap that only a run makes, so its copy never starts.
    return min(found, key=lambda c: (c.source.kind == "Job", bool(c.others)))


def changes_for(
    consumer: Consumer,
    check: list[str],
    commands: dict[str, list[str]],
    deadline: int,
    resources: tuple[str, str] | None = None,
) -> Changes:
    """Return the changes of the smoke Job: the check, and a command for each other container.

    Args:
        consumer: Workload to copy.
        check: Command of each container with the image.
        commands: Command of each other container, by name.
        deadline: Job deadline in seconds.
        resources: CPU and memory of each container, else ``None`` to keep those of the
            consumer.

    Raises:
        ValueError: If another container has no command, or a command names a checked one.
    """

    doubled = sorted(set(commands) & set(consumer.checked))
    if doubled:
        raise ValueError(f"{', '.join(doubled)}: the image is in it, so it runs the check.")
    missing = [name for name in consumer.others if name not in commands]
    if missing:
        raise ValueError(
            f"{consumer.label()} also runs {', '.join(missing)}. Give each a --command "
            'CONTAINER=JSON, such as ["true"], or choose another consumer with --consumer.'
        )
    every = {name: list(check) for name in consumer.checked} | commands
    sizes = {} if resources is None else dict.fromkeys(every, resources)
    return Changes(commands=every, resources=sizes, quiet=True, deadline=deadline)


def job_name(consumer: Consumer, now: datetime) -> str:
    """Return a Job name from the consumer name and the time, which ``main`` gives in UTC."""

    stamp = now.strftime(STAMP)
    stem = f"verify-{consumer.source.name}"[: NAME_LIMIT - 1 - len(stamp)].rstrip("-")
    return dns_label(f"{stem}-{stamp}")


def digest_reference(text: str) -> str:
    """Return an image reference with its full digest.

    Raises:
        argparse.ArgumentTypeError: If the reference has a tag or a short digest.
    """

    if DIGEST_REFERENCE.fullmatch(text) is None:
        raise argparse.ArgumentTypeError(f"{text} needs a full digest: NAME@sha256:<64 hex>")
    return text


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Return the options of the command line.

    Raises:
        SystemExit: With status 2 on a usage error.
    """

    parser = argparse.ArgumentParser(
        prog="python3 -m k8s.images.verify_image", description=__doc__.split("\n", 1)[0]
    )
    parser.add_argument("action", choices=("list", "render", "run"))
    parser.add_argument("reference", type=digest_reference, help="NAME@sha256:<64 hex>")
    parser.add_argument("--commit", default="HEAD", help="commit to read (default: HEAD)")
    parser.add_argument("--repo", default=".", help="repository folder (default: .)")
    parser.add_argument("--check", type=json_command, help="JSON list: the check command")
    parser.add_argument("--out", type=new_folder, help="new evidence folder")
    parser.add_argument("--consumer", type=object_option, metavar="NAMESPACE/NAME")
    parser.add_argument("--command", type=command_pair, action="append", metavar="C=JSON")
    parser.add_argument("--job-name", type=dns_label, help="default: verify-NAME-MMDDHHMM")
    parser.add_argument(
        "--deadline", type=int, default=DEADLINE_SECONDS, help="Job deadline in seconds"
    )
    parser.add_argument(
        "--resources", type=cpu_memory, metavar="CPU,MEMORY", help="of each container"
    )
    parser.add_argument("--dry-run", action="store_true", help="with run: server dry run only")
    parser.add_argument(
        "--timeout", type=float, default=derived_job.FOLLOW_SECONDS, help="seconds to follow"
    )
    args = parser.parse_args(list(argv))
    if args.action != "list" and (args.check is None or args.out is None):
        parser.error(f"{args.action} needs --check and --out.")
    if args.dry_run and args.action != "run":
        parser.error("--dry-run needs run.")
    return args


def main(
    argv: Sequence[str] | None = None,
    *,
    run: Runner = run_command,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    """List the consumers, or render or run the smoke Job, and return the exit status.

    Args:
        argv: Command line, else ``sys.argv``.
        run: Runner of Git commands.
        now: Clock in UTC, for the Job name.
    """

    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        found = consumers(args.reference, repo=args.repo, ref=args.commit, run=run)
    except NotCommitted as error:
        print(error, file=sys.stderr)
        return 2
    except SystemExit as error:
        # The commit reader of apply_image_pin stops with the error of Git.
        print(redact(str(error.code)), file=sys.stderr)
        return 2
    if args.action == "list":
        for consumer in found:
            others = f" (others: {', '.join(consumer.others)})" if consumer.others else ""
            print(
                f"{consumer.label()} {consumer.source.kind} {consumer.source.path} "
                f"{', '.join(consumer.checked)}{others}"
            )
        return 0 if found else 1
    commands = dict(args.command or [])
    try:
        consumer = choose(found, args.consumer)
        changes = changes_for(consumer, args.check, commands, args.deadline, args.resources)
        name = args.job_name or job_name(consumer, now())
        text = derived_job.render(consumer.source, name, changes, args.out)
    except (LookupError, ValueError) as error:
        print(redact(str(error)), file=sys.stderr)
        return 2
    print(
        f"Job {name} from {consumer.source.kind} {consumer.label()}: {args.out / 'job.json'}"
    )
    if args.action == "render":
        return 0
    kubectl.enable_access()
    return derived_job.run(text, args.out, dry_run=args.dry_run, timeout=args.timeout)


if __name__ == "__main__":
    raise SystemExit(main())
