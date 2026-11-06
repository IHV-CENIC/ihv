"""Protect semantic run selection, durable controls and launcher access."""

from io import BytesIO
import json
from types import SimpleNamespace

import pytest


def test_finished_run_is_not_restarted_after_job_ttl(monkeypatch, launcher):
    """Keep a completed review sealed after its Kubernetes Jobs expire."""
    controller = launcher
    from yolo.semantic_launcher import kubernetes_runtime as kube

    spec = {"streams": [0, 1]}
    controls = {"attempts": {"prepare": 1, "gpu": 1, "dirt": 1, "import": 1}}
    monkeypatch.setattr(controller, "load_run", lambda _identifier: (spec, controls, None))
    monkeypatch.setattr(
        controller,
        "result_manifest",
        lambda _identifier: {"status": "ready_for_review", "tasks": [{}, {}]},
    )
    monkeypatch.setattr(
        kube,
        "create_job",
        lambda _job: pytest.fail("a finished run must not create another Job"),
    )
    monkeypatch.setattr(
        controller,
        "run_manifest",
        lambda _identifier: pytest.fail("a finished run must not load preparation"),
    )
    controller.reconcile("finished")


def test_active_selection_resumes_across_launcher_revisions(monkeypatch, launcher):
    """Resume an active source selection across launcher revisions."""
    controller = launcher
    from yolo.semantic_launcher import kubernetes_runtime as kube

    spec = {"inspection_id": "inspection", "streams": [0, 1], "profile": "vineyard-11-v1"}
    cm = SimpleNamespace(
        metadata=SimpleNamespace(name="semantic-run-old", creation_timestamp=1),
        data={"spec.json": json.dumps(spec)},
    )
    monkeypatch.setattr(
        kube,
        "CORE",
        SimpleNamespace(
            list_namespaced_config_map=lambda *_args, **_kwargs: SimpleNamespace(items=[cm])
        ),
    )
    monkeypatch.setattr(
        controller, "status", lambda identifier: {"id": identifier, "state": "running"}
    )
    assert controller.active_run_for("inspection", (0, 1), "vineyard-11-v1") == {
        "id": "old",
        "state": "running",
    }


def test_completed_latest_selection_reopens_after_launcher_upgrade(monkeypatch, launcher):
    """Permit a new revision after the latest matching selection completes."""
    controller = launcher
    from yolo.semantic_launcher import kubernetes_runtime as kube

    spec = {"inspection_id": "inspection", "streams": [0, 1], "profile": "vineyard-11-v1"}
    maps = [
        SimpleNamespace(
            metadata=SimpleNamespace(name=f"semantic-run-{name}", creation_timestamp=stamp),
            data={"spec.json": json.dumps(spec)},
        )
        for name, stamp in (("old", 1), ("new", 2))
    ]
    monkeypatch.setattr(
        kube,
        "CORE",
        SimpleNamespace(
            list_namespaced_config_map=lambda *_args, **_kwargs: SimpleNamespace(items=maps)
        ),
    )
    monkeypatch.setattr(
        controller,
        "status",
        lambda identifier: {
            "id": identifier,
            "state": "ready_for_review" if identifier == "new" else "failed",
        },
    )
    assert controller.active_run_for("inspection", (0, 1), "vineyard-11-v1") == {
        "id": "new",
        "state": "ready_for_review",
    }


def test_older_active_selection_wins_over_newer_completed_revision(monkeypatch, launcher):
    """Prefer an older active selection to a newer completed revision."""
    controller = launcher
    from yolo.semantic_launcher import kubernetes_runtime as kube

    spec = {"inspection_id": "inspection", "streams": [0, 1], "profile": "vineyard-11-v1"}
    maps = [
        SimpleNamespace(
            metadata=SimpleNamespace(name=f"semantic-run-{name}", creation_timestamp=stamp),
            data={"spec.json": json.dumps(spec)},
        )
        for name, stamp in (("old", 1), ("new", 2))
    ]
    monkeypatch.setattr(
        kube,
        "CORE",
        SimpleNamespace(
            list_namespaced_config_map=lambda *_args, **_kwargs: SimpleNamespace(items=maps)
        ),
    )
    monkeypatch.setattr(
        controller,
        "status",
        lambda identifier: {
            "id": identifier,
            "state": "ready_for_review" if identifier == "new" else "running",
        },
    )
    assert controller.active_run_for("inspection", (0, 1), "vineyard-11-v1") == {
        "id": "old",
        "state": "running",
    }


def test_simultaneous_launch_uses_matching_config_maps(monkeypatch, launcher):
    """Reconcile matching ConfigMaps when another launcher wins creation."""
    controller = launcher
    from yolo.semantic_launcher import kubernetes_runtime as kube

    class RacingCore:
        def __init__(self):
            self.maps = {}
            self.first_reads = set()

        def read_namespaced_config_map(self, name, _namespace):
            if name not in self.first_reads:
                self.first_reads.add(name)
                raise controller.ApiException(status=404)
            return self.maps[name]

        def create_namespaced_config_map(self, _namespace, body):
            assert isinstance(body, controller.client.V1ConfigMap)
            name = body.metadata.name
            self.maps[name] = body
            raise controller.ApiException(status=409)

    monkeypatch.setattr(kube, "CORE", RacingCore())
    spec = {"id": "aaaaaaaaaaaaaaaaaaaa", "inspection_id": "inspection"}
    controls = controller.create_run(spec, {"worker.py": b"pinned"})
    assert controls["attempts"] == {"prepare": 1, "gpu": 1, "dirt": 1, "import": 1}


def test_completed_stage_survives_expired_job(monkeypatch, launcher):
    """Keep completed-stage evidence independent of an expired Job."""
    controller = launcher
    from yolo.semantic_launcher import kubernetes_runtime as kube

    controls = {"attempts": {"gpu": 1}, "completed": {"gpu": 1}}
    monkeypatch.setattr(
        kube,
        "job_state",
        lambda _name: pytest.fail("a sealed stage must not depend on its expired Job"),
    )
    assert controller._durable_stage_state("finished", "gpu", controls) == {
        "state": "complete"
    }


def test_failed_stage_stays_failed_after_job_ttl(monkeypatch, launcher):
    """Retain sealed failure evidence after its Job expires."""
    controller = launcher
    from yolo.semantic_launcher import kubernetes_runtime as kube

    controls = {
        "attempts": {"gpu": 1},
        "failed": {"gpu": {"attempt": 1, "job": {"state": "failed", "error": "OOM"}}},
    }
    monkeypatch.setattr(
        kube,
        "job_state",
        lambda _name: pytest.fail("an expired failed Job must not be restarted"),
    )
    assert controller._durable_stage_state("failed", "gpu", controls) == {
        "state": "failed",
        "error": "OOM",
    }


def test_expired_failed_stage_can_be_retried_from_cvat(monkeypatch, launcher):
    """Persist the explicit retry attempt for an expired failed stage."""
    controller = launcher
    from yolo.semantic_launcher import kubernetes_runtime as kube

    controls = {
        "parallelism": 2,
        "paused": False,
        "attempts": {"prepare": 1, "gpu": 1, "dirt": 1, "import": 1},
        "failed": {"gpu": {"attempt": 1, "job": {"state": "failed", "error": "OOM"}}},
    }
    cm = SimpleNamespace(metadata=SimpleNamespace(name="semantic-run-failed"), data={})
    saved = []
    monkeypatch.setattr(controller, "load_run", lambda _identifier: ({}, controls, cm))
    monkeypatch.setattr(kube, "job_state", lambda _name: {"state": "queued"})
    monkeypatch.setattr(kube, "get_job", lambda _name: None)
    monkeypatch.setattr(
        kube,
        "CORE",
        SimpleNamespace(
            replace_namespaced_config_map=lambda *_args: saved.append(cm.data.copy())
        ),
    )
    retried = controller.update_controls("failed", {"retry": "gpu"})
    assert retried["attempts"]["gpu"] == 2
    assert json.loads(saved[0]["controls.json"])["attempts"]["gpu"] == 2


def test_staff_without_active_owner_membership_cannot_open_launcher(monkeypatch, launcher):
    """Reject staff access without an active owner membership."""
    from yolo.semantic_launcher import app as launcher_app

    class Response(BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            self.close()

    def urlopen(request, timeout):
        assert timeout == 8
        if request.full_url.endswith("/api/users/self"):
            data = {"id": 7, "is_active": True, "is_staff": True}
        else:
            data = {"results": [{"user": {"id": 7}, "role": "owner", "is_active": False}]}
        return Response(json.dumps(data).encode())

    monkeypatch.setattr(launcher_app, "urlopen", urlopen)
    request = SimpleNamespace(headers={"cookie": "sessionid=test"})
    with pytest.raises(launcher_app.HTTPException) as error:
        launcher_app.user_for(request)
    assert error.value.status_code == 403


@pytest.mark.parametrize("missing", ["data", "metadata", "name"])
def test_invalid_saved_run_blocks_control_write(monkeypatch, missing, launcher):
    """Reject missing persisted run fields before any control write."""
    controller = launcher
    from yolo.semantic_launcher import kubernetes_runtime as kube
    from kubernetes import client

    cm = client.V1ConfigMap(
        metadata=client.V1ObjectMeta(name="semantic-run-test"),
        data={"spec.json": "{}", "controls.json": "{}"},
    )
    if missing == "data":
        cm.data = None
    elif missing == "metadata":
        cm.metadata = None
    else:
        cm.metadata.name = None
    writes = []
    monkeypatch.setattr(
        kube,
        "CORE",
        SimpleNamespace(
            read_namespaced_config_map=lambda *_: cm,
            replace_namespaced_config_map=lambda *args: writes.append(args),
        ),
    )
    with pytest.raises(ValueError):
        controller.update_controls("test", {"paused": True})
    assert not writes
