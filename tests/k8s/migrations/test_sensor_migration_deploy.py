"""Exercise journaled migration lifecycle and preflight failures without cluster mutation."""

from copy import deepcopy
import json
from pathlib import Path
from uuid import uuid4

import pytest
import yaml

from k8s.migrations import sensor_migration_deploy as deploy
from tests.support.k8s_manifest_support import pod_spec_of


@pytest.fixture
def scenario(tmp_path, monkeypatch):
    """Provide a tenant API with stable resource identities and a completed migration."""
    manifest = yaml.safe_load(
        Path("ingestion/deploy/sensors/k8s/sensor-schema-migration.yaml").read_text()
    )
    pod_spec_of(manifest)["containers"][0]["image"] = "example@sha256:" + "a" * 64
    source = tmp_path / "manifest.yaml"
    source.write_text(yaml.safe_dump(manifest))
    state = {
        "deployment": {"metadata": {"name": "map-sensor-ingestion"}},
        "service": None,
        "controller": None,
        "job": None,
        "pod": None,
        "events": [],
        "fail_write": False,
    }

    def api(namespace, *args):
        assert namespace == "ihv-cenic"
        if args[0] == "create":
            resource = json.loads(Path(args[2]).read_text())
            resource["metadata"].update(uid=str(uuid4()))
            if resource["kind"] == "Pod":
                resource["status"] = {"phase": "Running"}
                state["controller"] = resource
                state["events"].append("controller")
            else:
                resource["metadata"]["name"] = "migration-job"
                state["job"] = resource
                state["pod"] = {
                    "metadata": {
                        "name": "migration-pod",
                        "uid": str(uuid4()),
                        "ownerReferences": [
                            {"controller": True, "uid": resource["metadata"]["uid"]}
                        ],
                    }
                }
                state["events"].append("job")
            return deepcopy(resource)
        if args[0] == "delete":
            options = json.loads(Path(args[-1]).read_text())
            assert options["preconditions"]["uid"] == state["controller"]["metadata"]["uid"]
            state["controller"] = None
            state["events"].append("delete")
            return {}
        assert args[0] == "get"
        if args[1] == "pod":
            return deepcopy(state["controller"])
        if args[1] == "pods":
            return {"items": [deepcopy(state["pod"])]}
        return deepcopy(state[args[1]])

    def probe(namespace, pod, action, identity, url=None):
        assert pod["metadata"]["uid"] == state["controller"]["metadata"]["uid"]
        state["events"].append(action if url is not None else "direct-" + action)
        if state["fail_write"]:
            raise RuntimeError("write failed")
        return {"committed": identity}

    def monitor(run, *, terminate_sessions, verify_write):
        state["events"].append("monitor")
        assert run.job_uid == state["job"]["metadata"]["uid"]
        assert run.pod_uid == state["pod"]["metadata"]["uid"]
        verify_write()

    monkeypatch.setattr(deploy, "kubectl", api)
    monkeypatch.setattr(deploy, "execute_probe", probe)
    monkeypatch.setattr(deploy, "monitor_migration_run", monitor)
    return source, tmp_path / "journal", state


def test_deploy_probes_before_job_and_monitor_then_cleans_controller(scenario):
    """Cross the deployment interface and verify the complete operation order."""
    source, journal, state = scenario
    deploy.deploy(source, journal, "ihv-cenic")
    assert state["events"] == ["controller", "write", "job", "monitor", "write", "delete"]
    assert deploy.read(journal, "complete")["writes_verified"]
    deploy.deploy(source, journal, "ihv-cenic")
    assert state["events"].count("job") == 1


def test_failed_baseline_never_starts_migration(scenario):
    """Leave an unhealthy installation unchanged and retain the controller journal."""
    source, journal, state = scenario
    state["fail_write"] = True
    with pytest.raises(RuntimeError, match="write failed"):
        deploy.deploy(source, journal, "ihv-cenic")
    assert state["job"] is None
    assert not (journal / "complete.json").exists()


def test_resume_observes_same_job_after_monitor_error(scenario, monkeypatch):
    """Resume only recorded identities after an observation failure."""
    source, journal, state = scenario
    original = deploy.monitor_migration_run

    def fail(*args, **kwargs):
        raise TimeoutError("observation expired")

    monkeypatch.setattr(deploy, "monitor_migration_run", fail)
    with pytest.raises(TimeoutError):
        deploy.deploy(source, journal, "ihv-cenic")
    job_uid = state["job"]["metadata"]["uid"]
    monkeypatch.setattr(deploy, "monitor_migration_run", original)
    deploy.deploy(source, journal, "ihv-cenic")
    assert state["job"]["metadata"]["uid"] == job_uid
    assert state["events"].count("job") == 1


def test_bootstrap_rejects_existing_api_before_resource_creation(scenario):
    """Never disable live write monitoring for an existing deployment."""
    source, journal, state = scenario
    with pytest.raises(RuntimeError, match="absent sensor API"):
        deploy.deploy(source, journal, "ihv-cenic", bootstrap=True)
    assert state["events"] == []


def test_bootstrap_verifies_direct_write_after_migration(scenario):
    """Preserve installation into a new database without requiring a pre-existing API."""
    source, journal, state = scenario
    state["deployment"] = None
    deploy.deploy(source, journal, "ihv-cenic", bootstrap=True)
    assert state["events"] == ["controller", "job", "monitor", "direct-write", "delete"]


def test_changed_request_cannot_reuse_journal(scenario):
    """Reject a different image or configuration without starting a second Job."""
    source, journal, state = scenario
    deploy.deploy(source, journal, "ihv-cenic")
    source.write_text(source.read_text() + "\n# changed request\n")
    with pytest.raises(RuntimeError, match="different request"):
        deploy.deploy(source, journal, "ihv-cenic")
    assert state["events"].count("job") == 1


def test_controller_wait_timeout_resumes_without_recreation(scenario, monkeypatch):
    """Reuse the controller when scheduling exceeds the first observation window."""
    source, journal, state = scenario
    real_api = deploy.kubectl

    def pending(namespace, *args):
        result = real_api(namespace, *args)
        if args[:2] == ("get", "pod"):
            result["status"]["phase"] = "Pending"
        return result

    clock = iter([0, 181])
    monkeypatch.setattr(deploy, "kubectl", pending)
    monkeypatch.setattr(deploy.time, "monotonic", lambda: next(clock))
    with pytest.raises(TimeoutError, match="controller Pod"):
        deploy.deploy(source, journal, "ihv-cenic")
    assert state["job"] is None
    monkeypatch.setattr(deploy, "kubectl", real_api)
    monkeypatch.setattr(deploy.time, "monotonic", lambda: 0)
    deploy.deploy(source, journal, "ihv-cenic")
    assert state["events"].count("controller") == 1
    assert state["events"].count("job") == 1


def test_bootstrap_rejects_existing_service(scenario):
    """A surviving API Service also prevents bootstrap from bypassing monitoring."""
    source, journal, state = scenario
    state["deployment"] = None
    state["service"] = {"metadata": {"name": "map-sensor-ingestion"}}
    with pytest.raises(RuntimeError, match="absent sensor API"):
        deploy.deploy(source, journal, "ihv-cenic", bootstrap=True)
    assert state["events"] == []


def test_unrecorded_creation_response_never_creates_another_job(scenario, monkeypatch):
    """Keep an uncertain creation response visible without retrying the mutation."""
    source, journal, state = scenario
    original = deploy.kubectl

    def uncertain(namespace, *args):
        result = original(namespace, *args)
        if args[0] == "create" and result["kind"] == "Job":
            raise TimeoutError("response lost")
        return result

    monkeypatch.setattr(deploy, "kubectl", uncertain)
    with pytest.raises(TimeoutError):
        deploy.deploy(source, journal, "ihv-cenic")
    monkeypatch.setattr(deploy, "kubectl", original)
    with pytest.raises(RuntimeError, match="creation response is uncertain"):
        deploy.deploy(source, journal, "ihv-cenic")
    assert state["events"].count("job") == 1


def test_resumed_bootstrap_rechecks_api_before_starting_job(scenario, monkeypatch):
    """An API appearing during controller scheduling must prevent bootstrap DDL."""
    source, journal, state = scenario
    state["deployment"] = None
    original = deploy.kubectl

    def pending(namespace, *args):
        result = original(namespace, *args)
        if args[:2] == ("get", "pod"):
            result["status"]["phase"] = "Pending"
        return result

    clock = iter([0, 181])
    monkeypatch.setattr(deploy, "kubectl", pending)
    monkeypatch.setattr(deploy.time, "monotonic", lambda: next(clock))
    with pytest.raises(TimeoutError):
        deploy.deploy(source, journal, "ihv-cenic", bootstrap=True)
    state["deployment"] = {"metadata": {"name": "map-sensor-ingestion"}}
    monkeypatch.setattr(deploy, "kubectl", original)
    monkeypatch.setattr(deploy.time, "monotonic", lambda: 0)
    with pytest.raises(RuntimeError, match="absent sensor API"):
        deploy.deploy(source, journal, "ihv-cenic", bootstrap=True)
    assert state["job"] is None


def test_probe_rejects_same_uid_with_changed_image(monkeypatch):
    """Do not execute database commands through a controller whose image changed."""
    controller = {
        "metadata": {"name": "controller", "uid": str(uuid4())},
        "spec": {"containers": [{"image": "original"}]},
    }
    live = deepcopy(controller)
    live["spec"]["containers"][0]["image"] = "replacement"
    monkeypatch.setattr(deploy, "kubectl", lambda *args: live)
    with pytest.raises(RuntimeError, match="configuration changed"):
        deploy.execute_probe("test", controller, "terminate", str(uuid4()))


def test_cleanup_requires_absence_before_completion(tmp_path, monkeypatch):
    """A terminating controller remains incomplete after the observation deadline."""
    controller = {
        "metadata": {
            "name": "controller",
            "uid": str(uuid4()),
            "deletionTimestamp": "2026-09-15T00:00:00Z",
        }
    }
    monkeypatch.setattr(deploy, "kubectl", lambda *args: controller)
    clock = iter([0, 91])
    monkeypatch.setattr(deploy.time, "monotonic", lambda: next(clock))
    with pytest.raises(TimeoutError, match="deletion"):
        deploy.remove_controller("test", controller, tmp_path)
    assert not (tmp_path / "complete.json").exists()
