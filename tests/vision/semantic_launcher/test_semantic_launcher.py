"""Protect semantic run selection, durable controls and launcher access."""

import hashlib
import json
from types import SimpleNamespace

import pytest

from tests.support.http_response_support import FakeHTTPResponse


def test_finished_run_is_not_restarted_after_job_ttl(monkeypatch, launcher):
    """Keep a completed review sealed after its Kubernetes Jobs expire."""
    controller = launcher
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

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


def test_run_listing_names_only_run_config_maps(monkeypatch, launcher):
    """The run list, the reconciler, and run reuse read only ``semantic-run-`` maps."""
    controller = launcher
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

    selectors = []

    def list_maps(namespace, *, label_selector):
        selectors.append((namespace, label_selector))
        names = ["semantic-profile-a", "semantic-run-a", "semantic-run-b"]
        return SimpleNamespace(
            items=[SimpleNamespace(metadata=SimpleNamespace(name=name)) for name in names]
        )

    monkeypatch.setattr(kube, "CORE", SimpleNamespace(list_namespaced_config_map=list_maps))
    assert controller.run_identifiers() == ["a", "b"]
    assert selectors == [
        (controller.jobs.NAMESPACE, "app.kubernetes.io/name=semantic-launcher")
    ]


def test_active_selection_resumes_across_launcher_revisions(monkeypatch, launcher):
    """Resume an active source selection across launcher revisions."""
    controller = launcher
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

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
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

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
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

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
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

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


def test_launch_rejects_existing_maps_with_other_data(monkeypatch, launcher):
    """A run ID that already holds another profile or specification cannot start."""
    controller = launcher
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

    created = {}

    class Core:
        def read_namespaced_config_map(self, name, _namespace):
            if name not in created:
                raise controller.ApiException(status=404)
            return created[name]

        def create_namespaced_config_map(self, _namespace, body):
            created[body.metadata.name] = body

    monkeypatch.setattr(kube, "CORE", Core())
    spec = {"id": "aaaaaaaaaaaaaaaaaaaa", "inspection_id": "inspection"}
    controller.create_run(spec, {"worker.py": b"pinned"})
    assert created["semantic-profile-aaaaaaaaaaaaaaaaaaaa"].immutable is True
    assert created["semantic-run-aaaaaaaaaaaaaaaaaaaa"].immutable is None
    with pytest.raises(ValueError, match="profile differs"):
        controller.create_run(spec, {"worker.py": b"changed"})
    with pytest.raises(ValueError, match="different specification"):
        controller.create_run({**spec, "inspection_id": "other"}, {"worker.py": b"pinned"})


def test_launch_pins_worker_without_storing_image_code(monkeypatch, launcher, tmp_path):
    """Hash the image-owned worker and store only parameters in the run ConfigMap.

    A stray worker.py in the profile ConfigMap must not reach the run.
    """
    from vision.cvat.semantic_launcher import app as launcher_app
    from vision.cvat.semantic_launcher import jobs

    profile = tmp_path / "profile"
    profile.mkdir()
    worker = tmp_path / "packaged.py"
    worker.write_bytes(b"image code")
    (profile / "worker.py").write_bytes(b"stray code")
    for name in ("prompts.json", "labels.json"):
        (profile / name).write_bytes(b"{}")
    monkeypatch.setattr(launcher_app, "PROFILE_DIR", profile, raising=False)
    monkeypatch.setattr(jobs, "IMAGE_WORKER_PATH", str(worker), raising=False)
    monkeypatch.setattr(jobs, "IMAGE", "registry.example/launcher@sha256:" + "a" * 64)
    monkeypatch.setattr(launcher_app, "mutation_user", lambda _: None)
    monkeypatch.setattr(
        launcher,
        "inspection_manifest",
        lambda _: {"source": {"key": "example"}, "streams": [{"ordinal": 0}]},
    )
    monkeypatch.setattr(launcher, "active_run_for", lambda *_: None)
    monkeypatch.setattr(launcher, "reconcile", lambda _: None)
    monkeypatch.setattr(launcher, "status", lambda identifier: {"id": identifier})
    monkeypatch.setattr(
        launcher_app,
        "s3_client",
        lambda: SimpleNamespace(head_object=lambda **_: {"ETag": "fixture"}),
    )
    launches = []
    monkeypatch.setattr(
        launcher, "create_run", lambda spec, files: launches.append((spec, files))
    )

    assert launcher_app.healthz() == {"status": "ok"}
    launcher_app.launch(None, launcher_app.LaunchRequest(inspection_id="a" * 20, streams=[0]))
    spec, files = launches[0]
    assert spec["profile_hashes"]["worker.py"] == hashlib.sha256(b"image code").hexdigest()
    assert set(files) == {"prompts.json", "labels.json"}
    assert spec["worker_source"] == "launcher-image"


def test_completed_stage_survives_expired_job(monkeypatch, launcher):
    """Keep completed-stage evidence independent of an expired Job."""
    controller = launcher
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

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
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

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
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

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
    from vision.cvat.semantic_launcher import app as launcher_app

    def urlopen(request, timeout):
        assert timeout == 8
        if request.full_url.endswith("/api/users/self"):
            data = {"id": 7, "is_active": True, "is_staff": True}
        else:
            data = {"results": [{"user": {"id": 7}, "role": "owner", "is_active": False}]}
        return FakeHTTPResponse.from_json(data)

    monkeypatch.setattr(launcher_app, "urlopen", urlopen)
    request = SimpleNamespace(headers={"cookie": "sessionid=test"})
    with pytest.raises(launcher_app.HTTPException) as error:
        launcher_app.user_for(request)
    assert error.value.status_code == 403


@pytest.mark.parametrize("missing", ["data", "metadata", "name"])
def test_invalid_saved_run_blocks_control_write(monkeypatch, missing, launcher):
    """Reject missing persisted run fields before any control write."""
    controller = launcher
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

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


@pytest.fixture
def launch_case(monkeypatch, launcher, tmp_path):
    """Run the launch endpoint with one existing selection and record new runs."""
    from vision.cvat.semantic_launcher import app as launcher_app
    from vision.cvat.semantic_launcher import jobs

    profile = tmp_path / "profile"
    profile.mkdir()
    for name in ("prompts.json", "labels.json"):
        (profile / name).write_bytes(b"{}")
    worker = tmp_path / "packaged.py"
    worker.write_bytes(b"image code")
    monkeypatch.setattr(launcher_app, "PROFILE_DIR", profile, raising=False)
    monkeypatch.setattr(jobs, "IMAGE_WORKER_PATH", str(worker), raising=False)
    monkeypatch.setattr(jobs, "IMAGE", "registry.example/launcher@sha256:" + "a" * 64)
    monkeypatch.setattr(launcher_app, "mutation_user", lambda _: None)
    monkeypatch.setattr(
        launcher,
        "inspection_manifest",
        lambda _: {"source": {"key": "example"}, "streams": [{"ordinal": 0}]},
    )
    monkeypatch.setattr(launcher, "reconcile", lambda _: None)
    monkeypatch.setattr(
        launcher, "status", lambda identifier: {"id": identifier, "state": "new"}
    )
    monkeypatch.setattr(
        launcher_app,
        "s3_client",
        lambda: SimpleNamespace(head_object=lambda **_: {"ETag": "fixture"}),
    )
    created = []
    monkeypatch.setattr(
        launcher, "create_run", lambda spec, _files: created.append(spec["id"])
    )

    def launch(existing, *, new_pass):
        monkeypatch.setattr(launcher, "active_run_for", lambda *_: existing)
        request = {"inspection_id": "a" * 20, "streams": [0]}
        if new_pass is not None:
            request["new_pass"] = new_pass
        return launcher_app.launch(None, launcher_app.LaunchRequest(**request))

    return launch, created


@pytest.mark.parametrize("new_pass", [None, False, True])
def test_first_launch_starts_a_run(launch_case, new_pass):
    """Start the first run for a selection with either button."""
    launch, created = launch_case
    result = launch(None, new_pass=new_pass)
    assert len(created) == 1
    assert result == {"id": created[0], "state": "new"}


@pytest.mark.parametrize("new_pass", [None, False, True])
def test_launch_resumes_an_active_run(launch_case, new_pass):
    """Never start a second pass while the selection still runs."""
    launch, created = launch_case
    active = {"id": "b" * 20, "state": "running"}
    assert launch(active, new_pass=new_pass) == active
    assert created == []


@pytest.mark.parametrize("state", ["ready_for_review", "failed"])
def test_repeat_launch_reopens_a_finished_run(launch_case, state):
    """Reopen the finished run when the request does not ask for a new pass."""
    launch, created = launch_case
    finished = {"id": "b" * 20, "state": state}
    assert launch(finished, new_pass=None) == finished
    assert launch(finished, new_pass=False) == finished
    assert created == []


@pytest.mark.parametrize("state", ["ready_for_review", "failed"])
def test_new_pass_starts_a_later_revision_after_a_finished_run(launch_case, state):
    """Start a separate run when the model or profile revision changed."""
    launch, created = launch_case
    result = launch({"id": "b" * 20, "state": state}, new_pass=True)
    assert len(created) == 1
    assert created[0] != "b" * 20
    assert result == {"id": created[0], "state": "new"}


def test_new_pass_with_an_unchanged_revision_reopens_the_finished_run(launch_case):
    """Return the finished run when nothing changed since its pass."""
    launch, created = launch_case
    launch(None, new_pass=False)
    identifier = created.pop()
    finished = {"id": identifier, "state": "ready_for_review"}
    assert launch(finished, new_pass=True) == finished
    assert created == []
