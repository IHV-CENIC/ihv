"""Tests for the read-only health snapshot of our namespaces."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
from typing import Any

import pytest

from common.io import kubectl
from k8s.dev import health_snapshot as hs
from tests.support.shell_script_test_support import write_executable

NOW = datetime(2026, 12, 24, 4, 0, tzinfo=UTC)
SINCE = NOW - timedelta(hours=24)


def options(folder: Path, **changes: Any) -> hs.Options:
    """Return snapshot options for a test, with the given changes."""

    values: dict[str, Any] = {
        "folder": folder,
        "namespaces": ("ihv-cenic", "nrp-thingsboard"),
        "since": SINCE,
        "now": NOW,
        "url": "https://prometheus.example",
        "via": None,
        "kafka_pod": hs.KAFKA_POD,
    }
    values.update(changes)
    return hs.Options(**values)


def pod(name: str, phase: str = "Running", **status: Any) -> dict[str, Any]:
    """Return a Pod with a phase and extra status fields."""

    return {
        "metadata": {"name": name, "creationTimestamp": "2026-12-24T03:00:00Z"},
        "status": {"phase": phase, **status},
    }


def series(**labels: str) -> dict[str, Any]:
    """Return one vector series with the given labels."""

    return {"metric": labels, "value": [0, "1"]}


def test_alert_findings_name_each_firing_alert_and_skip_info() -> None:
    """Each firing alert of our namespaces or elsewhere is a finding, but info is data."""

    report = {
        "results": {
            "firing": {
                "result": [
                    series(alertname="KubeJobFailed", namespace="ihv-cenic", job_name="j1"),
                    series(alertname="InfoInhibitor", namespace="ihv-cenic", severity="info"),
                    series(
                        alertname="IHVCronJobRunFailed", namespace="ihv-cenic", cronjob="c1"
                    ),
                    series(
                        alertname="KubeStatefulSetUpdateNotRolledOut",
                        namespace="nrp-thingsboard",
                        statefulset="kafka",
                    ),
                ]
            },
            "pending": {
                "result": [series(alertname="KubePodNotReady", namespace="ihv-cenic")]
            },
            "ihv_elsewhere": {"result": [series(alertname="IHVMacWatchdogCheckFailing")]},
        }
    }

    assert hs.alert_findings(report) == [
        "IHVCronJobRunFailed ihv-cenic c1",
        "IHVMacWatchdogCheckFailing",
        "KubeJobFailed ihv-cenic j1",
        "KubeStatefulSetUpdateNotRolledOut nrp-thingsboard kafka",
    ]


def test_pod_findings_report_failed_unknown_and_long_pending_pods() -> None:
    """A failed Pod outside a Job, an Unknown Pod, and a Pod pending 60 min are findings."""

    job_pod = pod("job-pod", "Failed")
    job_pod["metadata"]["ownerReferences"] = [{"kind": "Job", "name": "j"}]
    young = pod("young", "Pending")
    young["metadata"]["creationTimestamp"] = "2026-12-24T03:55:00Z"
    pods = [
        pod("failed", "Failed"),
        job_pod,
        pod("lost", "Unknown"),
        pod("stuck", "Pending"),
        young,
    ]

    assert hs.pod_findings("ihv-cenic", pods, NOW, SINCE) == [
        "ihv-cenic/failed is Failed",
        "ihv-cenic/lost is Unknown",
        "ihv-cenic/stuck is Pending since 2026-12-24T03:00:00Z",
    ]


def test_pod_findings_report_bad_waits_and_recent_restarts() -> None:
    """A container in a bad wait or with a stop since TIME is a finding, not an old stop."""

    statuses: dict[str, Any] = {
        "initContainerStatuses": [
            {"name": "init", "state": {"waiting": {"reason": "ImagePullBackOff"}}}
        ],
        "containerStatuses": [
            {"name": "starting", "state": {"waiting": {"reason": "ContainerCreating"}}},
            {
                "name": "crashing",
                "restartCount": 7,
                "state": {"waiting": {"reason": "CrashLoopBackOff"}},
                "lastState": {
                    "terminated": {
                        "finishedAt": "2026-12-24T01:00:00Z",
                        "reason": "Error",
                        "exitCode": 1,
                    }
                },
            },
            {
                "name": "old",
                "restartCount": 1,
                "state": {"running": {}},
                "lastState": {"terminated": {"finishedAt": "2026-12-20T01:00:00Z"}},
            },
        ],
    }

    assert hs.pod_findings("ns", [pod("p", **statuses)], NOW, SINCE) == [
        "ns/p container init waits: ImagePullBackOff",
        "ns/p container crashing waits: CrashLoopBackOff",
        "ns/p container crashing restarted 7 times, last stop "
        "2026-12-24T01:00:00Z: Error exit 1",
    ]


def test_workload_findings_report_missing_ready_or_updated_replicas() -> None:
    """A workload short of ready or updated replicas is a finding, not a scaled-down one."""

    def workload(
        kind: str, name: str, wanted: int, ready: int, updated: int
    ) -> dict[str, Any]:
        """Return a workload with replica counts."""

        return {
            "kind": kind,
            "metadata": {"name": name},
            "spec": {"replicas": wanted},
            "status": {"readyReplicas": ready, "updatedReplicas": updated},
        }

    workloads = [
        workload("Deployment", "ok", 1, 1, 1),
        workload("Deployment", "down", 0, 0, 0),
        workload("StatefulSet", "kafka", 3, 2, 3),
        workload("Deployment", "rolling", 1, 1, 0),
        {
            "kind": "Deployment",
            "metadata": {"name": "new"},
            "spec": {"replicas": 1},
            "status": {},
        },
    ]

    assert hs.workload_findings("ns", workloads) == [
        "ns/StatefulSet/kafka: ready 2/3, updated 3/3",
        "ns/Deployment/rolling: ready 1/1, updated 0/1",
        "ns/Deployment/new: ready 0/1, updated 0/1",
    ]


def test_cronjob_findings_report_a_last_schedule_without_success() -> None:
    """A CronJob whose last schedule is later than its last success is a finding."""

    def cronjob(name: str, suspend: bool = False, **status: Any) -> dict[str, Any]:
        """Return a CronJob with a status."""

        return {"metadata": {"name": name}, "spec": {"suspend": suspend}, "status": status}

    cronjobs = [
        cronjob(
            "fine",
            lastScheduleTime="2026-12-24T02:00:00Z",
            lastSuccessfulTime="2026-12-24T02:05:00Z",
        ),
        cronjob(
            "failed",
            lastScheduleTime="2026-12-24T02:00:00Z",
            lastSuccessfulTime="2026-12-23T02:05:00Z",
        ),
        cronjob("never", lastScheduleTime="2026-12-24T02:00:00Z"),
        cronjob("held", suspend=True, lastScheduleTime="2026-12-24T02:00:00Z"),
        cronjob("running", lastScheduleTime="2026-12-24T03:59:00Z", active=[{"name": "j"}]),
        cronjob("new"),
    ]

    assert hs.cronjob_findings("ns", cronjobs) == [
        "ns/failed: last schedule 2026-12-24T02:00:00Z, last success 2026-12-23T02:05:00Z",
        "ns/never: last schedule 2026-12-24T02:00:00Z, last success none",
    ]


def test_failed_since_keeps_recent_jobs_with_a_true_failed_condition() -> None:
    """Only a Job made since TIME whose Failed condition is true counts, with its reason."""

    def job(name: str, created: str, status: str) -> dict[str, Any]:
        """Return a Job with one Failed condition."""

        condition = {"type": "Failed", "status": status, "reason": "BackoffLimitExceeded"}
        return {
            "metadata": {"name": name, "creationTimestamp": created},
            "status": {"conditions": [condition]},
        }

    jobs = [
        job("recent", "2026-12-24T01:00:00Z", "True"),
        job("old", "2026-12-22T01:00:00Z", "True"),
        job("cleared", "2026-12-24T01:00:00Z", "False"),
        {
            "metadata": {"name": "ok", "creationTimestamp": "2026-12-24T01:00:00Z"},
            "status": {},
        },
    ]

    found = hs.failed_since(jobs, SINCE)

    assert [item["metadata"]["name"] for item in found] == ["recent"]
    assert hs.failure_reason(found[0]) == "BackoffLimitExceeded"
    assert hs.failure_reason(jobs[3]) == ""


def test_endpoint_finding_reports_no_answer_and_server_errors_only() -> None:
    """No answer and a 5xx status are findings, and a client error such as 404 is not."""

    assert (
        hs.endpoint_finding("https://a/", None, "timed out")
        == "https://a/: no answer: timed out"
    )
    assert hs.endpoint_finding("https://a/", 503, "") == "https://a/: HTTP 503"
    assert hs.endpoint_finding("https://a/", 404, "") is None
    assert hs.endpoint_finding("https://a/", 200, "") is None


def test_database_findings_skip_running_healthy_and_hibernated_clusters() -> None:
    """A Zalando cluster not Running and an awake bad CloudNativePG cluster are findings."""

    zalando = [
        {"metadata": {"name": "map"}, "status": {"PostgresClusterStatus": "Running"}},
        {"metadata": {"name": "tb"}, "status": {"PostgresClusterStatus": "SyncFailed"}},
    ]
    clusters: list[dict[str, Any]] = [
        {"metadata": {"name": "ok"}, "status": {"phase": hs.HEALTHY_CNPG}},
        {"metadata": {"name": "bad"}, "status": {"phase": "Failing over"}},
        {
            "metadata": {"name": "asleep", "annotations": {"cnpg.io/hibernation": "on"}},
            "status": {"phase": "Cluster in hibernation"},
        },
    ]

    assert hs.database_findings("ns", zalando, clusters) == [
        "ns/tb: Zalando SyncFailed",
        "ns/bad: CloudNativePG Failing over",
    ]


def test_default_namespaces_cover_ihv_mcp_and_coder() -> None:
    """The default scope holds IHV and mcp in two namespaces, and coder in its own."""

    assert hs.NAMESPACES == ("ihv-cenic", "nrp-thingsboard", "ihv-cenic-coder")


def test_stopped_coder_gives_no_workload_or_database_finding() -> None:
    """Coder is off on purpose: a 0-replica StatefulSet and a 0-instance database are data."""

    statefulset = {
        "kind": "StatefulSet",
        "metadata": {"name": "coder-postgres"},
        "spec": {"replicas": 0},
        "status": {"replicas": 0, "availableReplicas": 0},
    }
    postgresql = {
        "metadata": {"name": "coder-postgres"},
        "spec": {"numberOfInstances": 0},
        "status": {"PostgresClusterStatus": "Running"},
    }

    assert hs.workload_findings("ihv-cenic-coder", [statefulset]) == []
    assert hs.database_findings("ihv-cenic-coder", [postgresql], []) == []


def test_kafka_script_counts_the_partitions_of_each_flag(tmp_path: Path) -> None:
    """The broker script prints one count per flag, and a missing count is a finding."""

    tool = tmp_path / "kafka-topics.sh"
    write_executable(
        tool,
        "#!/bin/sh\n"
        'case "$*" in\n'
        "  *under-replicated*) printf 'Partition: 0\\nPartition: 1\\n' ;;\n"
        "  *) printf 'Topic: none\\n' ;;\n"
        "esac\n",
    )

    result = subprocess.run(
        ["bash", "-c", hs.KAFKA_SCRIPT],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "KAFKA_BIN": str(tmp_path)},
    )
    counts = hs.kafka_counts(result.stdout)

    assert counts == {
        "under-replicated-partitions": 2,
        "under-min-isr-partitions": 0,
        "unavailable-partitions": 0,
    }
    assert hs.kafka_findings(counts) == ["under-replicated-partitions: 2"]
    assert set(hs.kafka_counts("Defaulted container\nnoise 4\n")) == set(hs.KAFKA_FLAGS)
    assert hs.kafka_findings(hs.kafka_counts("under-min-isr-partitions 0\n")) == [
        "under-replicated-partitions: no count",
        "unavailable-partitions: no count",
    ]


def test_watchdog_findings_report_errors_failed_checks_old_heartbeats_and_gaps() -> None:
    """Each watchdog that failed, is old, or has no row is a finding, not a fresh one."""

    rows: list[dict[str, Any]] = [
        {"watchdog": "fresh", "healthy": True, "ageSeconds": 12.5},
        {"watchdog": "failing", "healthy": False, "failedChecks": ["nextcloud-push"]},
        {"watchdog": "old", "healthy": True, "ageSeconds": 181},
        {"watchdog": "no-age", "healthy": True, "ageSeconds": None},
        {"watchdog": "broken", "error": "HTTPError: HTTP Error 404: Not Found"},
        {"watchdog": "no-flag", "ageSeconds": 5},
    ]
    expected = ["fresh", "failing", "old", "no-age", "broken", "no-flag", "missing"]

    assert hs.watchdog_findings(rows, expected) == [
        "failing: not healthy, failed checks ['nextcloud-push']",
        "old: heartbeat age 181 s",
        "no-age: heartbeat age None s",
        "broken: HTTPError: HTTP Error 404: Not Found",
        "no-flag: not healthy, failed checks None",
        "missing: no row",
    ]
    with pytest.raises(ValueError, match="not a JSON object"):
        hs.watchdog_rows("[1]\n")


@pytest.fixture
def server() -> Iterator[tuple[str, list[dict[str, str]]]]:
    """Serve JSON heartbeats and status codes on a local port, and record request headers."""

    seen: list[dict[str, str]] = []

    class Handler(BaseHTTPRequestHandler):
        """Answer ``/status/CODE`` with that code, and other paths with a heartbeat."""

        def do_GET(self) -> None:
            """Answer one GET."""

            seen.append(dict(self.headers))
            if self.path.startswith("/status/"):
                self.send_response(int(self.path.rsplit("/", 1)[1]))
                self.end_headers()
                return
            watchdog = self.path.rsplit("=", 1)[1]
            if watchdog == "absent":
                self.send_response(404)
                self.end_headers()
                return
            body = {"healthy": True, "failedChecks": [], "observedAt": "t", "ageSeconds": 3.5}
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args: Any) -> None:
            """Keep the test output quiet."""

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}", seen
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_watchdog_program_sends_the_token_and_never_prints_it(
    server: tuple[str, list[dict[str, str]]],
) -> None:
    """The in-Pod program reads the token from its env, sends it, and never prints it."""

    base, seen = server
    token = "glpat-abcdefghijklmnopqrst"

    result = subprocess.run(
        [
            sys.executable,
            "-",
            f"{base}/heartbeat?watchdog_id=",
            "chirpstack-archive",
            "absent",
        ],
        input=hs.WATCHDOG_PROGRAM,
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "SENSOR_INGESTION_TOKEN": token},
    )
    rows = hs.watchdog_rows(result.stdout)

    assert token not in result.stdout + result.stderr
    assert {header["Authorization"] for header in seen} == {f"Bearer {token}"}
    assert rows[0] == {
        "watchdog": "chirpstack-archive",
        "healthy": True,
        "failedChecks": [],
        "observedAt": "t",
        "ageSeconds": 3.5,
    }
    assert rows[1]["watchdog"] == "absent"
    assert rows[1]["error"].startswith("HTTPError: HTTP Error 404")
    assert hs.watchdog_findings(rows, ["chirpstack-archive"]) == [
        "absent: HTTPError: HTTP Error 404: Not Found"
    ]


def test_http_status_gives_the_code_of_errors_and_none_without_an_answer(
    server: tuple[str, list[dict[str, str]]],
) -> None:
    """An HTTP error still gives its status, and a closed port gives no status and an error."""

    base, _ = server
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        closed = probe.getsockname()[1]

    assert hs.http_status(f"{base}/status/204")[0] == 204
    assert hs.http_status(f"{base}/status/503")[0] == 503
    status, seconds, error = hs.http_status(f"http://127.0.0.1:{closed}/", timeout=5)
    assert status is None
    assert seconds >= 0
    assert "refused" in error.lower()


def test_ingress_hosts_read_committed_ingress_objects_outside_tmp_and_archive() -> None:
    """Hosts come from each Ingress of the commit, and tmp and archive files are skipped."""

    files = {
        "k8s/map/ingress.yaml": (
            "kind: Service\nmetadata: {name: map}\n---\n"
            "kind: Ingress\nspec:\n  rules:\n  - host: map.example\n  - host: tiles.example\n"
        ),
        "k8s/cvat/ingress.yml": "kind: Ingress\nspec:\n  rules: [{host: cvat.example}, {}]\n",
    }
    calls: list[list[str]] = []

    def run(args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        """Answer git grep with a file list, no kustomize folder, and git show with a file."""

        calls.append(list(args))
        if "grep" in args:
            listed = ["k8s/map/ingress.yaml", "k8s/cvat/ingress.yml", "tmp/x.yaml"]
            out = "".join(f"HEAD:{path}\n" for path in listed)
            return subprocess.CompletedProcess(args, 0, out, "")
        if "cat-file" in args:
            return subprocess.CompletedProcess(args, 1, "", "")
        path = args[-1].split(":", 1)[1]
        return subprocess.CompletedProcess(args, 0, files[path], "")

    assert hs.ingress_hosts(run, ".", "HEAD") == [
        "cvat.example",
        "map.example",
        "tiles.example",
    ]
    shown = [call[-1] for call in calls if "show" in call]
    assert all("tmp/" not in item for item in shown)


def test_run_section_turns_a_failed_read_into_a_redacted_finding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A kubectl error becomes a finding of its section, with credentials removed."""

    def fail(options: hs.Options, section: hs.Section) -> None:
        """Fail as kubectl would, with a token in the message."""

        raise kubectl.KubectlError(1, ["kubectl"], "", "token glpat-abcdefghijklmnopqrst")

    monkeypatch.setitem(hs.READERS, "pods", fail)

    section = hs.run_section("pods", options(tmp_path))

    assert len(section.findings) == 1
    assert section.findings[0].startswith("read failed: ")
    assert "Incomplete reads: pods" in hs.summary_text([section], options(tmp_path))
    assert "glpat-abcdefghijklmnopqrst" not in section.findings[0]


def test_get_list_reads_one_kind_with_timeouts(monkeypatch: pytest.MonkeyPatch) -> None:
    """A list read names the kind and namespace, with a request and a process limit."""

    calls: list[tuple[tuple[str, ...], dict[str, Any]]] = []

    def run_json(*args: str, **kwargs: Any) -> Any:
        """Record the call and return one item."""

        calls.append((args, kwargs))
        return {"items": [{"metadata": {"name": "a"}}, "not an object"]}

    monkeypatch.setattr(hs.kubectl, "run_json", run_json)

    assert hs.get_list("ihv-cenic", "cronjobs") == [{"metadata": {"name": "a"}}]
    assert calls == [
        (
            ("get", "cronjobs", "-o", "json"),
            {
                "namespace": "ihv-cenic",
                "request_timeout": hs.REQUEST_SECONDS,
                "timeout": hs.PROCESS_SECONDS,
            },
        )
    ]


def test_read_jobs_saves_each_failed_job_with_its_pods_and_redacted_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each failed Job gets a folder with its Job, Pods, and logs, and no log keeps a token."""

    job = {
        "metadata": {"name": "j1", "uid": "u1", "creationTimestamp": "2026-12-24T01:00:00Z"},
        "spec": {
            "template": {
                "spec": {
                    "containers": [{"name": "c", "env": [{"name": "TOKEN", "value": "v"}]}]
                }
            }
        },
        "status": {
            "conditions": [{"type": "Failed", "status": "True", "reason": "DeadlineExceeded"}]
        },
    }
    job_pod = pod(
        "j1-abc",
        "Failed",
        containerStatuses=[{"name": "c", "state": {"terminated": {"exitCode": 1}}}],
    )
    monkeypatch.setattr(hs, "get_list", lambda ns, kind: [job] if ns == "ihv-cenic" else [])
    monkeypatch.setattr(
        hs.job_evidence, "read_pods", lambda ns, uid: [job_pod] if uid == "u1" else []
    )
    monkeypatch.setattr(
        hs.job_evidence,
        "read_log",
        lambda ns, container: "start\nAuthorization: Bearer glpat-abcdefghijklmnopqrst\n",
    )
    section = hs.Section("jobs")

    hs.read_jobs(options(tmp_path), section)

    folder = tmp_path / "jobs" / "ihv-cenic" / "j1"
    assert section.findings == ["ihv-cenic/j1 failed: DeadlineExceeded"]
    assert section.data == {"ihv-cenic": ["j1"], "nrp-thingsboard": []}
    assert sorted(path.name for path in folder.iterdir()) == [
        "j1-abc--c.log",
        "job.json",
        "pods.json",
    ]
    log = (folder / "j1-abc--c.log").read_text()
    assert log.startswith("start\n")
    assert "glpat-abcdefghijklmnopqrst" not in log
    assert '"value": "v"' not in (folder / "job.json").read_text()


def test_save_job_keeps_the_job_when_its_pods_cannot_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed Pod read leaves the Job and an error file, and no Pod file."""

    def refuse(namespace: str, uid: str) -> list[dict[str, Any]]:
        """Fail as kubectl would."""

        raise kubectl.KubectlError(1, ["kubectl"], "", "forbidden")

    monkeypatch.setattr(hs.job_evidence, "read_pods", refuse)

    hs.save_job(tmp_path, "ns", {"metadata": {"name": "j", "uid": "u"}})

    folder = tmp_path / "jobs" / "ns" / "j"
    assert sorted(path.name for path in folder.iterdir()) == ["job.json", "pods-error.txt"]


def test_read_alerts_fills_the_set_with_our_namespaces_and_the_pod(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The firing set reads our namespaces, through the given Pod and Prometheus URL."""

    seen: dict[str, Any] = {}

    def report(query_set: Any, **kwargs: Any) -> dict[str, Any]:
        """Record the set and the options, and return no alerts."""

        seen.update(queries=query_set.queries, **kwargs)
        return {"results": {name: {"result": []} for name in query_set.queries}}

    monkeypatch.setattr(hs.prometheus_query, "query_set_report", report)
    via = hs.prometheus_query.PodTarget("ihv-cenic", "deploy/x", "api")
    section = hs.Section("alerts")

    hs.read_alerts(options(tmp_path, namespaces=("ihv-cenic",), via=via), section)

    assert 'namespace=~"(ihv-cenic)"' in seen["queries"]["firing"]
    assert seen["via"] == via
    assert seen["url"] == "https://prometheus.example"
    assert section.findings == []


def test_exec_sections_read_in_their_pods_and_redact_the_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Kafka and the watchdogs exec in their Pods, and their output is redacted."""

    calls: list[tuple[tuple[str, ...], dict[str, Any]]] = []

    def run(*args: str, **kwargs: Any) -> str:
        """Answer the Kafka script and the watchdog program."""

        calls.append((args, kwargs))
        if "bash" in args:
            return "".join(f"{flag} 0\n" for flag in hs.KAFKA_FLAGS)
        rows = [{"watchdog": name, "healthy": True, "ageSeconds": 5} for name in hs.WATCHDOGS]
        return "".join(json.dumps(row) + "\n" for row in rows)

    monkeypatch.setattr(hs.kubectl, "run", run)
    kafka = hs.Section("kafka")
    watchdogs = hs.Section("watchdogs")

    hs.read_kafka(options(tmp_path, kafka_pod="kafka-1"), kafka)
    hs.read_watchdogs(options(tmp_path), watchdogs)

    assert kafka.findings == []
    assert watchdogs.findings == []
    assert calls[0][0] == ("exec", "kafka-1", "--", "bash", "-c", hs.KAFKA_SCRIPT)
    assert calls[0][1]["namespace"] == "nrp-thingsboard"
    assert calls[0][1]["input_text"] is None
    assert calls[1][0] == (
        "exec",
        "-i",
        "-c",
        "api",
        "deploy/map-sensor-ingestion",
        "--",
        "python3",
        "-",
        hs.WATCHDOG_URL,
        *hs.WATCHDOGS,
    )
    assert calls[1][1]["namespace"] == "ihv-cenic"
    assert calls[1][1]["input_text"] == hs.WATCHDOG_PROGRAM


def test_main_writes_each_section_and_the_summary_and_exits_one_on_findings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each section that runs writes JSON, the summary lists findings, and status is 1."""

    seen: list[hs.Options] = []

    def quiet(opts: hs.Options, section: hs.Section) -> None:
        """Record the options and find nothing."""

        seen.append(opts)

    def finds(opts: hs.Options, section: hs.Section) -> None:
        """Find one thing."""

        section.findings.append("ns/p is Failed")
        section.data["ns"] = {"pods": 1}

    for name in hs.SECTIONS:
        monkeypatch.setitem(hs.READERS, name, quiet)
    monkeypatch.setitem(hs.READERS, "pods", finds)
    out = tmp_path / "snap"

    status = hs.main(["--out", str(out), "--skip", "kafka", "--skip", "endpoints"], now=NOW)

    written = sorted(path.name for path in out.iterdir())
    assert status == 1
    assert "kafka.json" not in written
    assert "endpoints.json" not in written
    assert len(written) == len(hs.SECTIONS) - 2 + 1
    assert json.loads((out / "pods.json").read_text()) == {
        "section": "pods",
        "findings": ["ns/p is Failed"],
        "data": {"ns": {"pods": 1}},
    }
    summary = (out / "summary.md").read_text()
    assert "Skipped sections: endpoints, kafka" in summary
    assert "## pods: 1 findings\n\n- ns/p is Failed\n" in summary
    assert "## alerts: 0 findings\n\nNone.\n" in summary
    assert capsys.readouterr().out == summary
    assert seen[0].namespaces == hs.NAMESPACES
    assert seen[0].since == NOW - hs.SINCE


def test_main_exits_zero_without_findings_and_uses_the_given_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without findings the status is 0, and --namespace and --since reach each section."""

    seen: list[hs.Options] = []
    for name in hs.SECTIONS:
        monkeypatch.setitem(hs.READERS, name, lambda opts, section: seen.append(opts))

    status = hs.main(
        [
            "--out",
            str(tmp_path / "s"),
            "--namespace",
            "ihv-cenic",
            "--since",
            "2026-12-23T00:00:00Z",
        ],
        now=NOW,
    )

    assert status == 0
    assert seen[0].namespaces == ("ihv-cenic",)
    assert seen[0].since == datetime(2026, 12, 23, tzinfo=UTC)


def test_main_refuses_a_folder_that_holds_files(tmp_path: Path) -> None:
    """A folder with files is a usage error, so two snapshots never mix."""

    (tmp_path / "old.txt").write_text("x")

    with pytest.raises(SystemExit) as stopped:
        hs.main(["--out", str(tmp_path)], now=NOW)

    assert stopped.value.code == 2


@pytest.mark.parametrize("failure", ["pods", "log", "absent"])
def test_partial_job_capture_is_visible_and_redacted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Keep the Job even when a nested read fails or the Pods already disappeared."""

    job = {"metadata": {"name": "j", "uid": "uid"}, "status": {}}
    monkeypatch.setattr(hs, "get_list", lambda ns, kind: [job])
    monkeypatch.setattr(hs, "failed_since", lambda jobs, since: jobs)

    def refuse(*args: Any) -> None:
        raise ValueError("password=privatevalue")

    rows = [] if failure == "absent" else [pod("p", containerStatuses=[{"name": "c"}])]
    monkeypatch.setattr(
        hs.job_evidence, "read_pods", refuse if failure == "pods" else lambda ns, uid: rows
    )
    monkeypatch.setattr(hs.job_evidence, "read_log", refuse)
    section = hs.run_section("jobs", options(tmp_path, namespaces=("ns",)))
    assert section.incomplete
    assert len(section.findings) == 2
    assert "privatevalue" not in str(section.findings)
    assert (tmp_path / "jobs/ns/j/job.json").exists()
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert "privatevalue" not in path.read_text()


def test_missing_alert_queries_are_unknown_even_with_an_empty_firing_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A valid empty vector and a missing query have different meanings."""

    report = {"results": {"firing": {"result": []}, "ihv_elsewhere": {"result": None}}}
    monkeypatch.setattr(
        hs.prometheus_query, "query_set_report", lambda *args, **kwargs: report
    )
    section = hs.run_section("alerts", options(tmp_path))
    assert section.incomplete
    assert "pending" in str(section.findings)
    assert "ihv_elsewhere" in str(section.findings)
    assert "firing" not in str(section.findings)


def test_unreachable_endpoint_is_incomplete_and_redacted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A server error has an HTTP status, while a failed read has none."""

    monkeypatch.setattr(hs, "ingress_hosts", lambda *args: ["example.test"])
    monkeypatch.setattr(hs, "http_status", lambda url: (None, 1.0, "password=privatevalue"))
    section = hs.run_section("endpoints", options(tmp_path))
    assert section.incomplete
    assert "privatevalue" not in str(section)


@pytest.mark.parametrize("missing", ["attempt", "sidecar", "init"])
def test_partial_job_inventory_marks_the_snapshot_incomplete(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, missing: str
) -> None:
    """Check all reported attempts and all declared containers, even with a good log."""

    job = {
        "metadata": {"name": "j", "uid": "u"},
        "status": {"failed": 2 if missing == "attempt" else 1},
    }
    row = pod("p", "Failed", containerStatuses=[{"name": "main"}])
    row["spec"] = {"containers": [{"name": "main"}]}
    if missing != "attempt":
        key = "initContainers" if missing == "init" else "containers"
        row["spec"].setdefault(key, []).append({"name": missing})
    monkeypatch.setattr(hs, "get_list", lambda ns, kind: [job])
    monkeypatch.setattr(hs, "failed_since", lambda jobs, since: jobs)
    monkeypatch.setattr(hs.job_evidence, "read_pods", lambda ns, uid: [row])
    monkeypatch.setattr(hs.job_evidence, "read_log", lambda ns, container: "main log")
    settings = options(tmp_path, namespaces=("ns",))
    section = hs.run_section("jobs", settings)
    summary = hs.summary_text([section], settings)
    assert "Incomplete reads: jobs" in summary
    assert ("expected 2" if missing == "attempt" else f"p/{missing}") in summary
    assert (tmp_path / "jobs/ns/j/p--main.log").read_text() == "main log"
