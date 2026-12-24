"""Make a one-off Job from a committed workload, save it, and run and follow it.

Run it from the repository root::

    python -m k8s.jobs.derived_job render|run --manifest PATH --kind KIND --name NAME
        --job-name JOB --out FOLDER [--ref HEAD] [--command CONTAINER=JSON]
        [--append-arg CONTAINER=ARG] [--env CONTAINER=NAME=VALUE] [--image CONTAINER=REF]
        [--quiet] [--deadline SECONDS] [--dry-run] [--timeout SECONDS]

The source is one ``CronJob``, ``Job``, or ``Deployment`` of a manifest at a commit, which the
command reads with ``git show``, never from the working tree. The Job keeps the Pod template
of the source: image, placement, volumes, secrets, and resources. Only named containers change:

- ``--command C=JSON`` sets the command of container ``C`` from a JSON list and removes its
  arguments. ``--append-arg C=ARG`` adds one argument. ``--env C=NAME=VALUE`` sets one
  variable. A variable whose name looks like a secret, such as ``API_TOKEN``, takes only an
  empty value, and an option such as ``--token=x`` is refused, because ``job.json`` keeps each
  value. A secret comes from the source. Each new command word is at most 200 characters on
  one line: code ships in an image, not in the Job.
- ``--image C=REF`` sets the image of container ``C``.
- ``--quiet`` sets ``QUIET_ENV`` of ``k8s/nodes/native_probe.py`` in each container, so the
  Job sends no email or Slack message.
- ``--deadline S`` sets the Job deadline to ``S`` seconds and the Pod deadline to ``S - 60``,
  so a stalled Pod ends while the Job can still save its log. A source Job deadline without a
  Pod deadline gets the same Pod deadline.

A ``CronJob`` gives its job template. A ``Job`` gives its spec. A ``Deployment`` gives its Pod
template, with ``restartPolicy: Never``, ``backoffLimit: 0``, no probes, and a deadline of
3600 s unless ``--deadline`` sets one. Its Pod labels are replaced, so no Service or network
policy that selects the Deployment selects the Job. A ``StatefulSet`` is refused, because a Job
cannot carry its volume claim templates.

``render`` writes the Job to ``FOLDER/job.json`` and the source and changes to
``FOLDER/params.json``. ``run`` also sends those bytes with ``kubectl create``. It saves the
reply in ``created.json`` and follows the Job with ``k8s/jobs/follow_job.py`` into
``FOLDER/follow``. ``--dry-run`` sends the Job with ``--dry-run=server`` and makes nothing. The
command never deletes a Job, so the failed-Job archive can read a failure.

Exit status: 0 for a rendered Job or an accepted dry run, and 2 for a usage error or a source
that is not there. Else a class of ``follow_job``: 2 (failed) for a refused create, 4 (unread)
for a create that fails in another way, so that the Job can exist, and the class of the follow.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from copy import deepcopy
from dataclasses import dataclass, field
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import yaml

from common.io import kubectl
from common.io.kubectl import KubectlError
from common.io.redaction import SECRET_NAME, redact
from k8s.dev.apply_committed import read_committed
from k8s.jobs.follow_job import EXIT_STATUS, Follower, follow, uid_of
from k8s.jobs.job_evidence import (
    PROCESS_SECONDS,
    REFUSED,
    REQUEST_SECONDS,
    SECRET_OPTION,
    Evidence,
    dns_label,
    new_folder,
)
from k8s.nodes.native_probe import QUIET_ENV

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
MANAGER_LABEL = "app.kubernetes.io/managed-by"
MANAGER = "k8s.jobs.derived_job"
DERIVED_LABEL = "ihv.cenic/derived-job"
FROM_ANNOTATION = "ihv.cenic/derived-from"
SOURCE_ANNOTATION = "ihv.cenic/derived-source"
KINDS = ("CronJob", "Job", "Deployment")
PROBES = ("livenessProbe", "readinessProbe", "startupProbe")
DEPLOYMENT_DEADLINE_SECONDS = 3600
# The Pod ends this many seconds before the Job, so a stalled run keeps its log.
POD_DEADLINE_MARGIN_SECONDS = 60
# A new command word: a short fixed command. Code ships in an image.
MAX_WORD = 200
# The longest follow of run: 48 hours.
FOLLOW_SECONDS = 172800


@dataclass(frozen=True)
class Source:
    """One workload of a committed manifest.

    Attributes:
        path: Manifest path, relative to the repository root.
        ref: Git revision that the command read, as given.
        commit: Full hash of that revision.
        kind: ``CronJob``, ``Job``, or ``Deployment``.
        name: Name of the workload.
        workload: The workload object.
    """

    path: str
    ref: str
    commit: str
    kind: str
    name: str
    workload: dict[str, Any]


@dataclass
class Changes:
    """The changes of the Job, by container name.

    Attributes:
        commands: New command of each container.
        appended: Arguments to add to each container, in order.
        env: Variables to set in each container.
        images: New image of each container.
        quiet: Whether each container gets ``QUIET_ENV``.
        deadline: Job deadline in seconds, else ``None`` to keep the source deadline.
    """

    commands: dict[str, list[str]] = field(default_factory=dict)
    appended: dict[str, list[str]] = field(default_factory=dict)
    env: dict[str, dict[str, str]] = field(default_factory=dict)
    images: dict[str, str] = field(default_factory=dict)
    quiet: bool = False
    deadline: int | None = None

    def containers(self) -> set[str]:
        """Return the names of the containers that a change names."""

        return {*self.commands, *self.appended, *self.env, *self.images}


def read_source(path: str, ref: str, kind: str, name: str) -> Source:
    """Return the one workload of a kind and name in a manifest at a revision.

    A working file that differs from the commit gets a warning on standard error.

    Raises:
        LookupError: If the manifest holds no such workload, or more than one.
        NotCommitted: If git cannot read the revision or the path.
    """

    committed = read_committed(path, ref, repo=REPOSITORY_ROOT)
    committed.warn()
    documents = yaml.safe_load_all(committed.text)
    found = [
        document
        for document in documents
        if isinstance(document, dict)
        and document.get("kind") == kind
        and (document.get("metadata") or {}).get("name") == name
    ]
    if len(found) != 1:
        raise LookupError(f"{path} at {ref} holds {len(found)} {kind} named {name}.")
    return Source(committed.path, ref, committed.commit, kind, name, found[0])


def job_spec(source: Source, job_name: str) -> tuple[dict[str, Any], dict[str, str]]:
    """Return the Job spec and the Job labels that the source gives."""

    workload = source.workload
    if source.kind == "CronJob":
        template = workload["spec"]["jobTemplate"]
        return deepcopy(template["spec"]), dict(
            (template.get("metadata") or {}).get("labels", {})
        )
    if source.kind == "Job":
        spec = deepcopy(workload["spec"])
        spec.pop("selector", None)
        spec.pop("manualSelector", None)
        return spec, dict(workload["metadata"].get("labels", {}))
    template = deepcopy(workload["spec"]["template"])
    template["metadata"] = {"labels": {MANAGER_LABEL: MANAGER, DERIVED_LABEL: job_name}}
    template["spec"]["restartPolicy"] = "Never"
    for container in all_containers(template["spec"]):
        for probe in PROBES:
            container.pop(probe, None)
    spec = {"backoffLimit": 0, "template": template}
    return spec, {}


def all_containers(pod: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the init containers and the containers of a Pod spec."""

    return [*pod.get("initContainers", []), *pod.get("containers", [])]


def set_env(container: dict[str, Any], values: dict[str, str]) -> None:
    """Set variables of a container in place, and keep the order of the others."""

    kept = [row for row in container.get("env", []) if row["name"] not in values]
    container["env"] = kept + [{"name": key, "value": value} for key, value in values.items()]


def check_words(commands: Sequence[Sequence[str]]) -> None:
    """Refuse a new command word that holds a secret option or code.

    Raises:
        ValueError: If a word is an option with a secret name, such as ``--token=x``, or is
            longer than ``MAX_WORD`` characters, or holds a line break.
    """

    for words in commands:
        for word in words:
            if SECRET_OPTION.match(word):
                raise ValueError(
                    f"{redact(word)} looks like a secret option. Give a secret in the source."
                )
            if len(word) > MAX_WORD or "\n" in word:
                raise ValueError(
                    f"A command word holds {len(word)} characters or a line break. "
                    "Ship code in an image."
                )


def derive_job(source: Source, job_name: str, changes: Changes) -> dict[str, Any]:
    """Return the one-off Job of a source with the changes.

    Raises:
        ValueError: If the source kind cannot give a Job, a change names a container that the
            Pod does not have, a change holds a secret or code, or the deadline is too short
            for the Pod deadline.
    """

    if source.kind not in KINDS:
        raise ValueError(f"A {source.kind} cannot give a Job. Use one of {', '.join(KINDS)}.")
    namespace = (source.workload.get("metadata") or {}).get("namespace")
    if not namespace:
        raise ValueError(f"{source.kind} {source.name} names no namespace.")
    spec, labels = job_spec(source, job_name)
    pod = spec["template"]["spec"]
    containers = {container["name"]: container for container in all_containers(pod)}
    unknown = changes.containers() - set(containers)
    if unknown:
        raise ValueError(f"The Pod has no container named {', '.join(sorted(unknown))}.")
    secrets = sorted(
        key
        for values in changes.env.values()
        for key, value in values.items()
        if value and SECRET_NAME.search(key)
    )
    if secrets:
        raise ValueError(
            f"{', '.join(secrets)} can only be empty. Give a secret in the source."
        )
    check_words([*changes.commands.values(), *changes.appended.values()])
    for name, command in changes.commands.items():
        containers[name]["command"] = list(command)
        containers[name].pop("args", None)
    for name, arguments in changes.appended.items():
        container = containers[name]
        target = "args" if "args" in container or "command" not in container else "command"
        container[target] = [*container.get(target, []), *arguments]
    for name, image in changes.images.items():
        containers[name]["image"] = image
    for name, values in changes.env.items():
        set_env(containers[name], values)
    if changes.quiet:
        for container in containers.values():
            set_env(container, QUIET_ENV)
    deadline = changes.deadline
    if deadline is None and source.kind == "Deployment":
        deadline = DEPLOYMENT_DEADLINE_SECONDS
    if deadline is None and "activeDeadlineSeconds" not in pod:
        deadline = spec.get("activeDeadlineSeconds")
    if deadline is not None:
        if deadline <= 2 * POD_DEADLINE_MARGIN_SECONDS:
            raise ValueError(
                f"The deadline must be more than {2 * POD_DEADLINE_MARGIN_SECONDS} s."
            )
        spec["activeDeadlineSeconds"] = deadline
        pod["activeDeadlineSeconds"] = deadline - POD_DEADLINE_MARGIN_SECONDS
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": job_name,
            "namespace": namespace,
            "labels": {**labels, MANAGER_LABEL: MANAGER},
            "annotations": {
                FROM_ANNOTATION: f"{source.kind.lower()}/{source.name}",
                SOURCE_ANNOTATION: f"{source.path}@{source.commit}",
            },
        },
        "spec": spec,
    }


def render(
    source: Source,
    job_name: str,
    changes: Changes,
    out: Path,
    *,
    check: Callable[[dict[str, Any]], None] | None = None,
) -> str:
    """Write the Job and its parameters to ``out``, and return the bytes of the Job.

    ``check`` reads the Job first, and an error that it raises stops the write.
    """

    job = derive_job(source, job_name, changes)
    if check is not None:
        check(job)
    text = json.dumps(job, indent=1, sort_keys=True) + "\n"
    evidence = Evidence(out)
    (out / "job.json").write_text(text)
    params = {
        "source": {
            "path": source.path,
            "ref": source.ref,
            "commit": source.commit,
            "kind": source.kind,
            "name": source.name,
        },
        "job_name": job_name,
        "changes": {
            "commands": changes.commands,
            "appended": changes.appended,
            "env": changes.env,
            "images": changes.images,
            "quiet": changes.quiet,
            "deadline": changes.deadline,
        },
    }
    evidence.write_json("params.json", params)
    return text


def run(
    text: str,
    out: Path,
    *,
    dry_run: bool = False,
    timeout: float = FOLLOW_SECONDS,
    poll_seconds: float = 15,
    log_every: float = 300,
) -> int:
    """Create the rendered Job, follow it, and return the exit status."""

    job = json.loads(text)
    namespace, name = job["metadata"]["namespace"], job["metadata"]["name"]
    target = f"Job {namespace}/{name}"
    try:
        reply = kubectl.run(
            "create",
            *(["--dry-run=server"] if dry_run else []),
            "-f",
            "-",
            "-o",
            "json",
            namespace=namespace,
            input_text=text,
            request_timeout=REQUEST_SECONDS,
            timeout=PROCESS_SECONDS,
        )
    except (KubectlError, subprocess.TimeoutExpired) as error:
        print(f"{target}: the create failed: {redact(str(error))}", file=sys.stderr)
        if REFUSED.search(str(error)):
            return EXIT_STATUS["failed"]
        if not dry_run:
            print(f"{target} can exist. Read it before a new run.", file=sys.stderr)
        return EXIT_STATUS["unread"]
    try:
        created = json.loads(reply)
    except ValueError:
        created = None
    if not isinstance(created, dict) or not (dry_run or uid_of(created)):
        print(f"{target}: kubectl gave no Job. The Job can exist.", file=sys.stderr)
        return EXIT_STATUS["unread"]
    Evidence(out).write_json("dry-run.json" if dry_run else "created.json", created)
    if dry_run:
        print(f"{target}: the server accepts the Job. Nothing was made.")
        return 0
    follower = Follower(
        namespace=namespace,
        name=name,
        evidence=Evidence(out / "follow"),
        log_every=log_every,
        uid=uid_of(created),
    )
    outcome = follow(follower, timeout=timeout, poll_seconds=poll_seconds)
    print(f"{target}: {outcome}. Evidence: {out / 'follow'}")
    return EXIT_STATUS[outcome]


def pair(text: str) -> tuple[str, str]:
    """Split ``CONTAINER=VALUE`` at its first ``=``."""

    container, equals, value = text.partition("=")
    if not container or not equals:
        raise argparse.ArgumentTypeError(f"{text} must be CONTAINER=VALUE.")
    return container, value


def json_command(text: str) -> list[str]:
    """Return a command from a JSON list of one or more strings.

    An empty command would keep the entrypoint of the image, which does the work of the source,
    so it is refused.

    Raises:
        argparse.ArgumentTypeError: If the text is not JSON, not a list of strings, or empty.
    """

    try:
        command = json.loads(text)
    except json.JSONDecodeError as error:
        raise argparse.ArgumentTypeError(f"{text}: {error}") from error
    if not isinstance(command, list) or not command:
        raise argparse.ArgumentTypeError(f"{text} must give a JSON list of strings.")
    if not all(isinstance(word, str) for word in command):
        raise argparse.ArgumentTypeError(f"{text} must give a JSON list of strings.")
    return command


def command_pair(text: str) -> tuple[str, list[str]]:
    """Split ``CONTAINER=JSON``, where the JSON is a list of one or more strings.

    Raises:
        argparse.ArgumentTypeError: If the text has no container, or its command is refused.
    """

    container, value = pair(text)
    return container, json_command(value)


def env_pair(text: str) -> tuple[str, tuple[str, str]]:
    """Split ``CONTAINER=NAME=VALUE``."""

    container, rest = pair(text)
    name, equals, value = rest.partition("=")
    if not name or not equals:
        raise argparse.ArgumentTypeError(f"{text} must be CONTAINER=NAME=VALUE.")
    return container, (name, value)


def changes_of(args: argparse.Namespace) -> Changes:
    """Return the changes that the command line gives."""

    changes = Changes(quiet=args.quiet, deadline=args.deadline)
    for container, command in args.command or []:
        changes.commands[container] = command
    for container, argument in args.append_arg or []:
        changes.appended.setdefault(container, []).append(argument)
    for container, (name, value) in args.env or []:
        changes.env.setdefault(container, {})[name] = value
    for container, image in args.image or []:
        changes.images[container] = image
    return changes


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Return the options of the command line."""

    parser = argparse.ArgumentParser(
        prog="python -m k8s.jobs.derived_job",
        description="Make a one-off Job from a committed workload, and run it.",
    )
    parser.add_argument("action", choices=("render", "run"))
    parser.add_argument("--manifest", required=True, help="manifest path in the repository")
    parser.add_argument("--ref", default="HEAD", help="Git revision (default: HEAD)")
    parser.add_argument("--kind", choices=KINDS, required=True)
    parser.add_argument("--name", required=True, help="name of the workload")
    parser.add_argument("--job-name", type=dns_label, required=True)
    parser.add_argument("--out", type=new_folder, required=True, help="evidence folder")
    parser.add_argument("--command", type=command_pair, action="append", metavar="C=JSON")
    parser.add_argument("--append-arg", type=pair, action="append", metavar="C=ARG")
    parser.add_argument("--env", type=env_pair, action="append", metavar="C=NAME=VALUE")
    parser.add_argument("--image", type=pair, action="append", metavar="C=REF")
    parser.add_argument("--quiet", action="store_true", help="no email or Slack message")
    parser.add_argument("--deadline", type=int, help="Job deadline in seconds")
    parser.add_argument("--dry-run", action="store_true", help="with run: server dry run only")
    parser.add_argument(
        "--timeout", type=float, default=FOLLOW_SECONDS, help="seconds to follow"
    )
    args = parser.parse_args(argv)
    if args.dry_run and args.action != "run":
        parser.error("--dry-run needs run.")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    """Render or run the Job of the command line, and return the exit status."""

    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        source = read_source(args.manifest, args.ref, args.kind, args.name)
        text = render(source, args.job_name, changes_of(args), args.out)
    except (LookupError, ValueError, subprocess.CalledProcessError) as error:
        print(redact(str(error)), file=sys.stderr)
        return 2
    if args.action == "render":
        print(f"Job {args.job_name}: rendered in {args.out / 'job.json'}.")
        return 0
    return run(text, args.out, dry_run=args.dry_run, timeout=args.timeout)


if __name__ == "__main__":
    raise SystemExit(main())
