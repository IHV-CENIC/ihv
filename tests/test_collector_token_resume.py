"""Exercise interrupted collector rotations through the maintained entry point."""

import base64
from copy import deepcopy
import fcntl
import importlib.util
import json
from pathlib import Path
import stat

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "security/operations/credential_containment/rotate-collector-tokens.py"
)


@pytest.fixture
def rotation(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("collector_rotation", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    devices = []
    for number, secret in enumerate(module.COLLECTORS):
        devices.append(
            {
                "name": "collector-" + str(number),
                "device_id": str(number),
                "before": {
                    "id": {"id": "credential-" + str(number)},
                    "deviceId": {"id": str(number)},
                    "credentialsType": "ACCESS_TOKEN",
                    "credentialsId": "old-" + str(number),
                },
                "new_token": "new-" + str(number),
                "references": [{"kind": "secrets", "name": secret, "namespace": "ihv-cenic"}],
            }
        )
    plan = {
        "origin": "https://invalid.example",
        "api_key": "synthetic-api-key",
        "devices": devices,
    }
    (tmp_path / "device-token-plan.secret.json").write_text(json.dumps(plan))
    backend = Backend(module, devices)
    monkeypatch.setattr(module, "kubectl", backend.kubectl)
    monkeypatch.setattr(module, "api", backend.api)
    monkeypatch.setattr(module, "status", backend.status)
    return module, backend, tmp_path, plan


class Backend:
    """Model server mutations and guarded Kubernetes writes, including lost replies."""

    def __init__(self, module, devices):
        self.resources = {}
        self.credentials = {d["device_id"]: deepcopy(d["before"]) for d in devices}
        self.jobs = {}
        self.operations = []
        self.mutations = []
        self.fail = None
        self.lost_reply = False
        self.auth_failure = False
        for d in devices:
            secret = d["references"][0]["name"]
            cron = module.COLLECTORS[secret]
            self.resources["cronjob", cron] = {
                "metadata": {"uid": cron + "-uid", "resourceVersion": "1"},
                "spec": {"suspend": False},
            }
            self.resources["secret", secret] = {
                "metadata": {"uid": secret + "-uid", "resourceVersion": "1"},
                "data": {
                    "TB/TOKEN~": base64.b64encode(
                        d["before"]["credentialsId"].encode()
                    ).decode(),
                    "other": base64.b64encode(b"preserve unrelated").decode(),
                },
            }

    def checkpoint(self, event, mutation=None):
        self.operations.append(event)
        fail = self.fail == event
        if fail and not self.lost_reply:
            self.fail = None
            raise RuntimeError("synthetic interruption")
        if mutation:
            self.mutations.append(event)
            mutation()
        if fail:
            self.fail = None
            raise RuntimeError("synthetic lost reply")

    def kubectl(self, args):
        command, kind = args[:2]
        if command == "get":
            if kind == "jobs":
                return json.dumps({"items": list(self.jobs.values())})
            name = args[2]
            if kind == "job":
                return json.dumps(self.jobs[name]) if name in self.jobs else ""
            return json.dumps(self.resources[kind, name])
        if command == "patch":
            name = args[2]
            obj = self.resources[kind, name]
            path = Path(args[args.index("--patch-file") + 1])
            assert stat.S_IMODE(path.stat().st_mode) == 0o600
            patch = json.loads(path.read_text())
            for test in patch[:2]:
                assert test["op"] == "test"
                assert obj["metadata"][test["path"].split("/")[-1]] == test["value"]
            key = patch[2]["path"].split("/")[-1].replace("~1", "/").replace("~0", "~")
            value = patch[2]["value"]
            event = (
                ("resume" if value is False else "suspend") if kind == "cronjob" else "secret"
            )

            def mutate():
                obj["spec" if kind == "cronjob" else "data"][key] = value
                obj["metadata"]["resourceVersion"] = str(
                    int(obj["metadata"]["resourceVersion"]) + 1
                )

            self.checkpoint(event, mutate)
            return json.dumps(obj)
        assert command == "create" and kind == "job"
        name = args[2]
        cron = next(a.removeprefix("--from=cronjob/") for a in args if a.startswith("--from="))
        assert self.resources["cronjob", cron]["spec"]["suspend"] is True
        assert name not in self.jobs
        job = {
            "metadata": {
                "uid": name + "-uid",
                "ownerReferences": [
                    {"uid": self.resources["cronjob", cron]["metadata"]["uid"]}
                ],
            },
            "status": {"conditions": [{"type": "Complete", "status": "True"}]},
        }
        self.checkpoint("job", lambda: self.jobs.update({name: job}))
        return json.dumps(job)

    def api(self, plan, path, body=None):
        if body is None:
            return deepcopy(self.credentials[path.split("/")[3]])
        identifier = body["deviceId"]["id"]
        self.checkpoint(
            "server", lambda: self.credentials.update({identifier: deepcopy(body)})
        )
        return deepcopy(body)

    def status(self, plan, token):
        self.checkpoint("auth")
        if self.auth_failure:
            return 503
        return 200 if token in {c["credentialsId"] for c in self.credentials.values()} else 401


def assert_complete(module, backend, root, plan):
    results = json.loads((root / "collector-token-results.json").read_text())
    assert len(results) == 2
    assert len(backend.jobs) == 2
    assert backend.mutations.count("job") == 2
    for d in plan["devices"]:
        secret = d["references"][0]["name"]
        assert backend.credentials[d["device_id"]]["credentialsId"] == d["new_token"]
        data = backend.resources["secret", secret]["data"]
        assert base64.b64decode(data["TB/TOKEN~"]).decode() == d["new_token"]
        assert base64.b64decode(data["other"]) == b"preserve unrelated"
        assert (
            backend.resources["cronjob", module.COLLECTORS[secret]]["spec"]["suspend"] is False
        )
    for name in ["collector-token-journal.json", "collector-token-results.json"]:
        p = root / name
        assert stat.S_IMODE(p.stat().st_mode) == 0o600
        for d in plan["devices"]:
            assert d["new_token"] not in p.read_text()
            assert d["before"]["credentialsId"] not in p.read_text()
    assert not list(root.glob(".collector-*"))


@pytest.mark.parametrize("point", ["suspend", "server", "secret", "auth", "job", "resume"])
@pytest.mark.parametrize("lost_reply", [False, True])
def test_resume_after_interruption_without_duplicate_mutations(rotation, point, lost_reply):
    module, backend, root, plan = rotation
    backend.fail = point
    backend.lost_reply = lost_reply
    with pytest.raises(RuntimeError, match="synthetic"):
        module.main(root)
    if point in {"server", "secret", "auth", "job"}:
        first = next(iter(module.COLLECTORS.values()))
        assert backend.resources["cronjob", first]["spec"]["suspend"] is True
    module.main(root)
    assert_complete(module, backend, root, plan)
    writes = (backend.operations.count("server"), backend.operations.count("secret"))
    module.main(root)
    assert_complete(module, backend, root, plan)
    assert (backend.operations.count("server"), backend.operations.count("secret")) == writes


@pytest.mark.parametrize(
    "server_new,secret_new", [(False, False), (True, False), (False, True), (True, True)]
)
def test_reconcile_all_known_token_states(rotation, server_new, secret_new):
    module, backend, root, plan = rotation
    for d in plan["devices"]:
        if server_new:
            backend.credentials[d["device_id"]]["credentialsId"] = d["new_token"]
        if secret_new:
            sec = d["references"][0]["name"]
            backend.resources["secret", sec]["data"]["TB/TOKEN~"] = base64.b64encode(
                d["new_token"].encode()
            ).decode()
    module.main(root)
    assert_complete(module, backend, root, plan)
    assert backend.operations.count("server") == (0 if server_new else 2)
    assert backend.operations.count("secret") == (0 if secret_new else 2)


@pytest.mark.parametrize(
    "case",
    [
        "unknown-server",
        "unknown-secret",
        "active-status",
        "active-job",
        "auth",
        "secret-replaced",
        "cron-replaced",
    ],
)
def test_incomplete_rotation_stays_suspended(rotation, case):
    module, backend, root, plan = rotation
    d = plan["devices"][0]
    secret = d["references"][0]["name"]
    cron = module.COLLECTORS[secret]
    if case.endswith("replaced"):
        backend.fail = "server"
        with pytest.raises(RuntimeError):
            module.main(root)
        kind, name = ("secret", secret) if case == "secret-replaced" else ("cronjob", cron)
        backend.resources[kind, name]["metadata"]["uid"] += "-replacement"
    if case == "unknown-server":
        backend.credentials[d["device_id"]]["credentialsId"] = "unexpected"
    if case == "unknown-secret":
        backend.resources["secret", secret]["data"]["TB/TOKEN~"] = base64.b64encode(
            b"unexpected"
        ).decode()
    if case == "active-status":
        backend.resources["cronjob", cron]["status"] = {"active": [{"name": "producer"}]}
    if case == "active-job":
        backend.jobs["producer"] = {"metadata": {"ownerReferences": [{"uid": cron + "-uid"}]}}
    backend.auth_failure = case == "auth"
    with pytest.raises(RuntimeError):
        module.main(root)
    assert backend.resources["cronjob", cron]["spec"]["suspend"] is True
    assert "resume" not in backend.operations
    assert "job" not in backend.operations


def test_previously_suspended_schedule_is_preserved(rotation):
    module, backend, root, _ = rotation
    cron = next(iter(module.COLLECTORS.values()))
    backend.resources["cronjob", cron]["spec"]["suspend"] = True
    module.main(root)
    assert backend.resources["cronjob", cron]["spec"]["suspend"] is True
    result = json.loads((root / "collector-token-results.json").read_text())[0]
    assert result["schedule_suspended"] is True


def test_changed_plan_is_rejected_before_live_mutations(rotation):
    module, backend, root, plan = rotation
    backend.fail = "server"
    with pytest.raises(RuntimeError):
        module.main(root)
    before = list(backend.operations)
    plan["devices"][0]["new_token"] = "different-new-token"
    (root / "device-token-plan.secret.json").write_text(json.dumps(plan))
    with pytest.raises(RuntimeError, match="journal differs"):
        module.main(root)
    assert backend.operations == before


def test_lock_prevents_parallel_reuse(rotation):
    module, backend, root, _ = rotation
    with (root / "collector-token-rotation.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(RuntimeError, match="Another collector"):
            module.main(root)
    assert not backend.operations


def test_result_write_interruption_can_resume(rotation, monkeypatch):
    module, backend, root, plan = rotation
    original = module.write_private
    once = True

    def interrupt(path, value):
        nonlocal once
        if once and path.name == "collector-token-results.json":
            once = False
            raise OSError("synthetic disk interruption")
        original(path, value)

    monkeypatch.setattr(module, "write_private", interrupt)
    with pytest.raises(OSError):
        module.main(root)
    module.main(root)
    assert_complete(module, backend, root, plan)


def test_import_does_not_load_secrets_or_start_rotation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    spec = importlib.util.spec_from_file_location("collector_no_effects", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("case", ["namespace", "empty-token", "same-token", "credential-id"])
def test_entire_plan_is_checked_before_first_collector_changes(rotation, case):
    module, backend, root, plan = rotation
    device = plan["devices"][1]
    if case == "namespace":
        device["references"][0]["namespace"] = "other-namespace"
    elif case == "empty-token":
        device["new_token"] = ""
    elif case == "same-token":
        device["new_token"] = device["before"]["credentialsId"]
    else:
        device["before"].pop("id")
    (root / "device-token-plan.secret.json").write_text(json.dumps(plan))
    with pytest.raises(RuntimeError):
        module.main(root)
    assert not backend.operations


def test_stale_secret_resource_version_stops_with_producer_suspended(rotation, monkeypatch):
    module, backend, root, plan = rotation
    original = backend.kubectl
    secret = plan["devices"][0]["references"][0]["name"]

    def concurrent_patch(args):
        if args[:3] == ["patch", "secret", secret]:
            backend.resources["secret", secret]["metadata"]["resourceVersion"] = "99"
        return original(args)

    monkeypatch.setattr(module, "kubectl", concurrent_patch)
    with pytest.raises(AssertionError):
        module.main(root)
    assert backend.resources["cronjob", module.COLLECTORS[secret]]["spec"]["suspend"] is True
    assert "resume" not in backend.operations
    assert (
        base64.b64decode(backend.resources["secret", secret]["data"]["TB/TOKEN~"]) == b"old-0"
    )


def test_journal_failure_before_suspension_changes_no_live_state(rotation, monkeypatch):
    module, backend, root, _ = rotation

    def fail_write(path, value):
        raise OSError("synthetic journal failure")

    monkeypatch.setattr(module, "write_private", fail_write)
    with pytest.raises(OSError):
        module.main(root)
    assert not backend.operations


def test_transport_failures_do_not_expose_token_urls(rotation, monkeypatch):
    import urllib.error

    module, _, _, plan = rotation

    def fail_request(*args, **kwargs):
        raise urllib.error.URLError("private-token-should-not-appear")

    monkeypatch.setattr(module.urllib.request, "urlopen", fail_request)
    # Use the maintained transport functions rather than the fixture's server adapter.
    original_spec = importlib.util.spec_from_file_location("collector_transport", SCRIPT)
    transport = importlib.util.module_from_spec(original_spec)
    original_spec.loader.exec_module(transport)
    with pytest.raises(RuntimeError) as captured:
        transport.status(plan, "private-token-should-not-appear")
    assert "private-token" not in str(captured.value)
    assert captured.value.__suppress_context__ is True
    with pytest.raises(RuntimeError, match="credential operation failed"):
        transport.api(plan, "/api/device/credentials", {})
