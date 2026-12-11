"""Verify migration abort ordering and Kubernetes identity guards with a fake tenant API."""

from copy import deepcopy
import json
from uuid import uuid4

import pytest

from k8s.migrations import sensor_migration_abort as abort
from tests.support.k8s_manifest_support import pod_spec_of


@pytest.fixture
def scenario(monkeypatch):
    """Provide a single migration Job whose API enforces JSON Patch preconditions."""
    run = abort.MigrationRun(
        "test",
        "migration",
        str(uuid4()),
        "migration-pod",
        str(uuid4()),
        "example@sha256:" + "a" * 64,
    )
    state = {
        "job": {
            "metadata": {"uid": run.job_uid, "resourceVersion": "1"},
            "spec": {
                "backoffLimit": 0,
                "template": {
                    "spec": {
                        "restartPolicy": "Never",
                        "containers": [
                            {
                                "image": run.image,
                                "command": ["python", "-m", "ingestion.sensors.migrate"],
                                "env": [
                                    {
                                        "name": "SENSOR_INGESTION_MIGRATION_POD_UID",
                                        "valueFrom": {
                                            "fieldRef": {"fieldPath": "metadata.uid"}
                                        },
                                    }
                                ],
                            }
                        ],
                    }
                },
            },
        },
        "pod": {
            "metadata": {
                "uid": run.pod_uid,
                "ownerReferences": [{"controller": True, "kind": "Job", "uid": run.job_uid}],
            },
            "status": {"phase": "Running"},
        },
        "other_pods": [],
        "events": [],
        "stop_pod": True,
        "conflict": False,
    }

    state["pod"]["spec"] = deepcopy(pod_spec_of(state["job"]))

    def kubectl(namespace, *arguments):
        assert namespace == "test"
        if arguments[:2] == ("get", "pods"):
            pods = ([state["pod"]] if state["pod"] is not None else []) + state["other_pods"]
            return {"items": deepcopy(pods)}
        if arguments[0] == "get":
            return deepcopy(state[arguments[1]])
        assert arguments[:3] == ("patch", "job", run.job_name)
        patch = json.loads(arguments[arguments.index("-p") + 1])
        assert patch[0] == {"op": "test", "path": "/metadata/uid", "value": run.job_uid}
        assert patch[1] == {"op": "test", "path": "/metadata/resourceVersion", "value": "1"}
        if state["conflict"]:
            raise RuntimeError("API precondition failed")
        state["events"].append("suspend")
        state["job"]["spec"]["suspend"] = True
        if state["stop_pod"]:
            state["pod"]["status"]["phase"] = "Failed"
        return deepcopy(state["job"])

    monkeypatch.setattr(abort, "_kubectl", kubectl)
    return run, state


def test_abort_suspends_before_termination_and_verifies_write_last(scenario):
    """Prevent another Pod, terminate twice around process exit, then prove write recovery."""
    run, state = scenario

    def terminate(uid):
        assert uid == run.pod_uid
        assert state["job"]["spec"]["suspend"]
        state["events"].append("terminate")
        return (123,)

    result = abort.abort_migration_run(
        run, terminate_sessions=terminate, verify_write=lambda: state["events"].append("write")
    )
    assert result == (123,)
    assert state["events"] == ["suspend", "terminate", "terminate", "write"]


@pytest.mark.parametrize(
    "changed", ["job", "pod", "owner", "image", "pod_image", "retry", "conflict"]
)
def test_abort_rejects_changed_identity_before_database_action(scenario, changed):
    """Keep replacement resources and their database sessions untouched."""
    run, state = scenario
    if changed in {"job", "pod"}:
        state[changed]["metadata"]["uid"] = str(uuid4())
    elif changed == "owner":
        state["pod"]["metadata"]["ownerReferences"][0]["uid"] = str(uuid4())
    elif changed == "image":
        pod_spec_of(state["job"])["containers"][0]["image"] = "other"
    elif changed == "pod_image":
        state["pod"]["spec"]["containers"][0]["image"] = "other"
    elif changed == "retry":
        state["job"]["spec"]["backoffLimit"] = 1
    else:
        state["conflict"] = True
    with pytest.raises(RuntimeError):
        abort.abort_migration_run(
            run,
            terminate_sessions=lambda _: pytest.fail("termination"),
            verify_write=lambda: pytest.fail("write"),
        )
    assert state["events"] == []


def test_abort_timeout_keeps_job_suspended_without_claiming_recovery(scenario):
    """Keep observing the same stopped Job after a Pod termination timeout."""
    run, state = scenario
    state["stop_pod"] = False
    with pytest.raises(TimeoutError):
        abort.abort_migration_run(
            run,
            terminate_sessions=lambda _: (),
            verify_write=lambda: pytest.fail("write"),
            timeout_seconds=0,
        )
    assert state["job"]["spec"]["suspend"]


def test_failed_write_verification_does_not_report_abort_success(scenario):
    """Keep the Job suspended and propagate an unproven ingestion recovery."""
    run, state = scenario

    def write():
        raise RuntimeError("ingestion write failed")

    with pytest.raises(RuntimeError, match="ingestion write failed"):
        abort.abort_migration_run(run, terminate_sessions=lambda _: (), verify_write=write)
    assert state["job"]["spec"]["suspend"]


def test_monitor_aborts_on_failed_write_before_propagating_it(scenario):
    """Run the monitor's actual failure path and require a successful recovery write."""
    run, state = scenario
    writes = []

    def write():
        writes.append(True)
        if len(writes) == 1:
            raise RuntimeError("original ingestion failure")
        assert state["job"]["spec"]["suspend"]
        state["events"].append("recovered")

    with pytest.raises(RuntimeError, match="original ingestion failure"):
        abort.monitor_migration_run(run, terminate_sessions=lambda _: (), verify_write=write)
    assert len(writes) == 2
    assert state["events"] == ["suspend", "recovered"]


def test_monitor_timeout_does_not_restart_or_claim_completion(scenario):
    """Leave the same incomplete Job observable when only the observation window expires."""
    run, state = scenario
    with pytest.raises(TimeoutError, match="existing Job"):
        abort.monitor_migration_run(
            run,
            terminate_sessions=lambda _: pytest.fail("terminate"),
            verify_write=lambda: None,
            timeout_seconds=0,
        )
    assert state["events"] == []


def test_monitor_completion_requires_a_successful_write(scenario):
    """Accept the completed Job only after the current write probe passes."""
    run, state = scenario
    state["job"]["status"] = {"conditions": [{"type": "Complete", "status": "True"}]}
    abort.monitor_migration_run(
        run,
        terminate_sessions=lambda _: pytest.fail("terminate"),
        verify_write=lambda: state["events"].append("write"),
    )
    assert state["events"] == ["write"]


def test_session_termination_failure_keeps_job_suspended(scenario):
    """Do not claim write recovery when database session cleanup fails."""
    run, state = scenario

    def terminate(_uid):
        raise RuntimeError("session remains")

    with pytest.raises(RuntimeError, match="session remains"):
        abort.abort_migration_run(
            run, terminate_sessions=terminate, verify_write=lambda: pytest.fail("write")
        )
    assert state["job"]["spec"]["suspend"]


def test_failed_job_is_cleaned_up_without_being_reported_successful(scenario):
    """Verify cleanup and writes but preserve a terminal migration failure."""
    run, state = scenario
    state["job"]["status"] = {"conditions": [{"type": "Failed", "status": "True"}]}
    with pytest.raises(RuntimeError, match="Migration Job failed"):
        abort.monitor_migration_run(
            run,
            terminate_sessions=lambda _: (),
            verify_write=lambda: state["events"].append("write"),
        )
    assert state["events"] == ["write", "suspend", "write"]


@pytest.mark.parametrize("recorded_present", [False, True])
@pytest.mark.parametrize("operation", ["abort", "monitor"])
def test_rejects_unrecorded_job_pod(scenario, recorded_present, operation):
    """Reject a replacement or additional Pod before mutation or completion acceptance."""
    run, state = scenario
    replacement = deepcopy(state["pod"])
    replacement["metadata"]["uid"] = str(uuid4())
    state["other_pods"].append(replacement)
    if not recorded_present:
        state["pod"] = None
    state["job"]["status"] = {"conditions": [{"type": "Complete", "status": "True"}]}
    operation_fn = (
        abort.abort_migration_run if operation == "abort" else abort.monitor_migration_run
    )
    with pytest.raises(RuntimeError, match="unrecorded Pod"):
        operation_fn(
            run,
            terminate_sessions=lambda _: pytest.fail("termination"),
            verify_write=lambda: pytest.fail("write"),
        )
    assert state["events"] == []


def test_unrelated_job_pod_does_not_prevent_abort(scenario):
    """Limit the inventory guard to Pods controlled by the recorded Job."""
    run, state = scenario
    unrelated = deepcopy(state["pod"])
    unrelated["metadata"]["uid"] = str(uuid4())
    unrelated["metadata"]["ownerReferences"][0]["uid"] = str(uuid4())
    state["other_pods"].append(unrelated)
    abort.abort_migration_run(run, terminate_sessions=lambda _: (), verify_write=lambda: None)
    assert state["events"] == ["suspend"]
