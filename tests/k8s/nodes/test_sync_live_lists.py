"""Contracts of the command that patches drifted live hostname lists to the registry."""

from __future__ import annotations

import base64
import copy
import gzip
import json
from pathlib import Path
from typing import Any

import pytest

from common.io.kubectl import KubectlError
from k8s.nodes import sync_live_lists as module
from k8s.nodes.cluster_node_exclusions import MANIFEST
from k8s.nodes.live_drift import hostname_lists
from k8s.nodes.sync_live_lists import Target

SVC = ["a.example", "b.example", "c.example"]
STEPS = ["d.example", "e.example"]
REGISTRY = {"profiles": {"svc": SVC, "steps": STEPS}}


def _consumer(kind: str, name: str) -> dict[str, Any]:
    """Return the index entry of one object with both profiles."""
    return {"kind": kind, "namespace": "ns", "name": name, "profiles": ["svc", "steps"]}


def _workload(
    kind: str, name: str, not_in: list[str], avoid: str, **spec: Any
) -> dict[str, Any]:
    """Return a live object with one NotIn list and one ``*_AVOID_NODES`` value."""
    pod = {
        "affinity": {
            "nodeAffinity": {
                "requiredDuringSchedulingIgnoredDuringExecution": {
                    "nodeSelectorTerms": [
                        {
                            "matchExpressions": [
                                {
                                    "key": "kubernetes.io/hostname",
                                    "operator": "NotIn",
                                    "values": not_in,
                                }
                            ]
                        }
                    ]
                }
            }
        },
        "containers": [{"name": "app", "env": [{"name": "STEP_AVOID_NODES", "value": avoid}]}],
    }
    return {
        "kind": kind,
        "metadata": {
            "namespace": "ns",
            "name": name,
            "uid": f"uid-{name}",
            "resourceVersion": "1",
        },
        "spec": {"template": {"spec": pod}, **spec},
    }


def _old(kind: str, name: str, **spec: Any) -> dict[str, Any]:
    """Return an object whose lists miss one host of each profile."""
    return _workload(kind, name, SVC[:2], ",".join(STEPS[:1]), **spec)


def _pointer(path: str) -> list[str | int]:
    """Split a JSON Pointer into keys and list indexes."""
    parts: list[str | int] = []
    for part in path.split("/")[1:]:
        text = part.replace("~1", "/").replace("~0", "~")
        parts.append(int(text) if text.isdigit() else text)
    return parts


def _apply(obj: dict[str, Any], patch: list[dict[str, Any]], args: tuple[str, ...]) -> None:
    """Apply the test and replace operations of a JSON Patch as the API server does."""
    for op in patch:
        *parents, last = _pointer(op["path"])
        node: Any = obj
        for part in parents:
            node = node[part]
        if op["op"] == "test" and node[last] != op["value"]:
            raise KubectlError(1, ["kubectl", *args], "", "the test operation failed")
        if op["op"] == "replace":
            node[last] = op["value"]


class FakeCluster:
    """A kubectl stand-in that keeps objects by namespace, resource, and name."""

    def __init__(
        self, objects: list[dict[str, Any]], pod_polls: list[list[Any]] | None = None
    ):
        self.objects = {
            (
                o["metadata"]["namespace"],
                module.RESOURCES.get(o["kind"], o["kind"].lower()),
                o["metadata"]["name"],
            ): o
            for o in objects
        }
        self.pod_polls = pod_polls or []
        self.calls: list[tuple[str, ...]] = []
        self.dry_run_keeps_lists = False
        self.refuse: set[str] = set()

    def __call__(self, *args: str) -> str:
        self.calls.append(args)
        namespace, verb = args[1], args[2]
        if verb == "rollout":
            return "successfully rolled out\n"
        if verb == "get" and args[3] == "pods":
            return json.dumps({"items": self.pod_polls.pop(0)})
        key = (namespace, args[3], args[4])
        if verb == "get":
            found = self.objects.get(key)
            return json.dumps(found) if found else ""
        if args[4] in self.refuse:
            raise KubectlError(1, ["kubectl", *args], "", "the object has been modified")
        patch = json.loads(Path(args[args.index("--patch-file") + 1]).read_text())
        changed = copy.deepcopy(self.objects[key])
        _apply(changed, patch, args)
        if "--dry-run=server" in args:
            return json.dumps(self.objects[key] if self.dry_run_keeps_lists else changed)
        changed["metadata"]["resourceVersion"] = "2"
        self.objects[key] = changed
        return json.dumps(changed)

    def patches(self) -> list[tuple[str, ...]]:
        """Return the patch calls that were not dry runs."""
        return [c for c in self.calls if c[2] == "patch" and "--dry-run=server" not in c]


def _sync(
    cluster: FakeCluster,
    targets: list[Target],
    tmp_path: Path,
    consumers: list[Any],
    **kw: Any,
) -> list[dict[str, Any]]:
    """Run the sync of the test registry without waits."""
    options: dict[str, Any] = {
        "apply": False,
        "allow_stateful": False,
        "stop_file": tmp_path / "STOP",
    } | kw
    return module.sync(
        targets,
        REGISTRY,
        consumers,
        tmp_path,
        kubectl=cluster,
        sleep=lambda _: None,
        **options,
    )


def test_dry_run_saves_the_object_and_a_patch_that_tests_it(tmp_path: Path) -> None:
    """A run without --apply saves the object and a tested patch, and changes nothing."""
    cluster = FakeCluster([_old("Deployment", "web")])
    results = _sync(
        cluster,
        [Target("ns", "Deployment", "web")],
        tmp_path,
        [_consumer("Deployment", "web")],
    )

    assert results[0]["status"] == "dry run" and results[0]["lists"] == 2
    patch = json.loads((tmp_path / "ns_Deployment_web.patch.json").read_text())
    assert patch[:2] == [
        {"op": "test", "path": "/metadata/uid", "value": "uid-web"},
        {"op": "test", "path": "/metadata/resourceVersion", "value": "1"},
    ]
    assert (tmp_path / "ns_Deployment_web.before.json").exists()
    assert cluster.patches() == []
    assert json.loads((tmp_path / "results.json").read_text()) == results


def test_apply_patches_each_list_and_waits_for_the_rollout(tmp_path: Path) -> None:
    """With --apply, the live lists equal their profiles and the rollout is awaited."""
    cluster = FakeCluster([_old("Deployment", "web")])
    results = _sync(
        cluster,
        [Target("ns", "Deployment", "web")],
        tmp_path,
        [_consumer("Deployment", "web")],
        apply=True,
    )

    assert results[0]["status"] == "ready"
    live = cluster.objects[("ns", "deployment", "web")]
    assert hostname_lists(live) == [frozenset(SVC), frozenset(STEPS)]
    assert (
        "-n",
        "ns",
        "rollout",
        "status",
        "deployment/web",
        "--timeout=900s",
    ) in cluster.calls


def test_stateful_kinds_stay_held_until_allowed(tmp_path: Path) -> None:
    """A StatefulSet patch restarts a database, so it needs --allow-stateful."""
    consumers = [_consumer("StatefulSet", "db")]
    target = [Target("ns", "StatefulSet", "db")]
    cluster = FakeCluster([_old("StatefulSet", "db", updateStrategy={"type": "OnDelete"})])

    held = _sync(cluster, target, tmp_path, consumers, apply=True)
    assert held[0]["status"] == "held" and cluster.patches() == []

    allowed = _sync(cluster, target, tmp_path, consumers, apply=True, allow_stateful=True)
    assert allowed[0]["status"] == "patched"
    assert "OnDelete" in allowed[0]["detail"]
    assert not any(call[2] == "rollout" for call in cluster.calls)


def _pod(lists_from: dict[str, Any], ready: bool) -> dict[str, Any]:
    """Return an instance Pod with the lists of an object's Pod template."""
    pod = copy.deepcopy(lists_from["spec"]["template"]["spec"])
    status = "True" if ready else "False"
    return {
        "metadata": {"name": "db-1"},
        "spec": pod,
        "status": {"conditions": [{"type": "Ready", "status": status}]},
    }


def test_database_cluster_waits_for_ready_instances_with_the_new_lists(tmp_path: Path) -> None:
    """A Cluster is ready when each instance Pod is Ready and holds the new lists."""
    old = _old("Cluster", "db", instances=1)
    new = _workload("Cluster", "db", SVC, ",".join(STEPS))
    cluster = FakeCluster(
        [old], pod_polls=[[_pod(old, True)], [_pod(new, False)], [_pod(new, True)]]
    )
    sleeps: list[float] = []

    results = module.sync(
        [Target("ns", "Cluster", "db")],
        REGISTRY,
        [_consumer("Cluster", "db")],
        tmp_path,
        apply=True,
        allow_stateful=True,
        stop_file=tmp_path / "STOP",
        kubectl=cluster,
        sleep=sleeps.append,
    )

    assert results[0]["status"] == "ready"
    assert results[0]["detail"] == "1/1 instances Ready with the new lists"
    assert sleeps == [module.INSTANCE_POLL_SECONDS] * 2
    pod_reads = [c for c in cluster.calls if c[2:4] == ("get", "pods")]
    assert pod_reads[0][5] == "cnpg.io/cluster=db,cnpg.io/podRole=instance"


def test_database_wait_fails_at_its_deadline(tmp_path: Path) -> None:
    """Instances that never take the new lists fail the run after the wait limit."""
    old = _old("postgresql", "tsdb", numberOfInstances=1)
    cluster = FakeCluster([old], pod_polls=[[_pod(old, True)]] * 2)
    times = iter([0.0, 10.0, module.INSTANCE_WAIT_SECONDS + 1.0])

    results = module.sync(
        [Target("ns", "postgresql", "tsdb")],
        REGISTRY,
        [_consumer("postgresql", "tsdb")],
        tmp_path,
        apply=True,
        allow_stateful=True,
        stop_file=tmp_path / "STOP",
        kubectl=cluster,
        sleep=lambda _: None,
        clock=lambda: next(times),
    )

    assert results[0]["status"] == "failed"
    assert results[0]["detail"].startswith("0/1 instances Ready")


def test_an_absent_object_does_not_stop_the_run(tmp_path: Path) -> None:
    """An object without a live copy is absent, and the next object still syncs."""
    cluster = FakeCluster([_old("Deployment", "web")])
    consumers = [_consumer("Deployment", "gone"), _consumer("Deployment", "web")]
    targets = [Target("ns", "Deployment", "gone"), Target("ns", "Deployment", "web")]

    results = _sync(cluster, targets, tmp_path, consumers, apply=True)

    assert [r["status"] for r in results] == ["absent", "ready"]


def test_the_first_failure_stops_the_run(tmp_path: Path) -> None:
    """A refused patch stops the run before the next object."""
    cluster = FakeCluster([_old("Deployment", "web"), _old("Deployment", "api")])
    cluster.refuse.add("web")
    consumers = [_consumer("Deployment", "web"), _consumer("Deployment", "api")]
    targets = [Target("ns", "Deployment", "web"), Target("ns", "Deployment", "api")]

    results = _sync(cluster, targets, tmp_path, consumers, apply=True)

    assert [r["status"] for r in results] == ["failed"]
    assert "the object has been modified" in results[0]["detail"]
    assert not any(call[4] == "api" for call in cluster.calls)


def test_a_dry_run_reports_each_object_after_a_refusal(tmp_path: Path) -> None:
    """Without --apply nothing changes, so a refused patch does not end the report."""
    cluster = FakeCluster([_old("Deployment", "web"), _old("Deployment", "api")])
    cluster.refuse.add("web")
    consumers = [_consumer("Deployment", "web"), _consumer("Deployment", "api")]
    targets = [Target("ns", "Deployment", "web"), Target("ns", "Deployment", "api")]

    results = _sync(cluster, targets, tmp_path, consumers)

    assert [r["status"] for r in results] == ["failed", "dry run"]


def test_a_dry_run_that_keeps_an_old_list_fails(tmp_path: Path) -> None:
    """The server dry run must leave no list that differs from its profile."""
    cluster = FakeCluster([_old("Deployment", "web")])
    cluster.dry_run_keeps_lists = True

    results = _sync(
        cluster,
        [Target("ns", "Deployment", "web")],
        tmp_path,
        [_consumer("Deployment", "web")],
        apply=True,
    )

    assert results[0]["status"] == "failed" and cluster.patches() == []


def test_the_stop_file_stops_before_the_next_object(tmp_path: Path) -> None:
    """An existing stop file ends the run before any read."""
    (tmp_path / "STOP").touch()
    cluster = FakeCluster([_old("Deployment", "web")])

    results = _sync(
        cluster,
        [Target("ns", "Deployment", "web")],
        tmp_path,
        [_consumer("Deployment", "web")],
    )

    assert results[0]["status"] == "stopped" and cluster.calls == []


def test_current_lists_and_configmap_text_need_no_patch(tmp_path: Path) -> None:
    """Current lists need nothing, and a list in ConfigMap text needs its manifest."""
    current = _workload("Deployment", "web", SVC, ",".join(STEPS))
    configmap = {
        "kind": "ConfigMap",
        "metadata": {
            "namespace": "ns",
            "name": "settings",
            "uid": "u",
            "resourceVersion": "1",
        },
        "data": {"env": "STEP_AVOID_NODES=d.example\n"},
    }
    consumers = [
        _consumer("Deployment", "web"),
        {**_consumer("ConfigMap", "settings"), "profiles": ["steps"]},
    ]
    cluster = FakeCluster([current, configmap])
    targets = [Target("ns", "Deployment", "web"), Target("ns", "ConfigMap", "settings")]

    results = _sync(cluster, targets, tmp_path, consumers, apply=True)

    assert [r["status"] for r in results] == ["current", "manual"]
    assert results[1]["detail"] == "1 lists need its manifest"


def test_a_stricter_list_in_configmap_text_needs_its_manifest(tmp_path: Path) -> None:
    """Name a ConfigMap manual when its text list keeps a host that the registry released.

    On December 26 the runner settings kept a released host in a TOML list, and the sync
    called them current, though only a Helm upgrade can set that list.
    """
    toml = (
        'key = "kubernetes.io/hostname"\n'
        'operator = "NotIn"\n'
        'values = ["d.example", "e.example", "x.example"]\n'
    )
    configmap = {
        "kind": "ConfigMap",
        "metadata": {"namespace": "ns", "name": "runner", "uid": "u", "resourceVersion": "1"},
        "data": {"config.template.toml": toml},
    }
    consumers = [{**_consumer("ConfigMap", "runner"), "profiles": ["steps"]}]
    cluster = FakeCluster([configmap])

    results = _sync(cluster, [Target("ns", "ConfigMap", "runner")], tmp_path, consumers)

    assert [r["status"] for r in results] == ["manual"]
    assert results[0]["detail"] == "1 lists need its manifest"
    assert cluster.patches() == []


def test_drift_targets_name_each_object_once() -> None:
    """Drifted and stricter records of one object give one target, in report order."""
    record = {"kind": "Deployment", "namespace": "ns", "name": "web"}
    report = {
        "drift": [record, {**record, "name": "api"}],
        "stricter": [record, {**record, "kind": "CronJob", "name": "sync"}],
    }

    assert module.drift_targets(report) == [
        Target("ns", "Deployment", "web"),
        Target("ns", "Deployment", "api"),
        Target("ns", "CronJob", "sync"),
    ]


def test_target_text_needs_three_parts() -> None:
    """A target is NAMESPACE/KIND/NAME."""
    assert Target.parse("ns/Deployment/web") == Target("ns", "Deployment", "web")
    with pytest.raises(Exception, match="NAMESPACE/KIND/NAME"):
        Target.parse("ns/web")


def test_main_reads_the_published_volume_and_applies(tmp_path: Path) -> None:
    """With --all and without --published, the run syncs each consumer of the mounted pair."""
    data = json.loads(MANIFEST.read_text())
    profile, hosts = next(
        (name, hosts) for name, hosts in data["profiles"].items() if len(hosts) > 1
    )
    consumers = {
        "consumers": [
            {"kind": "Deployment", "namespace": "ns", "name": "web", "profiles": [profile]}
        ],
        "unchecked": [],
    }
    files = {
        module.REGISTRY_FILE: base64.b64encode(gzip.compress(MANIFEST.read_bytes())).decode(),
        module.CONSUMERS_FILE: base64.b64encode(
            gzip.compress(json.dumps(consumers).encode())
        ).decode(),
    }
    web = _workload("Deployment", "web", hosts[1:], "")
    cluster = FakeCluster([web])

    def run(*args, **kwargs):
        if args[0] == "exec":
            assert args[1] == module.PUBLISHED_READER
            assert kwargs["namespace"] == module.PUBLISHED_NAMESPACE
            assert args[-2:] == (module.REGISTRY_FILE, module.CONSUMERS_FILE)
            return json.dumps(files)
        return cluster(*args)

    out = tmp_path / "out"

    code = module.main(["--out", str(out), "--all", "--apply"], kubectl=run)

    assert code == 0
    assert (out / "published" / module.REGISTRY_FILE).exists()
    assert json.loads((out / "results.json").read_text())[0]["status"] == "ready"
    assert hostname_lists(cluster.objects[("ns", "deployment", "web")]) == [frozenset(hosts)]


def test_export_cannot_drive_live_sync_without_both_receipts(tmp_path):
    """A local export and an interrupted publication are both insufficient."""

    from k8s.nodes.registry_files import FILES, generation

    for name in FILES:
        (tmp_path / name).write_bytes(b"archive")
    (tmp_path / "ihv-cenic").mkdir()
    digest = generation({name: b"archive" for name in FILES})
    (tmp_path / "ihv-cenic" / "published").write_text(digest)
    cluster = FakeCluster([])
    with pytest.raises(SystemExit) as error:
        module.main(
            ["--all", "--out", str(tmp_path / "out"), "--published", str(tmp_path), "--apply"],
            kubectl=cluster,
        )
    assert error.value.code == 2
    assert not cluster.calls
