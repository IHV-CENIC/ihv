"""Archive failed Jobs with their Pods, logs, and events before the cluster removes them."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
import yaml

from k8s.failure_logging import archive_failed_jobs as archive
from k8s.failure_logging.failure_log_upload_settings import FailureLogUploadSettings
from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient

NOW = datetime(2026, 12, 2, 21, 30, tzinfo=timezone.utc)
WINDOW = timedelta(hours=2)
SETTINGS = FailureLogUploadSettings(
    bucket="ihv-cenic",
    prefix="_logs",
    endpoint_url="",
    access_key_id="",
    secret_access_key="",
    region="",
)


def _job(
    name: str,
    failed: str | None,
    *,
    target: str | None = None,
    created: str = "2026-12-02T21:00:00Z",
    indexed: bool = False,
) -> dict[str, Any]:
    conditions = [
        {"type": kind, "status": "True", "lastTransitionTime": time}
        for kind, time in (("FailureTarget", target), ("Failed", failed))
        if time is not None
    ]
    uid = f"uid-{name}"
    spec: dict[str, Any] = {
        "selector": {"matchLabels": {"batch.kubernetes.io/controller-uid": uid}}
    }
    if indexed:
        spec["completionMode"] = "Indexed"
    return {
        "metadata": {
            "name": name,
            "namespace": "ihv-cenic",
            "uid": uid,
            "creationTimestamp": created,
        },
        "spec": spec,
        "status": {"conditions": conditions},
    }


def _pod(job: dict[str, Any]) -> dict[str, Any]:
    """Name the Pod like an indexed Job Pod, so only its UID links it to its Job."""
    name, uid = job["metadata"]["name"], job["metadata"]["uid"]
    return {
        "metadata": {
            "name": f"{name}-0-ab12c",
            "uid": f"pod-{name}",
            "ownerReferences": [{"kind": "Job", "uid": uid, "controller": True}],
        },
        "spec": {"containers": [{"name": "main"}]},
    }


def _event(
    kind: str, name: str, uid: str, created: str = "2026-12-02T21:10:00Z"
) -> dict[str, Any]:
    return {
        "metadata": {"creationTimestamp": created},
        "involvedObject": {"kind": kind, "name": name, "uid": uid},
    }


class _Cluster:
    """Answer the Kubernetes API reads of the sweeper and of the real bundle capture."""

    def __init__(
        self,
        *jobs: dict[str, Any],
        events: list[dict[str, Any]] | None = None,
        started: bool = True,
        pod_gone: bool = False,
    ) -> None:
        self.jobs = {job["metadata"]["name"]: job for job in jobs}
        self.pods = {_pod(job)["metadata"]["name"]: _pod(job) for job in jobs}
        self.events = events or []
        self.started = started
        self.pod_gone = pod_gone
        self.event_reads = 0

    def request(self, path: str, *, query: Mapping[str, str] | None = None, **_: Any) -> Any:
        name = path.rsplit("/", 1)[1]
        if path.endswith("/jobs"):
            return {"metadata": {}, "items": list(self.jobs.values())}
        if path.endswith("/events"):
            self.event_reads += 1
            return {"metadata": {}, "items": self.events}
        if "/jobs/" in path:
            if name not in self.jobs:
                raise KubernetesApiError("GET", path, 404, "not found")
            return self.jobs[name]
        if path.endswith("/pods"):
            assert query is not None
            uid = query["labelSelector"].split("=", 1)[1]
            owned = [
                pod
                for pod in self.pods.values()
                if pod["metadata"]["ownerReferences"][0]["uid"] == uid
            ]
            return {"metadata": {}, "items": owned}
        if path.endswith("/log"):
            if not self.started:
                raise KubernetesApiError("GET", path, 400, "container is waiting to start")
            return "log line\n"
        if self.pod_gone:
            raise KubernetesApiError("GET", path, 404, "not found")
        return self.pods[name]


class _Store:
    """Record S3 writes in order and serve the completion markers that exist."""

    def __init__(self, existing: set[str] | None = None, fail: str | None = None) -> None:
        self.existing = existing or set()
        self.fail = fail
        self.writes: list[tuple[str, dict[str, str]]] = []

    def read_object(self, object_key: str, *, maximum: int) -> bytes | None:
        written = {key for key, _ in self.writes}
        return b"{}" if object_key in self.existing | written else None

    def markers(self) -> list[str]:
        return [key for key, _ in self.writes if key.endswith("/capture-complete.json")]

    def upload_directory(self, directory: Path, prefix: str) -> None:
        if self.fail is not None and self.fail in prefix:
            raise OSError("upload refused")
        files = {path.name: path.read_text() for path in directory.iterdir() if path.is_file()}
        self.writes.append((prefix, files))

    def upload_file(self, path: Path, object_key: str) -> None:
        self.writes.append((object_key, {path.name: path.read_text()}))


def _archive(cluster: object, store: _Store, *jobs: dict[str, Any]) -> int:
    return archive.archive_jobs(
        cast(KubernetesServiceAccountClient, cluster),
        store,
        SETTINGS,
        "ihv-cenic",
        archive.select_jobs(jobs, NOW, WINDOW),
        tail=100,
    )


def test_select_jobs_returns_recent_failures_with_their_latest_failure_state() -> None:
    suspended = _job("suspended", None)
    suspended["status"]["conditions"].append({"type": "Suspended", "status": "True"})
    jobs = [
        _job("fresh", "2026-12-02T21:20:00Z"),
        _job("old", "2026-12-02T18:00:00Z"),
        _job("running", None),
        suspended,
        _job("stopping", None, target="2026-12-02T21:10:00Z"),
        _job("stopped", "2026-12-02T21:25:00Z", target="2026-12-02T21:05:00Z"),
        # Failed is inside the window even though FailureTarget is not.
        _job("slow", "2026-12-02T21:00:00Z", target="2026-12-02T18:00:00Z"),
    ]
    selected = archive.select_jobs(jobs, NOW, WINDOW)
    assert [(job["metadata"]["name"], failed_at.minute) for job, failed_at in selected] == [
        ("fresh", 20),
        ("stopping", 10),
        ("stopped", 25),
        ("slow", 0),
    ]


def test_failed_jobs_reads_every_page_of_the_listing() -> None:
    pages: dict[str, dict[str, Any]] = {
        "": {
            "metadata": {"continue": "next"},
            "items": [_job("first", "2026-12-02T21:20:00Z")],
        },
        "next": {
            "metadata": {},
            "items": [_job("ok", None), _job("last", "2026-12-02T21:25:00Z")],
        },
    }
    queries: list[Mapping[str, str]] = []

    class _Pager:
        def request(self, path: str, *, query: Mapping[str, str]) -> dict[str, Any]:
            assert path == "/apis/batch/v1/namespaces/ihv-cenic/jobs"
            queries.append(query)
            return pages[query.get("continue", "")]

    client = cast(KubernetesServiceAccountClient, _Pager())
    selected = archive.failed_jobs(client, "ihv-cenic", NOW, WINDOW)

    assert [job["metadata"]["name"] for job, _ in selected] == ["first", "last"]
    assert queries == [{"limit": "100"}, {"limit": "100", "continue": "next"}]


def test_related_events_include_the_job_and_its_deleted_pods() -> None:
    events = [
        _event("Job", "sync-1", "uid-sync-1"),
        _event("Pod", "sync-1-ab12c", "pod-gone"),
        _event("Pod", "sync-1-extra-ab12c", "other-pod"),
        _event("Job", "sync-2", "uid-sync-2"),
        # A Pod of an earlier Job with the same name.
        _event("Pod", "sync-1-zz999", "pod-earlier", created="2026-12-02T20:00:00Z"),
    ]
    related = archive.related_events(events, _job("sync-1", None), set())
    assert related == events[:2]


@pytest.mark.parametrize(
    ("job_name", "indexed", "pod_name", "related"),
    [
        ("a" * 57, False, "a" * 57 + "-b2c4d", True),
        ("a" * 58, False, "a" * 58 + "b2c4d", True),
        ("a" * 60, False, "a" * 58 + "b2c4d", True),
        ("seed", True, "seed-3-b2c4d", True),
        ("seed", False, "seed-3-b2c4d", False),
        ("seed", True, "seed-b2c4d", False),
        ("a" * 55, True, "a" * 55 + "-1-b2c4d", True),
        ("a" * 55, True, "a" * 54 + "-12-b2c4d", True),
        ("a" * 55, True, "a" * 55 + "-12b2c4d", False),
        ("a" * 60, True, "a" * 53 + "-123-b2c4d", True),
    ],
)
def test_related_events_follow_generated_pod_names(
    job_name: str, indexed: bool, pod_name: str, related: bool
) -> None:
    """Generated prefixes keep 58 characters, and an Indexed Job keeps its whole index."""
    events = [_event("Pod", pod_name, "pod-gone")]
    job = _job(job_name, None, indexed=indexed)
    assert archive.related_events(events, job, set()) == (events if related else [])


def test_archive_uploads_the_bundle_before_its_completion_marker() -> None:
    job = _job("sync-1", "2026-12-02T21:20:00Z")
    events = [
        _event("Pod", "sync-1-0-ab12c", "pod-sync-1"),
        _event("Job", "other", "uid-other"),
    ]
    store = _Store()

    assert _archive(_Cluster(job, events=events), store, job) == 0

    folder = "_logs/job/ihv-cenic/sync-1/20261202T212000Z"
    assert [key for key, _ in store.writes] == [folder, f"{folder}/capture-complete.json"]
    bundle = store.writes[0][1]
    assert "capture-complete.json" not in bundle
    assert json.loads(bundle["job.json"])["metadata"]["uid"] == "uid-sync-1"
    pods = json.loads(bundle["pods.json"])["items"]
    assert [pod["metadata"]["uid"] for pod in pods] == ["pod-sync-1"]
    assert "log line" in bundle["sync-1-0-ab12c-main-logs.txt"]
    assert json.loads(bundle["events.json"]) == events[:1]
    assert json.loads(store.writes[1][1]["capture-complete.json"]) == {
        "s3_prefix": f"s3://ihv-cenic/{folder}/",
        "status": "resources_captured",
    }


def test_archive_saves_the_stopping_state_and_then_the_failed_state() -> None:
    """A Job whose Pods are slow to stop keeps an early bundle and a final bundle."""
    stopping = _job("sync-1", None, target="2026-12-02T21:10:00Z")
    stopped = _job("sync-1", "2026-12-02T21:25:00Z", target="2026-12-02T21:10:00Z")
    store = _Store()

    assert _archive(_Cluster(stopping), store, stopping) == 0
    assert _archive(_Cluster(stopped), store, stopped) == 0
    assert _archive(_Cluster(stopped), store, stopped) == 0

    assert store.markers() == [
        "_logs/job/ihv-cenic/sync-1/20261202T211000Z/capture-complete.json",
        "_logs/job/ihv-cenic/sync-1/20261202T212500Z/capture-complete.json",
    ]


def test_archive_completes_when_a_pod_is_deleted_during_the_capture() -> None:
    """Kubernetes deletes Pods while it stops a failed Job, and the bundle still completes."""
    job = _job("sync-1", None, target="2026-12-02T21:10:00Z")
    store = _Store()

    assert _archive(_Cluster(job, pod_gone=True), store, job) == 0

    assert "sync-1-0-ab12c-main-logs.txt" not in store.writes[0][1]
    receipt = json.loads(store.writes[1][1]["capture-complete.json"])
    assert receipt["status"] == "resources_captured"


def test_archive_keeps_the_events_of_a_pod_that_never_started() -> None:
    """A Pod stuck before its container starts has no logs, but its events explain it."""
    job = _job("sync-1", "2026-12-02T21:20:00Z")
    events = [_event("Pod", "sync-1-0-ab12c", "pod-sync-1")]
    store = _Store()

    assert _archive(_Cluster(job, events=events, started=False), store, job) == 0

    bundle = store.writes[0][1]
    assert bundle["sync-1-0-ab12c-main-logs.txt"].startswith("ERROR:")
    assert json.loads(bundle["events.json"]) == events


def test_archive_skips_failures_with_a_completion_marker_without_any_api_read() -> None:
    marker = "_logs/job/ihv-cenic/sync-1/20261202T212000Z/capture-complete.json"
    store = _Store(existing={marker})

    # Any Kubernetes read, including the event listing, would fail on this client.
    assert _archive(object(), store, _job("sync-1", "2026-12-02T21:20:00Z")) == 0
    assert store.writes == []


def test_archive_keeps_the_listed_job_when_the_job_is_gone() -> None:
    job = _job("gone", "2026-12-02T21:20:00Z")
    store = _Store()

    assert _archive(_Cluster(), store, job) == 0

    assert json.loads(store.writes[0][1]["job.json"]) == job
    receipt = json.loads(store.writes[1][1]["capture-complete.json"])
    assert receipt["status"] == "resource_missing_outcome_unknown"


def test_one_failed_archive_does_not_stop_the_others() -> None:
    jobs = [_job("first", "2026-12-02T21:20:00Z"), _job("second", "2026-12-02T21:21:00Z")]
    store = _Store(fail="/first/")
    cluster = _Cluster(*jobs)

    assert _archive(cluster, store, *jobs) == 1

    assert cluster.event_reads == 1
    assert [key for key, _ in store.writes] == [
        "_logs/job/ihv-cenic/second/20261202T212100Z",
        "_logs/job/ihv-cenic/second/20261202T212100Z/capture-complete.json",
    ]


def _recent_failed_job(name: str) -> dict[str, Any]:
    """Return a Job that failed five minutes ago, inside the default look-back window."""
    now = datetime.now(timezone.utc)
    stamp = "%Y-%m-%dT%H:%M:%SZ"
    return _job(
        name,
        (now - timedelta(minutes=5)).strftime(stamp),
        created=(now - timedelta(minutes=10)).strftime(stamp),
    )


def _run_main(monkeypatch: pytest.MonkeyPatch, store: _Store, client: Any, *argv: str) -> int:
    """Run main() with test S3 credentials, the fake store, and the fake Kubernetes client."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setattr(archive, "S3Uploader", lambda **_: store)
    monkeypatch.setattr(
        archive,
        "KubernetesServiceAccountClient",
        SimpleNamespace(from_environment=lambda: client),
    )
    return archive.main(list(argv))


@pytest.mark.parametrize(("fail", "code"), [(None, 0), ("/sync-1/", 1)])
def test_main_exits_1_when_an_archive_fails(
    monkeypatch: pytest.MonkeyPatch, fail: str | None, code: int
) -> None:
    """A run with an archive error exits with code 1."""
    store = _Store(fail=fail)
    cluster = _Cluster(_recent_failed_job("sync-1"))

    assert _run_main(monkeypatch, store, cluster, "--namespace", "ihv-cenic") == code
    assert len(store.writes) == (2 if fail is None else 0)


class _Namespaces:
    """Route each API path to the fake cluster of its namespace."""

    def __init__(self, **clusters: _Cluster | None) -> None:
        self.clusters = clusters

    def request(self, path: str, **kwargs: Any) -> Any:
        namespace = path.split("/namespaces/", 1)[1].split("/", 1)[0]
        cluster = self.clusters[namespace.replace("-", "_")]
        if cluster is None:
            raise KubernetesApiError("GET", path, 403, "forbidden")
        return cluster.request(path, **kwargs)


@pytest.mark.parametrize("readable", [True, False])
def test_main_archives_each_namespace_and_continues_past_a_listing_error(
    monkeypatch: pytest.MonkeyPatch, readable: bool
) -> None:
    """A namespace that cannot be listed fails the run but does not stop the other one."""
    store = _Store()
    namespaces = _Namespaces(
        ihv_cenic=_Cluster(_recent_failed_job("sync-1")) if readable else None,
        nrp_thingsboard=_Cluster(_recent_failed_job("snapshot-1")),
    )

    code = _run_main(
        monkeypatch,
        store,
        namespaces,
        "--namespace",
        "ihv-cenic",
        "--namespace",
        "nrp-thingsboard",
    )

    archived = [key.split("/")[2:4] for key in store.markers()]
    assert archived == ([["ihv-cenic", "sync-1"]] if readable else []) + [
        ["nrp-thingsboard", "snapshot-1"]
    ]
    assert code == (0 if readable else 1)


def test_sweeper_manifest_grants_only_reads_and_runs_one_sweep_at_a_time() -> None:
    """The deployed sweeper must not be able to change or delete any Kubernetes object."""
    path = Path(__file__).resolve().parents[2] / "k8s/monitoring/failed-job-archive.yaml"
    documents: dict[str, list[dict[str, Any]]] = {}
    for document in yaml.safe_load_all(path.read_text()):
        documents.setdefault(document["kind"], []).append(document)
    (account_object,) = documents["ServiceAccount"]
    account = account_object["metadata"]["name"]
    (cronjob_object,) = documents["CronJob"]
    (container,) = cronjob_object["spec"]["jobTemplate"]["spec"]["template"]["spec"][
        "containers"
    ]
    command = container["command"]
    swept = [command[i + 1] for i, part in enumerate(command) if part == "--namespace"]
    # The runtime image before the namespace loop keeps only the last --namespace value.
    assert swept == ["ihv-cenic"]
    roles = {role["metadata"]["namespace"]: role for role in documents["Role"]}
    bindings = {
        binding["metadata"]["namespace"]: binding for binding in documents["RoleBinding"]
    }
    # Each namespace grants the one account reads only.
    assert set(roles) == set(bindings) == {"ihv-cenic", "nrp-thingsboard"}
    for namespace in roles:
        rules = roles[namespace]["rules"]
        assert {verb for rule in rules for verb in rule["verbs"]} == {"get", "list"}
        resources = {resource for rule in rules for resource in rule["resources"]}
        assert resources == {"jobs", "pods", "pods/log", "events"}
        assert bindings[namespace]["roleRef"]["name"] == roles[namespace]["metadata"]["name"]
        assert bindings[namespace]["subjects"] == [
            {"kind": "ServiceAccount", "name": account, "namespace": "ihv-cenic"}
        ]
    cronjob = cronjob_object["spec"]
    assert cronjob["concurrencyPolicy"] == "Forbid"
    pod = cronjob["jobTemplate"]["spec"]["template"]["spec"]
    assert pod["serviceAccountName"] == account
    (container,) = pod["containers"]
    assert container["command"][:3] == ["python3", "-m", archive.__name__]
