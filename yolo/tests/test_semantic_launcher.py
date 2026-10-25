"""Contract and real FFmpeg checks for CVAT's video launcher."""

import os
import subprocess
from io import BytesIO
import json
from types import SimpleNamespace

import pytest

from yolo.semantic_launcher.contracts import (
    inspection_id,
    output_prefix,
    run_id,
    selected_streams,
    shards,
    validate_source_key,
)
from yolo.semantic_launcher.media import _extract_samples, _probe, _segment_frame_count
from yolo.semantic_launcher import postprocess

os.environ.setdefault("SEMANTIC_LAUNCHER_IMAGE", "test-launcher")
from yolo.semantic_launcher import controller  # noqa: E402
from yolo.semantic_launcher import app as launcher_app  # noqa: E402


def test_source_and_run_identity_is_stable_and_scoped():
    key = "IHV/SORTED/BLOCKS/P/2026-07-24/i360/20260724_161356_001/clip.insv"
    source = inspection_id(key, '"etag"', 100)
    revision = "a" * 64
    same = run_id(source, selected_streams([1, 0], [0, 1]), revision)
    assert same == run_id(source, (0, 1), revision)
    assert same != run_id(source, (0,), revision)
    assert same != run_id(source, (0, 1), "b" * 64)
    assert same != run_id(inspection_id(key, '"changed"', 100), (0, 1), revision)
    assert output_prefix(same).startswith("_cvat/semantic/selfservice/runs/")
    assert shards([9, 3]) == [
        {"stream": 0, "start": 0, "end": 4},
        {"stream": 0, "start": 4, "end": 8},
        {"stream": 0, "start": 8, "end": 9},
        {"stream": 1, "start": 0, "end": 3},
    ]


@pytest.mark.parametrize(
    "key",
    [
        "_cvat/private.mp4",
        "IHV/SORTED/../private.mp4",
        "IHV/SORTED/folder//clip.mp4",
        "IHV_UPLOAD/_unsorted/clip.txt",
        "IHV_UPLOAD/_unsorted/clip.mp4\n",
    ],
)
def test_invalid_source_paths_are_rejected(key):
    with pytest.raises(ValueError):
        validate_source_key(key)


def test_two_video_streams_and_sample_frames(tmp_path):
    source = tmp_path / "dual.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=64x64:rate=12:duration=3",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=64x64:rate=12:duration=3",
            "-map",
            "0:v:0",
            "-map",
            "1:v:0",
            "-c:v",
            "libx264",
            "-y",
            str(source),
        ],
        check=True,
    )
    probe = _probe(source)
    assert len([stream for stream in probe["streams"] if stream["codec_type"] == "video"]) == 2
    segment = tmp_path / "segment-000.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(source),
            "-map",
            "0:v:1",
            "-an",
            "-vf",
            "scale=1536:1536:flags=lanczos,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-y",
            str(segment),
        ],
        check=True,
    )
    count = _segment_frame_count(segment)
    assert count == 36
    samples = _extract_samples(segment, tmp_path, count)
    assert [index for index, _ in samples] == [9, 18, 27]
    assert all(path.stat().st_size > 0 for _, path in samples)
    for tail_frames in (1, 2):
        short = tmp_path / f"short-{tail_frames}.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(segment),
                "-frames:v",
                str(tail_frames),
                "-c:v",
                "libx264",
                "-y",
                str(short),
            ],
            check=True,
        )
        assert _segment_frame_count(short) == tail_frames
        assert [index for index, _ in _extract_samples(short, tmp_path, tail_frames)] == list(
            range(tail_frames)
        )


def test_existing_cvat_task_can_finish_async_import(monkeypatch):
    class Task:
        size = 0

        def get_meta(self):
            return type("Metadata", (), {"frames": [object(), object(), object()]})()

    task = Task()
    calls = 0

    def find(_client, _name):
        nonlocal calls
        calls += 1
        if calls == 2:
            task.size = 3
        return task

    monkeypatch.setattr(postprocess, "task_by_name", find)
    monkeypatch.setattr(postprocess.time, "sleep", lambda _seconds: None)
    assert postprocess.wait_task_ready(object(), "resumed", 3) is task
    assert calls == 2


def test_finished_run_is_not_restarted_after_job_ttl(monkeypatch):
    spec = {"streams": [0, 1]}
    controls = {"attempts": {"prepare": 1, "gpu": 1, "dirt": 1, "import": 1}}
    monkeypatch.setattr(controller, "load_run", lambda _identifier: (spec, controls, None))
    monkeypatch.setattr(
        controller,
        "result_manifest",
        lambda _identifier: {"status": "ready_for_review", "tasks": [{}, {}]},
    )
    monkeypatch.setattr(
        controller,
        "_create_job",
        lambda _job: pytest.fail("a finished run must not create another Job"),
    )
    monkeypatch.setattr(
        controller,
        "run_manifest",
        lambda _identifier: pytest.fail("a finished run must not load preparation"),
    )
    controller.reconcile("finished")


def test_active_selection_resumes_across_launcher_revisions(monkeypatch):
    spec = {"inspection_id": "inspection", "streams": [0, 1], "profile": "vineyard-11-v1"}
    cm = SimpleNamespace(
        metadata=SimpleNamespace(name="semantic-run-old", creation_timestamp=1),
        data={"spec.json": json.dumps(spec)},
    )
    monkeypatch.setattr(
        controller,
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


def test_completed_latest_selection_reopens_after_launcher_upgrade(monkeypatch):
    spec = {"inspection_id": "inspection", "streams": [0, 1], "profile": "vineyard-11-v1"}
    maps = [
        SimpleNamespace(
            metadata=SimpleNamespace(name=f"semantic-run-{name}", creation_timestamp=stamp),
            data={"spec.json": json.dumps(spec)},
        )
        for name, stamp in (("old", 1), ("new", 2))
    ]
    monkeypatch.setattr(
        controller,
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


def test_older_active_selection_wins_over_newer_completed_revision(monkeypatch):
    spec = {"inspection_id": "inspection", "streams": [0, 1], "profile": "vineyard-11-v1"}
    maps = [
        SimpleNamespace(
            metadata=SimpleNamespace(name=f"semantic-run-{name}", creation_timestamp=stamp),
            data={"spec.json": json.dumps(spec)},
        )
        for name, stamp in (("old", 1), ("new", 2))
    ]
    monkeypatch.setattr(
        controller,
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


def test_simultaneous_launch_uses_matching_config_maps(monkeypatch):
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

    monkeypatch.setattr(controller, "CORE", RacingCore())
    spec = {"id": "aaaaaaaaaaaaaaaaaaaa", "inspection_id": "inspection"}
    controls = controller.create_run(spec, {"worker.py": b"pinned"})
    assert controls["attempts"] == {"prepare": 1, "gpu": 1, "dirt": 1, "import": 1}


def test_simultaneous_job_create_accepts_existing_job(monkeypatch):
    existing = SimpleNamespace(
        metadata=SimpleNamespace(labels={"app.kubernetes.io/name": "semantic-launcher"}),
        spec=SimpleNamespace(
            template=SimpleNamespace(
                spec=SimpleNamespace(
                    containers=[SimpleNamespace(image="pinned", command=["run"], args=None)]
                )
            )
        ),
    )
    reads = iter((None, existing))
    monkeypatch.setattr(controller, "_get_job", lambda _name: next(reads))
    monkeypatch.setattr(
        controller,
        "BATCH",
        SimpleNamespace(
            create_namespaced_job=lambda *_args: (_ for _ in ()).throw(
                controller.ApiException(status=409)
            )
        ),
    )
    controller._create_job(
        {
            "metadata": {
                "name": "same-job",
                "labels": {"app.kubernetes.io/name": "semantic-launcher"},
            },
            "spec": {
                "template": {
                    "spec": {
                        "containers": [
                            {"name": "worker", "image": "pinned", "command": ["run"]}
                        ]
                    }
                }
            },
        }
    )


def test_completed_stage_survives_expired_job(monkeypatch):
    controls = {"attempts": {"gpu": 1}, "completed": {"gpu": 1}}
    monkeypatch.setattr(
        controller,
        "_job_state",
        lambda _name: pytest.fail("a sealed stage must not depend on its expired Job"),
    )
    assert controller._durable_stage_state("finished", "gpu", controls) == {
        "state": "complete"
    }


def test_failed_stage_stays_failed_after_job_ttl(monkeypatch):
    controls = {
        "attempts": {"gpu": 1},
        "failed": {"gpu": {"attempt": 1, "job": {"state": "failed", "error": "OOM"}}},
    }
    monkeypatch.setattr(
        controller,
        "_job_state",
        lambda _name: pytest.fail("an expired failed Job must not be restarted"),
    )
    assert controller._durable_stage_state("failed", "gpu", controls) == {
        "state": "failed",
        "error": "OOM",
    }


def test_expired_failed_stage_can_be_retried_from_cvat(monkeypatch):
    controls = {
        "parallelism": 2,
        "paused": False,
        "attempts": {"prepare": 1, "gpu": 1, "dirt": 1, "import": 1},
        "failed": {"gpu": {"attempt": 1, "job": {"state": "failed", "error": "OOM"}}},
    }
    cm = SimpleNamespace(metadata=SimpleNamespace(name="semantic-run-failed"), data={})
    saved = []
    monkeypatch.setattr(controller, "load_run", lambda _identifier: ({}, controls, cm))
    monkeypatch.setattr(controller, "_job_state", lambda _name: {"state": "queued"})
    monkeypatch.setattr(controller, "_get_job", lambda _name: None)
    monkeypatch.setattr(
        controller,
        "CORE",
        SimpleNamespace(
            replace_namespaced_config_map=lambda *_args: saved.append(cm.data.copy())
        ),
    )
    retried = controller.update_controls("failed", {"retry": "gpu"})
    assert retried["attempts"]["gpu"] == 2
    assert json.loads(saved[0]["controls.json"])["attempts"]["gpu"] == 2


def test_staff_without_active_owner_membership_cannot_open_launcher(monkeypatch):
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


def test_retry_reuses_sealed_stream_without_reimporting(monkeypatch):
    spec = {
        "id": "aaaaaaaaaaaaaaaaaaaa",
        "revision": "revision-1",
        "source": {"key": "IHV/SORTED/test.insv", "etag": '"etag"'},
    }
    manifest = {
        "source": spec["source"],
        "streams": [
            {
                "source_video_ordinal": stream,
                "segments": [{"samples": [{"key": f"{stream}.png"}]}],
            }
            for stream in (0, 1)
        ],
    }
    sealed_task = {"stream": 0, "task_id": 42, "frames": 1}
    seal = {
        "status": "complete",
        "revision": spec["revision"],
        "source_etag": spec["source"]["etag"],
        "task": sealed_task,
    }
    lookups = []

    class Client:
        organization_slug = None

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    def get_json(_s3, key):
        if key.endswith("/manifest.json"):
            return manifest
        if key.endswith("/stream0-import.json"):
            return seal
        return None

    def task_by_name(_client, name):
        lookups.append(name)
        if "stream0" in name:
            return SimpleNamespace(id=42, size=1)
        assert name.endswith("stream1-review")
        assert len(lookups) == 2
        raise RuntimeError("stop after proving sealed stream was skipped")

    def put_json(_s3, key, _data):
        assert key.endswith("/verified.json"), "partial result must stay hidden"

    monkeypatch.setenv("RUN_SPEC_JSON", json.dumps(spec))
    monkeypatch.setattr(postprocess, "s3_client", lambda: object())
    monkeypatch.setattr(postprocess, "get_json", get_json)
    monkeypatch.setattr(postprocess.candidates, "verify_all", lambda *_args: {"streams": []})
    monkeypatch.setattr(postprocess, "put_json", put_json)
    monkeypatch.setattr(postprocess, "cvat_client", Client)
    monkeypatch.setattr(
        postprocess, "create_task", lambda *_args: pytest.fail("sealed stream reimported")
    )
    monkeypatch.setattr(postprocess, "task_by_name", task_by_name)
    with pytest.raises(RuntimeError, match="stop after proving"):
        postprocess.import_review()


@pytest.mark.parametrize("stage", ["inspection", "prepare", "gpu", "dirt", "import"])
def test_generated_job_model_preserves_complete_manifest(monkeypatch, stage):
    from kubernetes import client
    from yolo.semantic_launcher import jobs

    spec = {
        "id": "a" * 20,
        "launcher_image": "pinned-launcher",
        "gpu_image": "pinned-gpu",
        "segment_counts": [3, 2],
        "model_etag": "model-etag",
        "runtime_etag": "runtime-etag",
    }
    manifests = {
        "inspection": lambda: jobs.inspection_job("inspect", {"key": "clip.mp4"}, "identity"),
        "prepare": lambda: jobs.prepare_job("prepare", spec),
        "gpu": lambda: jobs.gpu_job("gpu", spec, 2),
        "dirt": lambda: jobs.dirt_job("dirt", spec, [3, 2]),
        "import": lambda: jobs.import_job("import", spec, spec["id"]),
    }
    manifest = manifests[stage]()
    sent = []
    monkeypatch.setattr(controller, "_get_job", lambda _: None)
    monkeypatch.setattr(
        controller,
        "BATCH",
        SimpleNamespace(create_namespaced_job=lambda namespace, body: sent.append(body)),
    )
    controller._create_job(manifest)
    assert isinstance(sent[0], client.V1Job)
    assert client.ApiClient().sanitize_for_serialization(sent[0]) == manifest


def test_job_without_status_stays_running(monkeypatch):
    from kubernetes import client

    job = client.V1Job(spec=client.V1JobSpec(template=client.V1PodTemplateSpec()))
    monkeypatch.setattr(controller, "_get_job", lambda _: job)
    assert controller._job_state("new-job") == {
        "state": "running",
        "name": "new-job",
        "active": 0,
        "succeeded": 0,
        "failed": 0,
        "completions": 1,
        "parallelism": 0,
    }


@pytest.mark.parametrize("missing", ["data", "metadata", "name"])
def test_invalid_saved_run_blocks_control_write(monkeypatch, missing):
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
        controller,
        "CORE",
        SimpleNamespace(
            read_namespaced_config_map=lambda *_: cm,
            replace_namespaced_config_map=lambda *args: writes.append(args),
        ),
    )
    with pytest.raises(ValueError):
        controller.update_controls("test", {"paused": True})
    assert not writes


def test_yolo_without_observed_status_stays_starting(monkeypatch):
    from kubernetes import client
    from yolo.semantic_launcher import yolo_control

    deployment = client.V1Deployment(
        spec=client.V1DeploymentSpec(
            selector=client.V1LabelSelector(), template=client.V1PodTemplateSpec(), replicas=1
        )
    )
    monkeypatch.setattr(
        yolo_control, "APPS", SimpleNamespace(read_namespaced_deployment=lambda *_: deployment)
    )
    monkeypatch.setattr(yolo_control, "staged_model", lambda _: None)
    monkeypatch.setattr(
        controller,
        "CORE",
        SimpleNamespace(
            list_namespaced_pod=lambda *args, **kwargs: client.V1PodList(
                items=[client.V1Pod()]
            )
        ),
    )
    state = yolo_control.status("semantic")
    assert state["state"] == "starting"
    assert state["ready"] == 0


def test_generated_job_request_reaches_transport_with_auth_and_complete_body(monkeypatch):
    from kubernetes import client
    from yolo.semantic_launcher import jobs

    class CapturedRequest(Exception):
        pass

    captured = []
    configuration = client.Configuration(host="https://cluster.invalid")
    configuration.api_key["BearerToken"] = "Bearer synthetic-token"
    api = client.ApiClient(configuration)

    def request(method, url, **kwargs):
        captured.append((method, url, kwargs))
        raise CapturedRequest

    monkeypatch.setattr(api.rest_client, "request", request)
    monkeypatch.setattr(controller, "BATCH", client.BatchV1Api(api))
    monkeypatch.setattr(controller, "_get_job", lambda _: None)
    manifest = jobs.inspection_job("inspect", {"key": "clip.mp4"}, "identity")
    with pytest.raises(CapturedRequest):
        controller._create_job(manifest)
    method, url, kwargs = captured[0]
    assert method == "POST"
    assert url == f"https://cluster.invalid/apis/batch/v1/namespaces/{jobs.NAMESPACE}/jobs"
    assert kwargs["body"] == manifest
    assert kwargs["headers"]["authorization"] == "Bearer synthetic-token"
