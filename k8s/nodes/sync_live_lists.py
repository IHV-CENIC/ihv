"""Set the hostname lists of drifted live objects to the published node exclusion registry.

After a node review publishes the registry, a live object keeps its old lists until we apply
its manifest or its restart CronJob patches it. This command patches only the lists, one object
at a time, with the operations of ``k8s.nodes.current_exclusions``. For each object it saves
the live JSON and runs the patch as a server dry run, which must leave no list that differs.
With ``--apply`` it sends the patch and waits until the object is ready before the next one:
``rollout status`` for a Deployment or StatefulSet, and the Ready instance Pods that carry the
new lists for a CloudNativePG ``Cluster`` or a Zalando ``postgresql``. A CronJob, and a
StatefulSet with the ``OnDelete`` strategy, take the lists at their next Pod.

A patch of a Pod template restarts the Pods. For a StatefulSet or a database cluster, that
restarts a database, so these kinds stay held without ``--allow-stateful``. A list in the text
of a ConfigMap has no JSON path, so the command names the object, and its manifest carries the
change.

Each patch tests the UID, the resourceVersion, and the old value of each list, so the API
server refuses it when the object changed after the read. An object that does not exist is
absent, and the run goes on. With ``--apply``, the command stops at the first failure. A dry
run changes nothing, so it reports each object. Each run stops before the next object when the
stop file exists. It writes ``results.json`` after each object.

Usage:
    python -m k8s.nodes.sync_live_lists --out DIR --all [--apply]
    python -m k8s.nodes.sync_live_lists --out DIR --drift REPORT.json [--apply]
    python -m k8s.nodes.sync_live_lists --out DIR --target NAMESPACE/KIND/NAME ... [--apply]
"""

from __future__ import annotations

import argparse
import base64
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any

from common.io import kubectl as kubectl_cli
from k8s.nodes.cluster_node_exclusions import load_manifest, read_json
from k8s.nodes.current_exclusions import current_list_ops
from k8s.nodes.live_drift import hostname_lists, live_drift
from k8s.nodes.registry_files import FILES, generation

# Runs kubectl with these arguments and returns its output. It raises KubectlError.
Kubectl = Callable[..., str]

PUBLISHED_NAMESPACE = "ihv-cenic"
PUBLISHED_READER = "deployment/map-dagster-daemon"
REGISTRY_FILE = "cluster-node-exclusions.json.gz"
CONSUMERS_FILE = "cluster-node-consumers.json.gz"
# Kinds whose short name kubectl could read as a resource of another API group.
RESOURCES = {
    "Cluster": "clusters.postgresql.cnpg.io",
    "postgresql": "postgresqls.acid.zalan.do",
}
# A patch of these kinds restarts a database or another stateful Pod.
STATEFUL_KINDS = frozenset({"StatefulSet", "Cluster", "postgresql"})
ROLLOUT_KINDS = frozenset({"Deployment", "StatefulSet"})
# The instance Pods of a database cluster: label selector and the spec field of their count.
INSTANCES = {
    "Cluster": ("cnpg.io/cluster={name},cnpg.io/podRole=instance", "instances"),
    "postgresql": ("cluster-name={name}", "numberOfInstances"),
}
ROLLOUT_TIMEOUT = "900s"
INSTANCE_WAIT_SECONDS = 1800
INSTANCE_POLL_SECONDS = 15


@dataclass(frozen=True)
class Target:
    """One live object that holds hostname lists."""

    namespace: str
    kind: str
    name: str

    @classmethod
    def parse(cls, text: str) -> Target:
        """Read ``NAMESPACE/KIND/NAME``."""
        parts = text.split("/")
        if len(parts) != 3 or not all(parts):
            raise argparse.ArgumentTypeError(f"{text!r} is not NAMESPACE/KIND/NAME")
        return cls(*parts)

    @property
    def label(self) -> str:
        """Return ``KIND NAMESPACE/NAME`` for the printed lines."""
        return f"{self.kind} {self.namespace}/{self.name}"

    @property
    def stem(self) -> str:
        """Return the file name stem of the evidence of this object."""
        return f"{self.namespace}_{self.kind}_{self.name}"


@dataclass(frozen=True)
class Result:
    """The outcome of one object: its status, a short reason, and the number of lists set."""

    status: str
    detail: str
    lists: int = 0


def drift_targets(report: dict[str, Any]) -> list[Target]:
    """Return each object of a ``live_drift report`` with a drifted or stricter list, once."""
    found = [
        Target(record["namespace"], record["kind"], record["name"])
        for record in report["drift"] + report["stricter"]
    ]
    return list(dict.fromkeys(found))


def read_published(
    kubectl: Kubectl, out: Path, published: Path | None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Read one generation from the running daemon or an explicit evidence folder."""

    if published is None:
        published = out / "published"
        published.mkdir(parents=True, exist_ok=True)
        # Resolve once. A publication between the two reads cannot mix generations.
        script = (
            "from pathlib import Path; import json,base64,sys; "
            "root=Path('/etc/ihv/node-exclusions/current').resolve(strict=True); "
            "print(json.dumps({f:base64.b64encode((root/f).read_bytes()).decode() "
            "for f in sys.argv[1:]}))"
        )
        files = json.loads(
            kubectl(
                "exec",
                PUBLISHED_READER,
                "-c",
                "daemon",
                "--",
                "python3",
                "-c",
                script,
                REGISTRY_FILE,
                CONSUMERS_FILE,
                namespace=PUBLISHED_NAMESPACE,
                request_timeout=30,
                timeout=45,
            )
        )
        for name in (REGISTRY_FILE, CONSUMERS_FILE):
            (published / name).write_bytes(base64.b64decode(files[name], validate=True))
    data = load_manifest(published / REGISTRY_FILE)
    return data, read_json(published / CONSUMERS_FILE)["consumers"]


def _write(path: Path, value: Any) -> None:
    """Write one JSON evidence file."""
    path.write_text(json.dumps(value, indent=2) + "\n")


def _new_lists(ops: list[dict[str, Any]]) -> list[frozenset[str]]:
    """Return the hosts of each list that the replace operations write."""
    lists = []
    for op in ops:
        if op["op"] == "replace":
            value = op["value"]
            items = value.split(",") if isinstance(value, str) else value
            lists.append(frozenset(item.strip() for item in items if item.strip()))
    return lists


def _carries(pod: dict[str, Any], lists: list[frozenset[str]]) -> bool:
    """Return whether a Pod is Ready, is not being deleted, and holds each new list."""
    ready = any(
        condition["type"] == "Ready" and condition["status"] == "True"
        for condition in pod.get("status", {}).get("conditions", [])
    )
    held = hostname_lists(pod)
    deleting = pod["metadata"].get("deletionTimestamp")
    return ready and not deleting and all(hosts in held for hosts in lists)


def _wait(
    target: Target,
    after: dict[str, Any],
    lists: list[frozenset[str]],
    kubectl: Kubectl,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
) -> Result:
    """Wait until the patched object runs Pods with the new lists, where it has such Pods."""
    count = len(lists)
    if target.kind in ROLLOUT_KINDS:
        if after["spec"].get("updateStrategy", {}).get("type") == "OnDelete":
            return Result(
                "patched", "OnDelete: each Pod takes the lists at its restart", count
            )
        kubectl(
            "-n",
            target.namespace,
            "rollout",
            "status",
            f"{target.kind.lower()}/{target.name}",
            f"--timeout={ROLLOUT_TIMEOUT}",
        )
        return Result("ready", "rollout complete", count)
    if target.kind not in INSTANCES:
        return Result("patched", "the next Pod takes the lists", count)
    selector, field = INSTANCES[target.kind]
    want = int(after["spec"].get(field, 1))
    deadline = clock() + INSTANCE_WAIT_SECONDS
    while True:
        pods = json.loads(
            kubectl(
                "-n",
                target.namespace,
                "get",
                "pods",
                "-l",
                selector.format(name=target.name),
                "-o",
                "json",
            )
        )["items"]
        ready = sum(_carries(pod, lists) for pod in pods)
        detail = f"{ready}/{want} instances Ready with the new lists"
        if ready == want:
            return Result("ready", detail, count)
        if clock() >= deadline:
            return Result("failed", f"{detail} after {INSTANCE_WAIT_SECONDS // 60} min", count)
        sleep(INSTANCE_POLL_SECONDS)


def sync_object(
    target: Target,
    data: dict[str, Any],
    consumers: list[dict[str, Any]],
    out: Path,
    *,
    apply: bool,
    allow_stateful: bool,
    kubectl: Kubectl,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> Result:
    """Save one live object, dry-run its patch, and with ``apply`` send it and wait."""
    identity = (target.kind, target.namespace, target.name)
    entry = next(
        (e for e in consumers if (e["kind"], e["namespace"], e["name"]) == identity), None
    )
    if entry is None:
        return Result("failed", "the published consumer index does not name it")
    resource = RESOURCES.get(target.kind, target.kind.lower())
    text = kubectl(
        "-n",
        target.namespace,
        "get",
        resource,
        target.name,
        "--ignore-not-found",
        "-o",
        "json",
    )
    if not text.strip():
        return Result("absent", "no live object has this name")
    live = json.loads(text)
    _write(out / f"{target.stem}.before.json", live)
    ops = current_list_ops(live, data, consumers)
    if not ops:
        report = live_drift(data, {"consumers": [entry], "unchecked": []}, lambda _: live)
        # A stricter list in ConfigMap text, which keeps a released host, has no patch either.
        lists = len(report["drift"]) + len(report["stricter"])
        if lists:
            return Result("manual", f"{lists} lists need its manifest")
        return Result("current", "its lists match the registry")
    meta = live["metadata"]
    patch = [
        {"op": "test", "path": "/metadata/uid", "value": meta["uid"]},
        {"op": "test", "path": "/metadata/resourceVersion", "value": meta["resourceVersion"]},
        *ops,
    ]
    patch_file = out / f"{target.stem}.patch.json"
    _write(patch_file, patch)
    command = ["-n", target.namespace, "patch", resource, target.name, "--type=json"]
    command += ["--patch-file", str(patch_file), "-o", "json"]
    dry = json.loads(kubectl(*command, "--dry-run=server", "--warnings-as-errors"))
    count = len(ops) // 2
    if current_list_ops(dry, data, consumers):
        return Result("failed", "the server dry run left a list that differs", count)
    if target.kind in STATEFUL_KINDS and not allow_stateful:
        return Result("held", "its patch restarts a database. Add --allow-stateful", count)
    if not apply:
        return Result("dry run", "the server accepted the patch", count)
    after = json.loads(kubectl(*command))
    _write(out / f"{target.stem}.after.json", after)
    return _wait(target, after, _new_lists(ops), kubectl, sleep, clock)


def sync(
    targets: Sequence[Target],
    data: dict[str, Any],
    consumers: list[dict[str, Any]],
    out: Path,
    *,
    apply: bool,
    allow_stateful: bool,
    stop_file: Path,
    kubectl: Kubectl,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> list[dict[str, Any]]:
    """Sync each target in order. Stop at the stop file, and with ``apply`` at a failure."""
    results: list[dict[str, Any]] = []
    for target in targets:
        if stop_file.exists():
            result = Result("stopped", f"{stop_file} exists")
        else:
            try:
                result = sync_object(
                    target,
                    data,
                    consumers,
                    out,
                    apply=apply,
                    allow_stateful=allow_stateful,
                    kubectl=kubectl,
                    sleep=sleep,
                    clock=clock,
                )
            except (kubectl_cli.KubectlError, subprocess.TimeoutExpired) as error:
                result = Result("failed", str(error))
        results.append(asdict(target) | asdict(result))
        _write(out / "results.json", results)
        print(f"{target.label}: {result.status}, {result.detail}", flush=True)
        if result.status == "stopped" or (apply and result.status == "failed"):
            break
    return results


def main(argv: Sequence[str] | None = None, *, kubectl: Kubectl = kubectl_cli.run) -> int:
    """Sync the named objects or those of a drift report. Exit 1 when one fails."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True, help="Folder for the evidence")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--all", action="store_true", help="Each published consumer")
    source.add_argument("--drift", type=Path, help="A JSON report of live_drift report")
    source.add_argument("--target", type=Target.parse, action="append", help="NS/KIND/NAME")
    parser.add_argument(
        "--published", type=Path, help="Folder with the two published archives"
    )
    parser.add_argument("--apply", action="store_true", help="Send each patch and wait")
    parser.add_argument(
        "--allow-stateful", action="store_true", help="Also patch StatefulSets and databases"
    )
    parser.add_argument(
        "--stop-file",
        type=Path,
        help="Stop before the next object when it exists. Default OUT/STOP",
    )
    args = parser.parse_args(argv)
    if kubectl is kubectl_cli.run:
        kubectl_cli.enable_access()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.apply and args.published:
        digest = generation({name: (args.published / name).read_bytes() for name in FILES})
        for namespace in ("ihv-cenic", "nrp-thingsboard"):
            receipt = args.published / namespace / "published"
            if not receipt.is_file() or receipt.read_text().strip() != digest:
                parser.error(f"Missing or different publication receipt for {namespace}")
    data, consumers = read_published(kubectl, args.out, args.published)
    if args.all:
        targets = [Target(e["namespace"], e["kind"], e["name"]) for e in consumers]
    else:
        targets = args.target or drift_targets(json.loads(args.drift.read_text()))
    results = sync(
        targets,
        data,
        consumers,
        args.out,
        apply=args.apply,
        allow_stateful=args.allow_stateful,
        stop_file=args.stop_file or args.out / "STOP",
        kubectl=kubectl,
    )
    counts = Counter(result["status"] for result in results)
    print(", ".join(f"{n} {status}" for status, n in sorted(counts.items())) or "no objects")
    return int(counts["failed"] > 0)


if __name__ == "__main__":
    sys.exit(main())
