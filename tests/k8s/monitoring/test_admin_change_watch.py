"""Find the changes that NRP cluster admins make to our workloads."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from common.io import prometheus
from k8s.failure_logging import qualify_runtime
from k8s.jobs import reader_pod
from k8s.monitoring import admin_change_watch as watch

OURS = "http://cilogon.org/serverE/users/415358"
ADMIN = "http://cilogon.org/serverA/users/34552731"
RUNNER = "^runner-[a-z0-9]+-project-6066-concurrent-"
NOW = datetime(2026, 12, 29, 5, 45, 5, tzinfo=UTC)


def _item(name: str, writer: str | None = None, **spec: Any) -> dict[str, Any]:
    metadata: dict[str, Any] = {"name": name}
    if writer is not None:
        metadata["annotations"] = {watch.WRITER_ANNOTATION: writer}
    return {"metadata": metadata, "spec": spec}


def _event(
    reason: str, kind: str, name: str, message: str = "", first: str | None = None
) -> dict[str, Any]:
    event = {
        "reason": reason,
        "involvedObject": {"kind": kind, "name": name},
        "message": message,
    }
    if first is not None:
        event["firstTimestamp"] = first
    return event


def test_a_human_writer_that_is_not_ours_is_a_finding() -> None:
    """Controllers, service accounts, our account, and unmarked objects are no finding."""
    items = [
        _item("proxy", ADMIN),
        _item("gateway", OURS),
        _item("rule-engine", "system:serviceaccount:ihv-cenic:deployer"),
        _item("job-pods", "system:kube-controller-manager"),
        _item("unmarked"),
    ]
    assert watch.writer_findings("Deployment", "ihv-cenic", items, [OURS]) == [
        {"check": "writer", "object": "Deployment ihv-cenic/proxy", "detail": ADMIN}
    ]


def test_the_stop_event_of_reader_pod_explains_the_kill_of_its_reader() -> None:
    """A reader that ``k8s.jobs.reader_pod`` stops leaves a ``ReaderStopped`` event.

    On December 28 and 29 the stops of five readers failed the watch for about 1 hour each.
    """
    events = [
        _event("Killing", "Pod", "s3-delete-1228", "Stopping container reader"),
        _event("ReaderStopped", "Pod", "s3-delete-1228", "Stopped by k8s.jobs.reader_pod"),
        _event("Killing", "Pod", "chunk002-track", "Stopping container reader"),
    ]
    assert watch.kill_findings("ihv-cenic", events, [], NOW) == [
        {
            "check": "kill",
            "object": "Pod ihv-cenic/chunk002-track",
            "detail": "Stopping container reader",
        }
    ]
    assert reader_pod.STOP_REASON in watch.POD_CAUSES


def test_a_pod_kill_needs_a_cause_in_the_events_of_its_namespace() -> None:
    """Controller deletes, evictions, probe failures, and our runner Pods explain a kill."""
    events = [
        _event("SuccessfulDelete", "ReplicaSet", "web-5f4", "Deleted pod: web-5f4-abcde"),
        _event(
            "SuccessfulDelete", "StatefulSet", "kafka", "delete Pod kafka-0 in StatefulSet"
        ),
        _event("SuccessfulDelete", "CronJob", "sync", "Deleted job sync-29965400"),
        _event("Evicted", "Pod", "cache-xyz12", "The node was low on resource: memory."),
        _event("TaintManagerEviction", "Pod", "api-qwe12", "Marking for deletion Pod"),
        *(
            _event("Killing", "Pod", pod, "Stopping container main")
            for pod in (
                "web-5f4-abcde",
                "kafka-0",
                "sync-29965400-k2x9p",
                "cache-xyz12",
                "api-qwe12",
                "runner-qbbmo3vsr-project-6066-concurrent-0-6llng84k",
                "proxy-7d9-zzzzz",
            )
        ),
        _event(
            "Killing", "Pod", "db-0", "Container db failed liveness probe, will be restarted"
        ),
        _event("Killing", "Pod", "proxy-7d9-zzzzz", "Stopping container nginx"),
    ]
    assert watch.kill_findings("ihv-cenic", events, [RUNNER], NOW) == [
        {
            "check": "kill",
            "object": "Pod ihv-cenic/proxy-7d9-zzzzz",
            "detail": "Stopping container main",
        }
    ]


def test_a_kill_is_judged_only_while_its_cause_is_still_listed() -> None:
    """Judge a kill while its first event is under 45 minutes old, before its cause expires.

    Events expire after about 1 hour. On December 29 a rollout deleted two ThingsBoard Pods at
    about 04:45 UTC. The run of 05:45 UTC no longer listed the delete events, which came a few
    seconds before the kills, and it failed on both kills.
    """
    events = [
        _event(
            "Killing",
            "Pod",
            "gateway-7dc-sr6rn",
            "Stopping container gateway",
            first="2026-12-29T04:45:06Z",
        ),
        _event(
            "Killing",
            "Pod",
            "coap-578-bkkkc",
            "Stopping container coap",
            first="2026-12-29T05:00:06Z",
        ),
        _event("Killing", "Pod", "proxy-7d9-zzzzz", "Stopping container nginx"),
    ]
    assert [
        finding["object"]
        for finding in watch.kill_findings("nrp-thingsboard", events, [], NOW)
    ] == [
        "Pod nrp-thingsboard/coap-578-bkkkc",
        "Pod nrp-thingsboard/proxy-7d9-zzzzz",
    ]


DRAIN_NOW = datetime(2026, 12, 30, 6, 0, 20, tzinfo=UTC)


def _kill(pod: str, node: str, first: str, field: str = "source") -> dict[str, Any]:
    event = _event("Killing", "Pod", pod, "Stopping container main", first=first)
    event.update({"source": {"host": node}} if field == "source" else {field: node})
    return event


def _finding(pod: str, node: str | None = None, first: str | None = None) -> dict[str, str]:
    finding = {"check": "kill", "object": f"Pod ihv-cenic/{pod}", "detail": "x"}
    finding.update({"node": node} if node else {})
    finding.update({"first": first} if first else {})
    return finding


def test_a_kill_finding_keeps_the_node_and_time_of_its_event() -> None:
    """Keep the node and the first time of a kill when its event has them, for the drain check.

    The kubelet names its node in ``source.host``, and newer events also in
    ``reportingInstance``.
    """
    events = [
        _kill("webhooks-56h67", "igrok-la.cenic.net", "2026-12-30T05:42:20Z"),
        _kill(
            "runner-57xnp", "igrok-la.cenic.net", "2026-12-30T05:42:19Z", "reportingInstance"
        ),
        _event("Killing", "Pod", "web-1", "Stopping container main"),
    ]
    assert watch.kill_findings("ihv-cenic", events, [], DRAIN_NOW) == [
        {
            "check": "kill",
            "object": "Pod ihv-cenic/webhooks-56h67",
            "detail": "Stopping container main",
            "node": "igrok-la.cenic.net",
            "first": "2026-12-30T05:42:20+00:00",
        },
        {
            "check": "kill",
            "object": "Pod ihv-cenic/runner-57xnp",
            "detail": "Stopping container main",
            "node": "igrok-la.cenic.net",
            "first": "2026-12-30T05:42:19+00:00",
        },
        {
            "check": "kill",
            "object": "Pod ihv-cenic/web-1",
            "detail": "Stopping container main",
        },
    ]


def test_a_kill_on_a_node_cordoned_near_its_time_is_a_drain() -> None:
    """Take out a kill whose node was cordoned near its time, and defer a new kill.

    On December 30 the reboot drain of igrok-la.cenic.net stopped two of our Pods at 05:42:19
    UTC, and the first sample that showed the cordon was at 05:42:30 UTC. A cordon 10 minutes
    before a kill is no drain of it, and a kill under 3 minutes old can still get its cordon.
    """
    calls: list[tuple[list[str], datetime, datetime]] = []

    def read_cordons(
        nodes: Sequence[str], start: datetime, end: datetime
    ) -> dict[str, list[datetime]]:
        calls.append((list(nodes), start, end))
        return {
            "igrok-la.cenic.net": [datetime(2026, 12, 30, 5, 42, 30, tzinfo=UTC)],
            "busy.example.edu": [datetime(2026, 12, 30, 5, 30, tzinfo=UTC)],
        }

    writer = {"check": "writer", "object": "Deployment ihv-cenic/proxy", "detail": ADMIN}
    drained = _finding("webhooks-56h67", "igrok-la.cenic.net", "2026-12-30T05:42:19+00:00")
    early = _finding("cache-0", "busy.example.edu", "2026-12-30T05:40:00+00:00")
    new = _finding("api-1", "quiet.example.edu", "2026-12-30T05:59:00+00:00")
    unknown = _finding("web-1")
    kept, out, deferred = watch.split_drains(
        [writer, drained, early, new, unknown], read_cordons, DRAIN_NOW
    )
    assert (kept, out, deferred) == ([writer, early, unknown], [drained], [new])
    assert calls == [
        (
            ["busy.example.edu", "igrok-la.cenic.net", "quiet.example.edu"],
            datetime(2026, 12, 30, 5, 38, tzinfo=UTC),
            DRAIN_NOW,
        )
    ]


def test_split_drains_reads_no_cordons_without_a_timed_kill() -> None:
    """Send no Prometheus query when no kill names its node and time."""

    def read_cordons(
        nodes: Sequence[str], start: datetime, end: datetime
    ) -> dict[str, list[datetime]]:
        raise AssertionError("no read expected")

    findings = [
        _finding("web-1"),
        {"check": "workload", "object": "CronJob a/b", "detail": "gone"},
    ]
    assert watch.split_drains(findings, read_cordons, DRAIN_NOW) == (findings, [], [])


def test_a_run_lists_drained_kills_and_keeps_kills_open_when_cordons_fail() -> None:
    """A drained kill leaves the open findings, and a failed cordon read keeps it open."""

    def list_items(kind: str, namespace: str) -> list[dict[str, Any]]:
        if (kind, namespace) == ("Event", "ihv-cenic"):
            return [_kill("webhooks-56h67", "igrok-la.cenic.net", "2026-12-30T05:42:19Z")]
        return []

    def cordoned(
        nodes: Sequence[str], start: datetime, end: datetime
    ) -> dict[str, list[datetime]]:
        return {"igrok-la.cenic.net": [datetime(2026, 12, 30, 5, 42, 30, tzinfo=UTC)]}

    def failing(
        nodes: Sequence[str], start: datetime, end: datetime
    ) -> dict[str, list[datetime]]:
        raise OSError("timed out")

    config = {"allowed_writers": [OURS], "pod_patterns": [], "acknowledged": []}
    result = watch.check(config, [], list_items, DRAIN_NOW, cordoned)
    assert result["open"] == [] and result["errors"] == [] and result["deferred"] == []
    assert [finding["object"] for finding in result["drained"]] == [
        "Pod ihv-cenic/webhooks-56h67"
    ]
    result = watch.check(config, [], list_items, DRAIN_NOW, failing)
    assert [finding["object"] for finding in result["open"]] == [
        "Pod ihv-cenic/webhooks-56h67"
    ]
    assert result["errors"] == ["node cordons: OSError: timed out"]
    assert result["drained"] == []


def test_the_cordon_reader_sends_one_escaped_range_query_and_keeps_cordoned_samples(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Escape each hostname for PromQL, read the matrix, and keep only samples above 0."""
    sent: list[tuple[str, list[tuple[str, str]]]] = []
    start = datetime(2026, 12, 30, 5, 40, tzinfo=UTC)
    end = datetime(2026, 12, 30, 5, 45, tzinfo=UTC)
    cordon = datetime(2026, 12, 30, 5, 43, tzinfo=UTC)

    def get_answer(url: str, parameters: list[tuple[str, str]], **_: Any) -> object:
        sent.append((url, list(parameters)))
        return {
            "status": "success",
            "data": {
                "resultType": "matrix",
                "result": [
                    {
                        "metric": {"node": "igrok-la.cenic.net"},
                        "values": [[start.timestamp(), "0"], [cordon.timestamp(), "1"]],
                    }
                ],
            },
        }

    monkeypatch.setattr(prometheus, "get_answer", get_answer)
    read = watch.prometheus_cordons()
    assert read(["igrok-la.cenic.net", "k8s-gen4-05"], start, end) == {
        "igrok-la.cenic.net": [cordon]
    }
    assert sent == [
        (
            watch.PROMETHEUS_QUERY_RANGE_URL,
            [
                (
                    "query",
                    r"max by (node) (kube_node_spec_unschedulable"
                    r'{node=~"igrok\\-la\\.cenic\\.net|k8s\\-gen4\\-05"})',
                ),
                ("start", f"{start.timestamp():.3f}"),
                ("end", f"{end.timestamp():.3f}"),
                ("step", "30"),
            ],
        )
    ]
    monkeypatch.setattr(
        prometheus,
        "get_answer",
        lambda *_, **__: {"status": "success", "data": {"resultType": "vector", "result": []}},
    )
    with pytest.raises(ValueError, match="matrix"):
        read(["igrok-la.cenic.net"], start, end)


def test_a_maintained_workload_that_is_gone_smaller_or_suspended_is_a_finding() -> None:
    """A Kubernetes default stands in for a missing replicas or suspend value."""
    expected = [
        {"kind": "Deployment", "namespace": "ihv-cenic", "name": "proxy", "replicas": 1},
        {"kind": "Deployment", "namespace": "ihv-cenic", "name": "audit", "replicas": 2},
        {
            "kind": "StatefulSet",
            "namespace": "nrp-thingsboard",
            "name": "kafka",
            "replicas": 3,
        },
        {"kind": "CronJob", "namespace": "ihv-cenic", "name": "backup", "suspend": False},
        {"kind": "CronJob", "namespace": "ihv-cenic", "name": "held", "suspend": True},
        {"kind": "CronJob", "namespace": "ihv-cenic", "name": "nightly", "suspend": False},
    ]
    live = {
        ("Deployment", "ihv-cenic", "proxy"): _item("proxy"),
        ("Deployment", "ihv-cenic", "audit"): _item("audit", replicas=1),
        ("StatefulSet", "nrp-thingsboard", "kafka"): _item("kafka", replicas=4),
        ("CronJob", "ihv-cenic", "backup"): _item("backup", suspend=True),
        ("CronJob", "ihv-cenic", "held"): _item("held", suspend=True),
    }
    assert watch.workload_findings(expected, live) == [
        {
            "check": "workload",
            "object": "Deployment ihv-cenic/audit",
            "detail": "replicas 1 below 2",
        },
        {
            "check": "workload",
            "object": "CronJob ihv-cenic/backup",
            "detail": "suspend True instead of False",
        },
        {"check": "workload", "object": "CronJob ihv-cenic/nightly", "detail": "gone"},
    ]


def test_an_acknowledgement_covers_its_own_finding_until_its_review_date() -> None:
    """A different detail stays open, and an expired acknowledgement covers nothing."""
    finding = {"check": "writer", "object": "Deployment ihv-cenic/proxy", "detail": ADMIN}
    other = finding | {"detail": "http://cilogon.org/serverA/users/1"}
    old = {"check": "workload", "object": "CronJob ihv-cenic/x", "detail": "gone"}
    acknowledged = [
        finding | {"reason": "The November 20 nginx patch.", "review": "2026-12-31"},
        old | {"reason": "Retired.", "review": "2026-12-01"},
    ]
    result = watch.settle([finding, other, old], acknowledged, date(2026, 12, 22))
    assert result["acknowledged"] == [finding]
    assert result["open"] == [other, old]
    assert [entry["object"] for entry in result["expired"]] == ["CronJob ihv-cenic/x"]


def test_a_run_reads_each_kind_once_per_namespace_and_reports_failed_reads() -> None:
    """A failed list is an error, and the workloads of its kind and namespace stay unjudged."""
    reads: list[tuple[str, str]] = []

    def list_items(kind: str, namespace: str) -> list[dict[str, Any]]:
        reads.append((kind, namespace))
        if (kind, namespace) == ("CronJob", "nrp-thingsboard"):
            raise OSError("timed out")
        if (kind, namespace) == ("Deployment", "ihv-cenic"):
            return [_item("proxy", ADMIN)]
        return []

    workloads = [
        {"kind": "Deployment", "namespace": "ihv-cenic", "name": "proxy", "replicas": 1},
        {
            "kind": "CronJob",
            "namespace": "nrp-thingsboard",
            "name": "backup",
            "suspend": False,
        },
    ]
    config = {"allowed_writers": [OURS], "pod_patterns": [], "acknowledged": []}
    result = watch.check(config, workloads, list_items, datetime(2026, 12, 22, tzinfo=UTC))
    assert sorted(reads) == sorted(
        (kind, namespace)
        for kind in ("CronJob", "DaemonSet", "Deployment", "Event", "Job", "StatefulSet")
        for namespace in watch.NAMESPACES
    )
    assert result["open"] == [
        {"check": "writer", "object": "Deployment ihv-cenic/proxy", "detail": ADMIN}
    ]
    assert result["errors"] == ["CronJob nrp-thingsboard: OSError: timed out"]
    assert result["checked"] == {"writer": 1, "kill": 0, "workload": 2}


class FakeClient:
    """Return list pages in turn and record each request."""

    def __init__(self, pages: list[dict[str, Any]]) -> None:
        """Keep the pages that the requests return."""
        self.pages = pages
        self.requests: list[tuple[str, dict[str, str], str | None]] = []

    def request(
        self, path: str, *, query: dict[str, str], accept_header: str | None
    ) -> dict[str, Any]:
        """Return the next page."""
        self.requests.append((path, dict(query), accept_header))
        return self.pages.pop(0)


def test_the_api_lister_follows_each_page_and_reads_job_metadata_only() -> None:
    """A Job list asks for metadata, and a continue token reads the next page."""
    client = FakeClient(
        [
            {"items": [_item("a")], "metadata": {"continue": "next"}},
            {"items": [_item("b")], "metadata": {}},
            {"items": [_item("web")], "metadata": {}},
        ]
    )
    list_items = watch.api_lister(client)
    assert [item["metadata"]["name"] for item in list_items("Job", "ihv-cenic")] == ["a", "b"]
    assert list_items("Deployment", "nrp-thingsboard")[0]["metadata"]["name"] == "web"
    assert client.requests == [
        ("/apis/batch/v1/namespaces/ihv-cenic/jobs", {"limit": "250"}, watch.METADATA_ACCEPT),
        (
            "/apis/batch/v1/namespaces/ihv-cenic/jobs",
            {"limit": "250", "continue": "next"},
            watch.METADATA_ACCEPT,
        ),
        ("/apis/apps/v1/namespaces/nrp-thingsboard/deployments", {"limit": "250"}, None),
    ]


def test_the_api_lister_reads_an_empty_list_with_null_items() -> None:
    """The API answers a kind with no objects, such as DaemonSets, with null items."""
    client = FakeClient([{"items": None, "metadata": {}}, {"items": None, "metadata": None}])
    list_items = watch.api_lister(client)
    assert list_items("DaemonSet", "ihv-cenic") == []
    assert list_items("Job", "nrp-thingsboard") == []


def test_the_expected_workloads_come_from_the_registry_targets(tmp_path: Path) -> None:
    """Other namespaces, other kinds, and files without objects give no workload."""
    (tmp_path / "k8s/config").mkdir(parents=True)
    (tmp_path / "k8s/config/cluster-node-exclusions.json").write_text("{}")
    (tmp_path / "app.yaml").write_text(
        "kind: Deployment\nmetadata: {name: web, namespace: ihv-cenic}\nspec: {replicas: 2}\n"
        "---\nkind: CronJob\nmetadata: {name: backup, namespace: nrp-thingsboard}\nspec: {}\n"
        "---\nkind: Deployment\nmetadata: {name: other, namespace: elsewhere}\nspec: {}\n"
        "---\nkind: Service\nmetadata: {name: web, namespace: ihv-cenic}\n"
    )
    (tmp_path / "values.yaml").write_text("server:\n  replicas: 3\n")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            "k8s.nodes.cluster_node_exclusions.load_manifest",
            lambda path: {"targets": ["app.yaml", "values.yaml"]},
        )
        found = watch.expected_workloads(tmp_path)
    assert found == [
        {
            "kind": "CronJob",
            "namespace": "nrp-thingsboard",
            "name": "backup",
            "suspend": False,
        },
        {"kind": "Deployment", "namespace": "ihv-cenic", "name": "web", "replicas": 2},
    ]


def test_the_workloads_block_holds_one_json_line_per_workload() -> None:
    """The rest of the manifest stays as it is, and the block parses as JSON."""
    text = "data:\n  config.json: |\n    {}\n  workloads.json: |\n    []\n---\nkind: CronJob\n"
    workloads = [
        {"kind": "CronJob", "namespace": "ihv-cenic", "name": "a", "suspend": False},
        {"kind": "Deployment", "namespace": "ihv-cenic", "name": "b", "replicas": 1},
    ]
    rendered = watch.render_workloads(text, workloads)
    assert rendered.startswith("data:\n  config.json: |\n    {}\n  workloads.json: |\n    [\n")
    assert rendered.endswith("    ]\n---\nkind: CronJob\n")
    block = rendered.split("workloads.json: |\n")[1].split("---")[0]
    assert json.loads(block) == workloads
    assert watch.render_workloads(rendered, workloads) == rendered
    with pytest.raises(ValueError, match="no workloads.json block"):
        watch.render_workloads("data: {}\n", workloads)


def test_the_check_command_exits_1_on_an_open_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command prints the JSON result, so the failed Job log names each finding."""
    (tmp_path / "config.json").write_text(json.dumps({"allowed_writers": [OURS]}))
    (tmp_path / "workloads.json").write_text("[]")

    def list_items(kind: str, namespace: str) -> list[dict[str, Any]]:
        return [_item("proxy", ADMIN)] if (kind, namespace) == ("Job", "ihv-cenic") else []

    argv = [
        "check",
        "--config",
        str(tmp_path / "config.json"),
        "--workloads",
        str(tmp_path / "workloads.json"),
    ]
    assert watch.main(argv, list_items) == 1
    printed = json.loads(capsys.readouterr().out)
    assert printed["open"] == [
        {"check": "writer", "object": "Job ihv-cenic/proxy", "detail": ADMIN}
    ]
    assert watch.main(argv, lambda kind, namespace: []) == 0


def test_the_manifest_lists_the_workloads_of_the_registry_targets() -> None:
    """Keep the workloads block of the watch manifest equal to the registry targets.

    ``make cluster-nodes-sync`` writes the block after each registry change.
    """
    assert watch.main(["workloads", "--check"]) == 0


def test_the_manifest_config_parses_and_each_acknowledgement_has_a_reason() -> None:
    """Give each acknowledgement of the manifest config a reason and an ISO review date."""
    config = _manifest_config()
    for entry in config["acknowledged"]:
        assert entry["reason"], entry
        date.fromisoformat(entry["review"])
        assert {"check", "object", "detail"} <= set(entry), entry


def test_the_manifest_patterns_explain_the_hibernation_of_the_south_east_mirror() -> None:
    """Keep the refresh hibernation of South-East quiet, and each other database kill open.

    On December 28 the refresh of 04:40 UTC failed four watch runs with the South-East Pod.
    """
    patterns = [entry["pattern"] for entry in _manifest_config()["pod_patterns"]]
    events = [
        _event("Killing", "Pod", pod, "Stopping container postgres")
        for pod in (
            "thingsboard-postgres-south-east-1",
            "thingsboard-postgres-east-1",
            "thingsboard-postgres-pacific-1",
            "thingsboard-timescaledb-0",
        )
    ]
    found = watch.kill_findings("nrp-thingsboard", events, patterns, NOW)
    assert [finding["object"] for finding in found] == [
        "Pod nrp-thingsboard/thingsboard-postgres-east-1",
        "Pod nrp-thingsboard/thingsboard-postgres-pacific-1",
        "Pod nrp-thingsboard/thingsboard-timescaledb-0",
    ]


def test_the_manifest_patterns_explain_the_probe_pods_of_the_runtime_check() -> None:
    """Keep the probe Pods that the runtime check deletes quiet, and other Pod kills open.

    On December 29 the probes of 19:56 UTC failed the watch runs of 20:00, 20:15, and 20:30.
    """
    patterns = [entry["pattern"] for entry in _manifest_config()["pod_patterns"]]
    stamp = datetime(2026, 12, 29, 19, 56, 40, tzinfo=UTC).strftime(qualify_runtime.STAMP)
    pods = [f"runtime-probe-{name}-{stamp}" for name in qualify_runtime.SENDERS]
    events = [
        _event("Killing", "Pod", pod, "Stopping container copy")
        for pod in (*pods, "runtime-probe-other-1229195640", "ihv-runtime-probe-python-1")
    ]
    found = watch.kill_findings("ihv-cenic", events, patterns, NOW)
    assert [finding["object"] for finding in found] == [
        "Pod ihv-cenic/runtime-probe-other-1229195640",
        "Pod ihv-cenic/ihv-runtime-probe-python-1",
    ]


def _manifest_config() -> dict[str, Any]:
    """Return the parsed ``config.json`` of the watch ConfigMap."""
    for document in yaml.safe_load_all(watch.MANIFEST.read_text()):
        if document and document["kind"] == "ConfigMap":
            return json.loads(document["data"]["config.json"])
    raise AssertionError("no ConfigMap in the watch manifest")
