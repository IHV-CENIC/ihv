"""Apply a new image pin to each live object whose diff shows only the new image.

Usage::

    python3 -m k8s.images.apply_image_pin NEW_REFERENCE [--commit REV] [--repo DIR]
        [--allow REGEX ...] [--only NAMESPACE/NAME ...] [--apply [--applied FILE]] [PATH ...]

Run it after ``python3 -m dev.tools.image_pins update`` is committed. The command reads each
manifest from the commit with ``git show``, never from the working tree. Without paths, it
reads each YAML file of the commit that names ``NEW_REFERENCE``.

Before diff and again before apply, each rolling object must pass local NRP checks and
a server dry-run of the same body. A server warning holds the object for review. Before the
diff, each hostname list of the manifest that holds the same hosts as the live list at the same
place takes the live order. A list order changes no scheduling, and the live list sync and the
manifest sync add new hosts in other orders, so a reorder alone would hold the object.
The object is ready when each changed line is an image line of the same repository, the
``generation`` counter, the ``nrp.ai/username`` last-writer annotation, or a line that matches
an ``--allow`` pattern. Any other changed line holds the object for review. A pattern that
matches an empty line, such as ``""``, is refused, as it would allow each line. Without
``--apply`` the command only reports.

A Job or a Pod runs once, so it takes the pin at its next submission and is skipped. A
document with a ``__PLACEHOLDER__`` name or without a namespace is a template, and is skipped.
A StatefulSet or a DaemonSet is held without a diff, because its restart needs our approval.
The exit status is 1 when an object is held or an apply fails.

A staged rollout gives the objects of its first stage with ``--only``. Each other CronJob,
Deployment, StatefulSet, or DaemonSet is skipped as ``later``. An ``--only`` object that the
pin does not name is ``MISSING`` and counts as held.

``--applied FILE`` writes a JSON list for ``python3 -m k8s.jobs.watch_first_runs``. Each row
names an object that the command applied, its pinned context fingerprint, the new image and
the UTC time before the apply.
FILE must be new. The command writes it also when it stops early, so no apply time is lost.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import copy
from dataclasses import dataclass, field
from datetime import UTC, datetime
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

import yaml

from common.io import kubectl
from common.io.cluster_access import AccessRequest, operator_access
from common.io.nrp_preflight import manifest_report, preview_failed
from k8s.dev.apply_committed import (
    NotCommitted,
    Runner,
    kustomize_folder,
    render_folder,
    run_command,
    show,
)
from k8s.jobs.job_evidence import object_option
from k8s.nodes.current_exclusions import hostname_values

ROLLING_KINDS = frozenset({"CronJob", "Deployment"})
STATEFUL_KINDS = frozenset({"StatefulSet", "DaemonSet"})
ONE_OFF_KINDS = frozenset({"Job", "Pod"})
_DEFAULT_ALLOWED = (
    re.compile(r"generation:"),
    re.compile(r"nrp\.ai/username:"),
)
DIGEST_REFERENCE = re.compile(r"[^@\s]+@sha256:[0-9a-f]{64}")
_SHOWN_LINES = 12
_ERROR_CHARACTERS = 300


@dataclass
class _Tally:
    """Count the result of each object."""

    applied: int = 0
    ready: int = 0
    same: int = 0
    held: int = 0
    skipped: int = 0
    failed: int = 0
    lines: list[str] = field(default_factory=list)
    applied_objects: list[dict[str, str | None]] = field(default_factory=list)

    def summary(self) -> str:
        """Return the count line printed last."""

        failed = f", {self.failed} failed" if self.failed else ""
        return (
            f"{self.applied} applied, {self.ready} ready, {self.same} same, "
            f"{self.held} held, {self.skipped} skipped{failed}"
        )


def changed_lines(diff: str) -> list[str]:
    """Return the added and removed lines of a unified diff, without the file header lines."""

    return [
        line
        for line in diff.splitlines()
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
    ]


def allow_pattern(text: str) -> re.Pattern[str]:
    """Return an ``--allow`` pattern, and refuse one that matches an empty line.

    A pattern such as ``""`` or ``x*`` matches each line, so it would let any change through.
    """

    try:
        pattern = re.compile(text)
    except re.error as error:
        raise argparse.ArgumentTypeError(
            f"{text!r} is not a regular expression: {error}"
        ) from None
    if pattern.search(""):
        raise argparse.ArgumentTypeError(
            f"{text!r} matches an empty line, so it allows each line"
        )
    return pattern


def other_lines(diff: str, *, reference: str, allowed: Sequence[re.Pattern[str]]) -> list[str]:
    """Return the changed lines that are neither an image line of the reference nor allowed.

    Args:
        diff: ``kubectl diff`` output of one object.
        reference: New image reference, such as ``registry/name@sha256:...``.
        allowed: Patterns that a changed line, without its ``+`` or ``-``, can match.

    Returns:
        Each changed line that holds the object.
    """

    name = reference.split("@", 1)[0]
    # A tag follows the last colon of the last path part, so a registry port stays in the name.
    repository = name.rsplit(":", 1)[0] if ":" in name.rsplit("/", 1)[-1] else name
    image = re.compile(rf"(?<![\w./-]){re.escape(repository)}(?::[\w][\w.-]*)?@sha256:")
    patterns = [*_DEFAULT_ALLOWED, *allowed]
    return [
        line
        for line in changed_lines(diff)
        if not image.search(line) and not any(p.search(line[1:].strip()) for p in patterns)
    ]


def reference_paths(run: Runner, repo: str, commit: str, reference: str) -> list[str]:
    """Return each YAML path of the commit that names the reference."""

    result = run(
        [
            "git",
            "-C",
            repo,
            "grep",
            "-l",
            "-F",
            "-e",
            reference,
            commit,
            "--",
            "*.yaml",
            "*.yml",
        ],
        None,
    )
    if result.returncode not in (0, 1):
        raise SystemExit(f"git grep failed: {result.stderr.strip()[:_ERROR_CHARACTERS]}")
    return [line.split(":", 1)[1] for line in result.stdout.splitlines() if ":" in line]


def committed_documents(run: Runner, repo: str, commit: str, path: str) -> list[Any]:
    """Return the YAML documents of one file in the commit, as its apply renders them.

    A file of a kustomize folder gives the render of its folder, so each workload names the
    hashed ConfigMap that the folder apply makes. A script change then shows as a changed
    ConfigMap name in the diff, and the object waits.
    """

    try:
        folder = kustomize_folder(repo, commit, path, run=run)
        if folder is not None:
            text = render_folder(Path(repo), commit, folder, run=run).text
        else:
            text = show(repo, commit, path, run=run)
    except NotCommitted as error:
        raise SystemExit(f"Reading {path} at {commit} failed: {error}") from None
    return list(yaml.safe_load_all(text))


def live_object(doc: dict[str, Any], *, run: Runner) -> dict[str, Any] | None:
    """Return the live object of a manifest, or None when it is absent or the read fails."""

    metadata = doc["metadata"]
    command = ["kubectl", "get", str(doc["kind"]).lower(), str(metadata["name"])]
    command += ["-n", str(metadata["namespace"]), "--ignore-not-found", "-o", "json"]
    result = run(command, None)
    if result.returncode or not result.stdout.strip():
        return None
    live: dict[str, Any] = json.loads(result.stdout)
    return live


def with_live_order(doc: dict[str, Any], live: dict[str, Any] | None) -> dict[str, Any]:
    """Return the manifest with the live order of each hostname list that holds its hosts.

    A list with other hosts keeps the list of the manifest, so its change shows in the diff.
    """

    if live is None:
        return doc
    live_lists = {tuple(path): (raw, hosts) for path, raw, hosts in hostname_values(live)}
    result = copy.deepcopy(doc)
    for path, _, hosts in hostname_values(doc):
        raw, live_hosts = live_lists.get(tuple(path), (None, None))
        if (
            live_hosts is not None
            and live_hosts != hosts
            and sorted(live_hosts) == sorted(hosts)
        ):
            parent: Any = result
            for part in path[:-1]:
                parent = parent[part]
            parent[path[-1]] = raw
    return result


def _apply_document(
    doc: dict[str, Any],
    label: str,
    path: str,
    *,
    run: Runner,
    reference: str,
    allowed: Sequence[re.Pattern[str]],
    apply: bool,
    tally: _Tally,
) -> None:
    """Diff one rolling object, and apply it when its diff shows only allowed lines.

    Each applied object goes to ``tally.applied_objects``, with the new image and the time
    before its apply.
    """

    body = yaml.safe_dump(with_live_order(doc, live_object(doc, run=run)))
    diff = run(["kubectl", "diff", "-f", "-"], body)
    if diff.returncode not in (0, 1):
        tally.held += 1
        tally.lines.append(
            f"HOLD diff error {label}: {diff.stderr.strip()[:_ERROR_CHARACTERS]}"
        )
        return
    if not changed_lines(diff.stdout):
        tally.same += 1
        tally.lines.append(f"SAME {label}")
        return
    other = other_lines(diff.stdout, reference=reference, allowed=allowed)
    if other:
        tally.held += 1
        tally.lines.append(f"HOLD {label}: {len(other)} other changed lines")
        tally.lines += [f"    {line}" for line in other[:_SHOWN_LINES]]
        return
    if not apply:
        tally.ready += 1
        tally.lines.append(f"READY {label}")
        return
    applied_at = datetime.now(UTC).isoformat(timespec="seconds")
    result = run(["kubectl", "apply", "-f", "-"], body)
    output = (result.stdout or result.stderr).strip()[:_ERROR_CHARACTERS]
    if result.returncode == 0:
        tally.applied += 1
        tally.lines.append(f"APPLIED {label}: {output}")
        metadata = doc["metadata"]
        tally.applied_objects.append(
            {
                "kind": str(doc["kind"]),
                "namespace": str(metadata["namespace"]),
                "name": str(metadata["name"]),
                "path": path,
                "image": reference,
                "applied_at": applied_at,
                "context_id": kubectl.active_context(),
            }
        )
    else:
        tally.failed += 1
        tally.lines.append(f"APPLY FAILED {label}: {output}")


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse the command line, and refuse a reference without a full digest."""

    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("reference", help="New image reference with a full sha256 digest.")
    parser.add_argument("paths", nargs="*", help="Manifest paths. Default: search the commit.")
    parser.add_argument("--commit", default="HEAD", help="Commit to read. Default: HEAD.")
    parser.add_argument("--repo", default=".", help="Repository folder. Default: '.'.")
    parser.add_argument(
        "--allow",
        action="append",
        default=[],
        type=allow_pattern,
        help="Regular expression of a changed line that does not hold an object.",
    )
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        type=object_option,
        help="NAMESPACE/NAME of an object of this stage. Each other object waits.",
    )
    parser.add_argument("--apply", action="store_true", help="Apply each ready object.")
    parser.add_argument(
        "--applied", type=Path, help="New JSON file of the applied objects, with --apply."
    )
    args = parser.parse_args(list(argv))
    if not DIGEST_REFERENCE.fullmatch(args.reference):
        parser.error("the reference needs a full sha256 digest, such as NAME@sha256:<64 hex>")
    if args.applied is not None and not args.apply:
        parser.error("--applied needs --apply.")
    if args.applied is not None and args.applied.exists():
        parser.error(f"--applied {args.applied} exists. Give a new file.")
    if args.applied is not None and not args.applied.parent.is_dir():
        parser.error(f"--applied {args.applied}: its folder does not exist.")
    return args


def run_pinned(args: Sequence[str], body: str | None) -> subprocess.CompletedProcess[str]:
    """Check the named rollout object before diff or apply. Keep local reads offline."""

    if args[0] != "kubectl" or args[1] == "kustomize":
        # Git and a folder render read only local files.
        return run_command(args, body)
    if args[1] == "get":
        # A read sends no object, so it needs no preflight or server dry run.
        kubectl.enable_access()
        return run_command(["kubectl", *operator_access().prefix, *args[1:]], None)
    doc = yaml.safe_load(body or "")
    report = manifest_report(doc)
    if report.blocks:
        return subprocess.CompletedProcess(
            args, 2, "", "NRP preflight failed. " + ". ".join(report.blocks)
        )
    for warning in report.warnings:
        print(f"NRP review required for {warning}", file=sys.stderr)
    kind = doc["kind"]
    group = "apps" if kind == "Deployment" else "batch"
    meta = doc["metadata"]
    kubectl.enable_access()
    client = operator_access()
    requests = [
        AccessRequest(verb, kind.lower() + "s", meta["namespace"], group, meta["name"])
        for verb in ("get", "patch")
    ]
    for request in requests:
        if client.check(request) == "denied":
            # Exit 1 means a successful diff with changes.
            return subprocess.CompletedProcess(
                args,
                2,
                "",
                f"Access denied for {request.verb} {kind}. Recheck with --refresh.",
            )
    prefix = ["kubectl", *client.prefix]
    preview = run_command(
        [*prefix, "apply", "--dry-run=server", "--warnings-as-errors", "-f", "-"], body
    )
    if preview_failed(preview.returncode, preview.stderr):
        client.learn(requests, preview.stderr)
        # Admission errors may quote the entire submitted object.
        return subprocess.CompletedProcess(
            args,
            2,
            "",
            f"Server dry-run failed for {kind}. Check access, admission and warnings.",
        )
    result = run_command([*prefix, *args[1:]], body)
    if result.returncode and not (args[1] == "diff" and result.returncode == 1):
        client.learn(requests, result.stderr)
        result.returncode = 2
    return result


def main(argv: Sequence[str] | None = None, *, run: Runner = run_pinned) -> int:
    """Report or apply each object of the commit that names the new reference.

    Args:
        argv: Command-line arguments without the program name.
        run: Command runner for Git and kubectl. Tests give a fake.

    Returns:
        1 when an object is held or an apply fails, else 0.
    """

    args = _parse_args(sys.argv[1:] if argv is None else argv)
    reference: str = args.reference
    paths = args.paths or reference_paths(run, args.repo, args.commit, reference)
    tally = _Tally()
    staged: set[tuple[str, str]] = set(args.only)
    found: set[tuple[str, str]] = set()
    stopped = True
    try:
        found = _apply_paths(args, paths, staged, tally, run=run)
        stopped = False
    finally:
        # An early stop, such as a failed git show, keeps the record of each earlier apply.
        if args.applied is not None:
            args.applied.write_text(json.dumps(tally.applied_objects, indent=1) + "\n")
        if stopped:
            for line in [*tally.lines, f"Stopped early: {tally.summary()}"]:
                print(line)
    for namespace, name in sorted(staged - found):
        tally.held += 1
        tally.lines.append(f"MISSING {namespace}/{name}: the pin names no such object")
    if args.applied is not None:
        tally.lines.append(f"Applied objects: {args.applied}")
    for line in [*tally.lines, tally.summary()]:
        print(line)
    return 1 if tally.held or tally.failed else 0


def _apply_paths(
    args: argparse.Namespace,
    paths: Sequence[str],
    staged: set[tuple[str, str]],
    tally: _Tally,
    *,
    run: Runner,
) -> set[tuple[str, str]]:
    """Sort each document of the paths that names the reference, and apply the ready ones.

    With ``staged``, each other rolling or stateful object waits as ``later``.

    Returns:
        Each staged object that the paths hold.
    """

    reference: str = args.reference
    found: set[tuple[str, str]] = set()
    for path in paths:
        for doc in committed_documents(run, args.repo, args.commit, path):
            if not isinstance(doc, dict) or reference not in yaml.safe_dump(doc):
                continue
            kind = doc.get("kind")
            metadata = doc.get("metadata") or {}
            name = str(metadata.get("name", ""))
            namespace = metadata.get("namespace")
            label = f"{path}: {kind} {namespace}/{name}"
            if staged and kind in ROLLING_KINDS | STATEFUL_KINDS:
                key = (str(namespace), name)
                if key not in staged:
                    tally.skipped += 1
                    tally.lines.append(f"SKIP later {label}")
                    continue
                found.add(key)
            if kind in ONE_OFF_KINDS:
                tally.skipped += 1
                tally.lines.append(f"SKIP one-off {label}")
            elif "__" in name or namespace is None:
                tally.skipped += 1
                tally.lines.append(f"SKIP template {label}")
            elif kind in STATEFUL_KINDS:
                tally.held += 1
                tally.lines.append(f"HOLD stateful {label}: ask before its restart")
            elif kind in ROLLING_KINDS:
                _apply_document(
                    doc,
                    label,
                    path,
                    run=run,
                    reference=reference,
                    allowed=args.allow,
                    apply=args.apply,
                    tally=tally,
                )
            else:
                tally.skipped += 1
                tally.lines.append(f"SKIP kind {label}")
    return found


if __name__ == "__main__":
    raise SystemExit(main())
