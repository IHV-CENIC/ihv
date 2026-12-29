"""Only a confirmed denial of the same operation can suppress a request."""

import json
import subprocess

import pytest

from common.io import cluster_access as access


class Server:
    """Serve local configuration, an authenticated identity and self reviews."""

    def __init__(self):
        self.name = "initial"
        self.server = "https://fixture.invalid"
        self.user = "private-principal"
        self.calls = []
        self.reviews = []
        self.answer = {"allowed": False}
        self.failure = ""

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)
        if "config" in cmd:
            data = {
                "current-context": self.name,
                "contexts": [{"context": {"user": "alias", "cluster": "nrp"}}],
                "clusters": [{"cluster": {"server": self.server}}],
            }
        elif "whoami" in cmd:
            data = {"status": {"userInfo": {"username": self.user, "groups": ["tenant"]}}}
        elif access.REVIEW_URL in cmd:
            self.reviews.append(json.loads(kwargs["input"])["spec"]["resourceAttributes"])
            data = {"status": self.answer}
        else:
            return subprocess.CompletedProcess(
                cmd, int(bool(self.failure)), "actual", self.failure
            )
        return subprocess.CompletedProcess(cmd, 0, json.dumps(data), "")


@pytest.fixture()
def cluster(tmp_path, monkeypatch):
    server = Server()
    monkeypatch.setattr(access.subprocess, "run", server)
    monkeypatch.setenv("NRP_ACCESS_CACHE", str(tmp_path))
    return server


def test_denial_scope_expiry_and_refresh(cluster, tmp_path, monkeypatch):
    """Reuse a denial across processes until the user refreshes it or it expires."""

    now = [1000]
    monkeypatch.setattr(access.time, "time", lambda: now[0])
    key = access.AccessRequest("get", "pods", "tenant-a", name="worker", subresource="log")
    for _ in range(2):
        assert access.ClusterAccess().check(key) == "denied"
    assert len(cluster.reviews) == 1
    assert "private-principal" not in str(list(tmp_path.rglob("*")))
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert path.stat().st_mode & 0o077 == 0
            assert b"private-principal" not in path.read_bytes()
    cluster.answer = {"allowed": True}
    assert access.ClusterAccess().check(key, refresh=True) == "allowed"
    now[0] += 1000
    cluster.answer = {"allowed": False}
    assert access.ClusterAccess().check(key) == "denied"
    now[0] += 1000
    cluster.answer = {"allowed": True}
    assert access.ClusterAccess().check(key) == "allowed"
    assert len(cluster.reviews) == 4


def test_operation_and_identity_boundaries(cluster):
    """Keep decisions separate for each caller, server and request."""

    key = access.AccessRequest("get", "pods", "a", name="p", subresource="log")
    assert access.ClusterAccess().check(key) == "denied"
    cluster.answer = {"allowed": True}
    for req in (
        access.AccessRequest("get", "pods", "b", name="p", subresource="log"),
        access.AccessRequest("get", "pods", "a", name="q", subresource="log"),
        access.AccessRequest("get", "pods", "a", name="p"),
        access.AccessRequest("create", "pods", "a", name="p", subresource="exec"),
        access.AccessRequest("get", "pods", "a", name="p", group="other", subresource="log"),
    ):
        assert access.ClusterAccess().check(req) == "allowed"
    cluster.user = "second"
    assert access.ClusterAccess().check(key) == "allowed"
    cluster.user = "private-principal"
    cluster.server = "https://other.invalid"
    assert access.ClusterAccess().check(key) == "allowed"
    assert len(cluster.reviews) == 8


@pytest.mark.parametrize(
    "answer",
    [
        {},
        {"evaluationError": "unavailable", "allowed": False},
        {"allowed": "no"},
        {"conditionalDecision": {}, "allowed": False},
    ],
)
def test_uncertainty_is_not_denial(cluster, answer):
    """Do not persist an ambiguous review as a denial."""

    cluster.answer = answer
    key = access.AccessRequest("list", "jobs", "ns", group="batch")
    assert access.ClusterAccess().check(key) == "unknown"
    cluster.answer = {"allowed": True}
    assert access.ClusterAccess().check(key) == "allowed"


def test_pinned_context_and_actual_denial(cluster):
    """Pin the original context and learn a refusal that supersedes an allowance."""

    cluster.answer = {"allowed": True}
    client = access.ClusterAccess()
    cluster.name = "other"
    cluster.failure = (
        'Error from server (Forbidden): pods "x" is forbidden: '
        'User "u" cannot get resource "pods/log" in API group "" in the namespace "ns"'
    )
    args = ("logs", "x", "-c", "main")
    first = client.run(args, "ns", None, 20, 60)
    assert first.returncode and cluster.calls[-1][1:3] == ["--context", "initial"]
    assert cluster.reviews == [
        vars(access.AccessRequest("get", "pods", "ns", name="x")),
        {
            "namespace": "ns",
            "verb": "get",
            "group": "",
            "resource": "pods",
            "name": "x",
            "subresource": "log",
        },
    ]
    assert client.run(args, "ns", None, 20, 60).returncode
    assert sum("logs" in c for c in cluster.calls) == 1


@pytest.mark.parametrize(
    "error",
    [
        "Unauthorized",
        "request timed out",
        "Error from server (Forbidden): admission webhook denied the request",
        "Error from server (Forbidden): exceeded quota",
    ],
)
def test_operational_errors_do_not_poison_policy(cluster, error):
    """Retry a permitted operation after a failure unrelated to access."""

    cluster.answer = {"allowed": True}
    client = access.ClusterAccess()
    cluster.failure = error
    assert client.run(("get", "pods"), "ns", None, 20, 60).returncode
    cluster.failure = ""
    assert not client.run(("get", "pods"), "ns", None, 20, 60).returncode


def test_reader_and_job_permissions(cluster):
    """Check dependent reads and use the exact subresource or deletion target."""

    req = access.AccessRequest
    ns = "tenant"
    parse = access.access_request
    assert parse(["exec", "-i", "reader", "-c", "reader", "--", "sh"], ns, None) == [
        req("get", "pods", ns, name="reader"),
        req("create", "pods", ns, name="reader", subresource="exec"),
    ]
    assert parse(["delete", "--raw", "/api/v1/namespaces/ns/pods/r"], "default", None) == [
        req("delete", "pods", "ns", name="r")
    ]
    assert parse(["create", "job", "x", "--from=cronjob/daily"], ns, None) == [
        req("get", "cronjobs", ns, "batch", "daily"),
        req("create", "jobs", ns, "batch"),
    ]
    assert parse(["delete", "job", "x", "--wait=true"], ns, None) == [
        req("delete", "jobs", ns, "batch", "x")
    ]
    assert parse(["create", "-f", "-"], ns, '{"kind":"Pod"}') == [req("create", "pods", ns)]
    assert parse(["get", "pods", "-l", "run=foo"], ns, None) == [req("list", "pods", ns)]


def test_unverified_identity_is_process_local(cluster, tmp_path):
    """Keep a denial in memory when the server cannot confirm the caller."""

    cluster.user = ""
    request = access.AccessRequest("list", "jobs", "ns", "batch")
    first = access.ClusterAccess()
    for _ in range(2):
        assert first.check(request) == "denied"
    assert len(cluster.reviews) == 1
    assert not list(tmp_path.iterdir())
    cluster.answer = {"allowed": True}
    assert access.ClusterAccess().check(request) == "allowed"


def test_access_transport_suppresses_repeated_actions(cluster, monkeypatch):
    """Skip repeated denials and refuse a change of context."""

    from common.io import kubectl

    client = access.ClusterAccess()
    monkeypatch.setattr(kubectl, "_pinned", False)
    monkeypatch.setattr(access, "operator_access", lambda: client)
    kubectl.enable_access()
    for _ in range(2):
        with pytest.raises(kubectl.KubectlError, match="Forbidden"):
            kubectl.run("get", "job", "demo", namespace="ns")
    assert len(cluster.reviews) == 1 and all("get" not in cmd for cmd in cluster.calls)
    with pytest.raises(ValueError, match="context"):
        kubectl.run("get", "job", "demo", context="other")


def test_deployment_exec_and_database_reads_use_independent_scopes(cluster):
    """A deployment check cannot suppress a separately approved named Pod check."""

    req = access.AccessRequest
    args = ["exec", "-i", "-c", "app", "deploy/web", "--", "python", "-"]
    assert access.access_request(args, "ns", None) == [
        req("get", "deployments", "ns", "apps", "web"),
        req("list", "pods", "ns"),
        req("create", "pods", "ns", subresource="exec"),
    ]
    assert access.access_request(["get", "postgresql"], "ns", None) == [
        req("list", "postgresqls", "ns", "acid.zalan.do")
    ]
    client = access.ClusterAccess()
    assert client.check(req("create", "pods", "ns", subresource="exec")) == "denied"
    cluster.answer = {"allowed": True}
    for _ in range(2):
        assert client.run(args, "ns", None, 10, 10).returncode == 1
    assert not any("exec" in call for call in cluster.calls)
    assert client.run(["exec", "named", "--", "true"], "ns", None, 10, 10).returncode == 0


def test_failed_cache_write_cannot_revive_stale_grant(cluster, monkeypatch):
    """A stale disk entry must not override a denial in this process."""

    client = access.ClusterAccess()
    request = access.AccessRequest("get", "pods", "ns", name="webhook-test")
    monkeypatch.setattr(
        access, "access_cache", lambda key, now, decision=None: None if decision else "allowed"
    )
    assert client.check(request) == "allowed"
    client.learn(
        [request],
        'Error from server (Forbidden): pods "webhook-test" is forbidden: '
        'User "tenant" cannot get resource "pods" in API group "" in the namespace "ns"',
    )
    assert client.check(request) == "denied"


def test_error_for_another_object_cannot_erase_a_grant(cluster):
    """Do not transfer a refusal to another Pod in the same namespace."""

    cluster.answer = {"allowed": True}
    client = access.ClusterAccess()
    request = access.AccessRequest("get", "pods", "ns", name="wanted")
    assert client.check(request) == "allowed"
    client.learn(
        [request],
        'Error from server (Forbidden): pods "different" is forbidden: '
        'User "tenant" cannot get resource "pods" in API group "" in the namespace "ns"',
    )
    assert client.check(request) == "allowed"


def test_submit_only_the_exact_server_checked_render(cluster, monkeypatch):
    """Freeze a CronJob once and keep dry-run receipts out of the real launch."""

    cluster.answer = {"allowed": True}
    client = access.ClusterAccess()
    calls = []
    manifest = json.dumps(
        {
            "kind": "Job",
            "apiVersion": "batch/v1",
            "metadata": {"name": "manual", "namespace": "ns"},
            "spec": {
                "template": {
                    "spec": {
                        "containers": [
                            {
                                "resources": {
                                    key: {"cpu": "1", "memory": "1Gi"}
                                    for key in ("requests", "limits")
                                }
                            }
                        ]
                    }
                }
            },
        }
    )

    def run(command, **kwargs):
        if access.REVIEW_URL in command:
            return cluster(command, **kwargs)
        calls.append((command, kwargs["input"]))
        return subprocess.CompletedProcess(
            command, 0, manifest if "--dry-run=client" in command else "reply", ""
        )

    monkeypatch.setattr(access.subprocess, "run", run)
    monkeypatch.setenv("NRP_REVIEWED_JOB_SHA256", access.access_digest({"spec": "older"}))
    stale = client.run(
        ["create", "job", "manual", "--from=cronjob/source", "-o", "json"], "ns", None, 20, 30
    )
    assert stale.returncode and "NRP_REVIEWED_JOB_SHA256" in stale.stderr
    assert len(calls) == 1 and "--dry-run=client" in calls[0][0]
    calls.clear()
    monkeypatch.setenv("NRP_REVIEWED_JOB_SHA256", access.access_digest(json.loads(manifest)))
    reply = client.run(
        ["create", "job", "manual", "--from=cronjob/source", "-o", "json"], "ns", None, 20, 30
    )
    assert reply.stdout == "reply"
    assert len(calls) == 3
    assert "--dry-run=client" in calls[0][0]
    assert "--dry-run=server" in calls[1][0] and "--warnings-as-errors" in calls[1][0]
    assert calls[1][1] == calls[2][1] == manifest
    assert calls[2][0][-5:] == ["create", "-f", "-", "-o", "json"]


def test_an_event_create_is_reviewed_checked_and_sent(cluster, monkeypatch):
    """A core v1 Event passes the self review and the server dry run before its create."""

    cluster.answer = {"allowed": True}
    client = access.ClusterAccess()
    event = {
        "apiVersion": "v1",
        "kind": "Event",
        "metadata": {"generateName": "reader."},
        "involvedObject": {"apiVersion": "v1", "kind": "Pod", "name": "reader"},
        "reason": "ReaderStopped",
        "type": "Normal",
    }
    calls = []

    def run(command, **kwargs):
        if access.REVIEW_URL in command:
            return cluster(command, **kwargs)
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, "reply", "")

    monkeypatch.setattr(access.subprocess, "run", run)
    reply = client.run(["create", "-f", "-", "-o", "json"], "ns", json.dumps(event), 20, 30)
    assert reply.stdout == "reply"
    assert cluster.reviews[-1]["resource"] == "events"
    assert cluster.reviews[-1]["verb"] == "create"
    assert len(calls) == 2
    assert "--dry-run=server" in calls[0] and "--warnings-as-errors" in calls[0]
    assert calls[1][-5:] == ["create", "-f", "-", "-o", "json"]
    event["apiVersion"] = "events.k8s.io/v1"
    calls.clear()
    refused = client.run(["create", "-f", "-", "-o", "json"], "ns", json.dumps(event), 20, 30)
    assert refused.returncode and "Unexpected create kind" in refused.stderr
    assert calls == []


@pytest.mark.parametrize("mode", ["invalid", "warning", "refusal", "namespace", "timeout"])
def test_no_create_after_failed_preflight(cluster, monkeypatch, mode):
    """Failure before submission cannot leave a Job or poison the authorization cache."""

    cluster.answer = {"allowed": True}
    client = access.ClusterAccess()
    obj = {
        "kind": "Pod",
        "apiVersion": "v1",
        "metadata": {"namespace": "other" if mode == "namespace" else "ns"},
        "spec": {
            "containers": [
                {
                    "resources": {
                        key: {"cpu": "1", "memory": "1Gi"} for key in ("requests", "limits")
                    }
                }
            ]
        },
    }
    if mode == "invalid":
        obj["spec"] = {}
    calls = []

    def run(command, **kwargs):
        if access.REVIEW_URL in command:
            return cluster(command, **kwargs)
        calls.append(command)
        if mode == "timeout":
            raise subprocess.TimeoutExpired(command, 5)
        return subprocess.CompletedProcess(
            command, int(mode == "refusal"), "", "Warning: do not leak private_value"
        )

    monkeypatch.setattr(access.subprocess, "run", run)
    reply = client.run(["create", "-f", "-", "-o", "json"], "ns", json.dumps(obj), 20, 30)
    assert reply.returncode and "(Invalid)" in reply.stderr
    assert "private_value" not in reply.stderr
    assert len(calls) == (0 if mode in ("invalid", "namespace") else 1)
    assert all("--dry-run=server" in cmd for cmd in calls)
    assert client.check(access.AccessRequest("create", "pods", "ns")) == "allowed"


@pytest.mark.parametrize(
    "options",
    [
        ("job", "x", "--from=cronjob/y", "-o", "json", "--dry-run=server"),
        ("job", "x", "--from=cronjob/y", "--dry-run=client", "-o", "json"),
        ("--dry-run=client", "-f", "-", "-o", "json"),
        ("-f", "other", "-o", "json"),
        ("-f", "-", "-f", "other", "-o", "json"),
        ("job", "-n", "--from=cronjob/y", "-o", "json"),
    ],
)
def test_unsupported_create_forms_cannot_escape_the_checked_body(cluster, options):
    """Dry runs and file arguments outside the tool contract never become a live create."""

    cluster.answer = {"allowed": True}
    client = access.ClusterAccess()
    reply = client.run(["create", *options], "ns", None, 20, 30)
    assert reply.returncode
    assert all("create" not in call or access.REVIEW_URL in call for call in cluster.calls)
