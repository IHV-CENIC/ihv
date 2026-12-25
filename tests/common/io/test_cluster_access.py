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
