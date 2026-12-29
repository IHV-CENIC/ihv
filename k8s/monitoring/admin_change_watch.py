"""Watch our workloads for changes that NRP cluster admins make.

On November 20 an NRP admin changed the nginx image of two of our Deployments with
``kubectl set image``. Nothing told us, and we found the change 32 days later. The record
``tmp/tasks/k8s/version-audit-1222/README.md`` has its traces. This watch reads both of our
namespaces every 15 minutes and reports three kinds of findings:

- ``writer``: a Deployment, StatefulSet, DaemonSet, or Job whose ``nrp.ai/username``
  annotation names a human account that the config does not allow. The NRP admission webhook
  writes the account of the last writer there. Kubernetes controllers and service accounts
  have names that start with ``system:``. Other kinds carry no such annotation.
- ``kill``: a ``Killing`` event of a Pod with no cause in the events of its namespace. A cause
  is a ``SuccessfulDelete`` event that names the Pod or its Job, an eviction, preemption, or
  deadline event of the Pod, the ``ReaderStopped`` event that ``k8s.jobs.reader_pod`` writes
  when it stops a reader, a probe failure in the message, or a Pod name that a pattern of
  the config matches, such as the job Pods that our GitLab runner deletes. Events expire
  after about 1 hour, and a cause event comes a few seconds before its kill, so the check
  judges a kill only while its first event is under 45 minutes old. A run every 15 minutes
  still sees each one three times. A database operator that
  replaces a Pod leaves no cause event, so a pattern names the mirror Pods that the refresh
  hibernates, and a planned restart of a database cluster gets an acknowledgement first.
- ``workload``: a maintained workload that is gone, that has fewer replicas than its manifest,
  or whose ``suspend`` differs from its manifest. The ``workloads`` command writes the expected
  state of each Deployment, StatefulSet, and CronJob in the registry targets of ``k8s/nodes``,
  the manifests that we keep applied, into the watch ConfigMap.

An acknowledgement in the config covers one finding until its review date. The ``check``
command prints the result as JSON and exits 1 when a finding has no acknowledgement, an
acknowledgement expired, or a read failed, so the CronJob failure alert fires.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, date, datetime, timedelta
import json
from pathlib import Path
import re
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "k8s/monitoring/admin-change-watch.yaml"
NAMESPACES = ("ihv-cenic", "nrp-thingsboard")
WRITER_ANNOTATION = "nrp.ai/username"
SYSTEM_PREFIX = "system:"
# The list path of each kind that the watch reads.
LIST_PATHS = {
    "CronJob": "/apis/batch/v1/namespaces/{namespace}/cronjobs",
    "DaemonSet": "/apis/apps/v1/namespaces/{namespace}/daemonsets",
    "Deployment": "/apis/apps/v1/namespaces/{namespace}/deployments",
    "Event": "/api/v1/namespaces/{namespace}/events",
    "Job": "/apis/batch/v1/namespaces/{namespace}/jobs",
    "StatefulSet": "/apis/apps/v1/namespaces/{namespace}/statefulsets",
}
# The kinds that the NRP webhook marks with their last writer.
WRITER_KINDS = ("Deployment", "StatefulSet", "DaemonSet", "Job")
# The kinds whose expected state the watch compares.
WORKLOAD_KINDS = ("Deployment", "StatefulSet", "CronJob")
# Event reasons of a Pod that stop it for a known cause.
# ReaderStopped is the STOP_REASON of k8s.jobs.reader_pod. The image of the watch does not
# carry that module.
POD_CAUSES = frozenset(
    {
        "DeadlineExceeded",
        "Evicted",
        "Preempted",
        "Preempting",
        "ReaderStopped",
        "TaintManagerEviction",
    }
)
# The kill check skips older kills, whose cause events can expire first. See the docstring.
KILL_MAX_AGE = timedelta(minutes=45)
PROBE_FAILURE = re.compile(r"failed (?:liveness|startup) probe")
# A ReplicaSet, Job, or DaemonSet writes "Deleted pod: NAME", a StatefulSet "delete Pod NAME".
DELETED_POD = re.compile(r"\b[Dd]elete(?:d)? [Pp]od:? (?P<pod>[a-z0-9][a-z0-9.-]*)")
# A CronJob writes "Deleted job NAME". Its Pods are named after the Job.
DELETED_JOB = re.compile(r"\b[Dd]eleted job (?P<job>[a-z0-9][a-z0-9.-]*)")
PAGE_SIZE = "250"
# The writer check reads only the metadata of the kinds that it alone reads.
METADATA_ONLY = frozenset({"DaemonSet", "Job"})
METADATA_ACCEPT = "application/json;as=PartialObjectMetadataList;g=meta.k8s.io;v=v1"

Lister = Callable[[str, str], list[dict[str, Any]]]


def object_label(kind: str, namespace: str, name: str) -> str:
    """Return the label of one object in findings and acknowledgements."""
    return f"{kind} {namespace}/{name}"


def writer_findings(
    kind: str, namespace: str, items: Iterable[Mapping[str, Any]], allowed: Iterable[str]
) -> list[dict[str, str]]:
    """Return each object whose last writer is a human account that the config does not allow.

    Args:
        kind: Kind of the listed objects.
        namespace: Namespace of the listed objects.
        items: Listed objects.
        allowed: Accounts that may write our objects, such as our own.

    Returns:
        One ``writer`` finding for each such object, with the account as its detail.
    """
    allowed = set(allowed)
    found = []
    for item in items:
        metadata = item.get("metadata", {})
        writer = (metadata.get("annotations") or {}).get(WRITER_ANNOTATION, "")
        if writer and not writer.startswith(SYSTEM_PREFIX) and writer not in allowed:
            found.append(
                {
                    "check": "writer",
                    "object": object_label(kind, namespace, metadata.get("name", "")),
                    "detail": writer,
                }
            )
    return found


def _first_seen(event: Mapping[str, Any]) -> datetime | None:
    """Return the time of the first occurrence of an event, or None when it has none."""
    stamp = event.get("firstTimestamp") or event.get("eventTime")
    return datetime.fromisoformat(stamp) if stamp else None


def kill_findings(
    namespace: str, events: Iterable[Mapping[str, Any]], patterns: Iterable[str], now: datetime
) -> list[dict[str, str]]:
    """Return each ``Killing`` event of a Pod that no other event or allowed pattern explains.

    Args:
        namespace: Namespace of the events.
        events: Listed events of the namespace.
        patterns: Regular expressions of Pod names that our own tools delete.
        now: Time of the run. A kill with a first event older than ``KILL_MAX_AGE`` is skipped.

    Returns:
        One ``kill`` finding for each such Pod, with the event message as its detail.
    """
    events = list(events)
    explained: set[str] = set()
    deleted_jobs: set[str] = set()
    for event in events:
        involved = event.get("involvedObject", {})
        message = event.get("message") or ""
        if event.get("reason") == "SuccessfulDelete":
            explained.update(match["pod"] for match in DELETED_POD.finditer(message))
            deleted_jobs.update(match["job"] for match in DELETED_JOB.finditer(message))
        if involved.get("kind") == "Pod" and event.get("reason") in POD_CAUSES:
            explained.add(involved.get("name", ""))
    compiled = [re.compile(pattern) for pattern in patterns]
    found: dict[str, dict[str, str]] = {}
    for event in events:
        involved = event.get("involvedObject", {})
        pod = involved.get("name", "")
        message = event.get("message") or ""
        first = _first_seen(event)
        if (
            event.get("reason") != "Killing"
            or involved.get("kind") != "Pod"
            or (first is not None and now - first >= KILL_MAX_AGE)
            or pod in explained
            or PROBE_FAILURE.search(message)
            or any(pod.startswith(f"{job}-") for job in deleted_jobs)
            or any(pattern.search(pod) for pattern in compiled)
        ):
            continue
        found.setdefault(
            pod,
            {
                "check": "kill",
                "object": object_label("Pod", namespace, pod),
                "detail": message,
            },
        )
    return list(found.values())


def workload_findings(
    expected: Iterable[Mapping[str, Any]],
    live: Mapping[tuple[str, str, str], Mapping[str, Any]],
) -> list[dict[str, str]]:
    """Return each maintained workload that is gone, smaller, or suspended otherwise.

    Args:
        expected: The expected kind, namespace, name, and ``replicas`` or ``suspend`` of each
            maintained workload.
        live: The live object of each kind, namespace, and name.

    Returns:
        One ``workload`` finding for each difference.
    """
    found = []
    for entry in expected:
        key = (entry["kind"], entry["namespace"], entry["name"])
        label = object_label(*key)
        item = live.get(key)
        if item is None:
            found.append({"check": "workload", "object": label, "detail": "gone"})
            continue
        spec = item.get("spec", {})
        if "replicas" in entry and spec.get("replicas", 1) < entry["replicas"]:
            detail = f"replicas {spec.get('replicas', 1)} below {entry['replicas']}"
            found.append({"check": "workload", "object": label, "detail": detail})
        if "suspend" in entry and bool(spec.get("suspend", False)) != entry["suspend"]:
            detail = (
                f"suspend {bool(spec.get('suspend', False))} instead of {entry['suspend']}"
            )
            found.append({"check": "workload", "object": label, "detail": detail})
    return found


def settle(
    findings: Iterable[dict[str, str]], acknowledged: Iterable[Mapping[str, str]], today: date
) -> dict[str, list[Any]]:
    """Split the findings into open and acknowledged ones, and list expired acknowledgements.

    An acknowledgement covers a finding with the same check, object, and detail until its
    review date. After that date it covers nothing and counts as expired.

    Args:
        findings: Findings of one run.
        acknowledged: Acknowledgements of the config, each with a reason and a review date.
        today: Date of the run.

    Returns:
        ``open``, ``acknowledged``, and ``expired`` lists.
    """
    current = []
    expired = []
    for entry in acknowledged:
        if date.fromisoformat(entry["review"]) < today:
            expired.append(dict(entry))
        else:
            current.append(entry)
    keys = {(entry["check"], entry["object"], entry["detail"]) for entry in current}
    result: dict[str, list[Any]] = {"open": [], "acknowledged": [], "expired": expired}
    for finding in findings:
        covered = (finding["check"], finding["object"], finding["detail"]) in keys
        result["acknowledged" if covered else "open"].append(finding)
    return result


def check(
    config: Mapping[str, Any],
    workloads: Iterable[Mapping[str, Any]],
    list_items: Lister,
    now: datetime,
) -> dict[str, Any]:
    """Read both namespaces and return the findings of all three checks.

    Args:
        config: ``allowed_writers``, ``pod_patterns``, and ``acknowledged`` of the watch.
        workloads: Expected state of each maintained workload.
        list_items: Returns the listed objects of one kind in one namespace. It raises
            ``OSError``, ``RuntimeError``, or ``ValueError`` when the read fails.
        now: Time of the run, in UTC. Its date decides which acknowledgements expired.

    Returns:
        The ``open``, ``acknowledged``, and ``expired`` findings, the read ``errors``, and the
        number of objects and events that each check read.
    """
    workloads = list(workloads)
    findings: list[dict[str, str]] = []
    errors: list[str] = []
    checked = {"writer": 0, "kill": 0, "workload": len(workloads)}
    live: dict[tuple[str, str, str], Mapping[str, Any]] = {}
    unread: set[tuple[str, str]] = set()
    patterns = [entry["pattern"] for entry in config.get("pod_patterns", [])]
    for namespace in NAMESPACES:
        for kind in sorted(set(WRITER_KINDS) | set(WORKLOAD_KINDS) | {"Event"}):
            try:
                items = list_items(kind, namespace)
            except (OSError, RuntimeError, ValueError) as error:
                errors.append(f"{kind} {namespace}: {type(error).__name__}: {error}")
                unread.add((kind, namespace))
                continue
            if kind == "Event":
                checked["kill"] += len(items)
                findings += kill_findings(namespace, items, patterns, now)
                continue
            if kind in WRITER_KINDS:
                checked["writer"] += len(items)
                findings += writer_findings(
                    kind, namespace, items, config.get("allowed_writers", [])
                )
            for item in items:
                live[(kind, namespace, item.get("metadata", {}).get("name", ""))] = item
    readable = [
        entry for entry in workloads if (entry["kind"], entry["namespace"]) not in unread
    ]
    findings += workload_findings(readable, live)
    result = settle(findings, config.get("acknowledged", []), now.date())
    return result | {"errors": errors, "checked": checked}


def expected_workloads(root: Path = ROOT) -> list[dict[str, Any]]:
    """Return the expected state of each maintained workload in the node registry targets.

    Args:
        root: Checkout that holds the registry and its targets.

    Returns:
        Kind, namespace, and name of each Deployment, StatefulSet, and CronJob of our
        namespaces, with the ``replicas`` of a Deployment or StatefulSet and the ``suspend`` of
        a CronJob. A missing value takes its Kubernetes default.
    """
    import yaml

    from k8s.nodes.cluster_node_exclusions import load_manifest

    data = load_manifest(root / "k8s/config/cluster-node-exclusions.json")
    found: dict[tuple[str, str, str], dict[str, Any]] = {}
    for target in data["targets"]:
        for document in yaml.safe_load_all((root / target).read_text()):
            if not isinstance(document, dict):
                continue
            items = document.get("items", []) if document.get("kind") == "List" else [document]
            for item in items:
                metadata = item.get("metadata") or {}
                namespace = metadata.get("namespace")
                if item.get("kind") not in WORKLOAD_KINDS or namespace not in NAMESPACES:
                    continue
                entry: dict[str, Any] = {
                    "kind": item["kind"],
                    "namespace": namespace,
                    "name": metadata["name"],
                }
                spec = item.get("spec") or {}
                if item["kind"] == "CronJob":
                    entry["suspend"] = bool(spec.get("suspend", False))
                else:
                    entry["replicas"] = int(spec.get("replicas", 1))
                found[(entry["kind"], namespace, entry["name"])] = entry
    return [found[key] for key in sorted(found)]


def render_workloads(text: str, workloads: list[dict[str, Any]]) -> str:
    """Write the expected workloads into the ``workloads.json`` block of the watch manifest.

    Args:
        text: Watch manifest text with a ``workloads.json: |`` block.
        workloads: Expected workloads, as :func:`expected_workloads` returns them.

    Returns:
        The manifest text with one JSON line for each workload in the block.

    Raises:
        ValueError: If the manifest has no such block.
    """
    block = re.compile(
        r"^(?P<head>(?P<indent> *)workloads\.json: \|\n)(?:(?P=indent)  .*\n)*", re.M
    )
    match = block.search(text)
    if match is None:
        raise ValueError("the watch manifest has no workloads.json block")
    body_indent = match["indent"] + "  "
    lines = ["["]
    for number, entry in enumerate(workloads):
        comma = "," if number < len(workloads) - 1 else ""
        lines.append(f"  {json.dumps(entry)}{comma}")
    lines.append("]")
    body = "".join(f"{body_indent}{line}\n" for line in lines)
    return text[: match.start()] + match["head"] + body + text[match.end() :]


def api_lister(client: Any) -> Lister:
    """Return a lister that reads each list page through a Kubernetes API client.

    Args:
        client: Client with the ``request`` method of ``KubernetesServiceAccountClient``.

    Returns:
        A lister that follows each ``continue`` token, and reads only the metadata of the kinds
        in :data:`METADATA_ONLY`.
    """

    def list_items(kind: str, namespace: str) -> list[dict[str, Any]]:
        path = LIST_PATHS[kind].format(namespace=namespace)
        query = {"limit": PAGE_SIZE}
        accept = METADATA_ACCEPT if kind in METADATA_ONLY else None
        items: list[dict[str, Any]] = []
        while True:
            page = client.request(path, query=query, accept_header=accept)
            # An empty list can come back with ``"items": null``.
            items += page.get("items") or []
            token = (page.get("metadata") or {}).get("continue")
            if not token:
                return items
            query = query | {"continue": token}

    return list_items


def main(argv: list[str] | None = None, list_items: Lister | None = None) -> int:
    """Run the watch, or write or check the expected workloads in the watch manifest."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("check", help="Read both namespaces and print the findings")
    run.add_argument("--config", type=Path, required=True)
    run.add_argument("--workloads", type=Path, required=True)
    workloads = commands.add_parser("workloads", help="Write the expected workloads")
    workloads.add_argument("--check", action="store_true", help="Exit 1 if the list differs")
    args = parser.parse_args(argv)
    if args.command == "workloads":
        text = MANIFEST.read_text()
        updated = render_workloads(text, expected_workloads())
        if updated != text and not args.check:
            MANIFEST.write_text(updated)
        if updated != text:
            print(MANIFEST.relative_to(ROOT))
        return int(updated != text and args.check)
    config = json.loads(args.config.read_text())
    expected = json.loads(args.workloads.read_text())
    if list_items is None:
        from k8s.runtime.k8s_service_account import KubernetesServiceAccountClient

        list_items = api_lister(KubernetesServiceAccountClient.from_environment())
    result = check(config, expected, list_items, datetime.now(UTC))
    print(json.dumps(result, indent=2))
    return int(bool(result["open"] or result["expired"] or result["errors"]))


if __name__ == "__main__":
    sys.exit(main())
