"""Protect asynchronous CVAT imports and sealed-stream reuse."""

import json
from types import SimpleNamespace

import pytest
from vision.cvat.semantic_launcher import postprocess, review_tasks


def test_existing_cvat_task_can_finish_async_import(monkeypatch):
    """Wait for an existing asynchronous CVAT import to expose all frames."""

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

    monkeypatch.setattr(review_tasks, "task_by_name", find)
    monkeypatch.setattr(review_tasks.time, "sleep", lambda _seconds: None)
    assert review_tasks.wait_task_ready(object(), "resumed", 3) is task
    assert calls == 2


def test_retry_reuses_sealed_stream_without_reimporting(monkeypatch):
    """Reuse a sealed stream during retry without creating another CVAT import."""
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
    monkeypatch.setattr(postprocess, "read_optional_json", get_json)
    monkeypatch.setattr(postprocess.candidates, "verify_all", lambda *_args: {"streams": []})
    monkeypatch.setattr(postprocess, "put_json", put_json)
    monkeypatch.setattr(review_tasks, "cvat_client", Client)
    monkeypatch.setattr(
        review_tasks, "create_task", lambda *_args: pytest.fail("sealed stream reimported")
    )
    monkeypatch.setattr(review_tasks, "task_by_name", task_by_name)
    with pytest.raises(RuntimeError, match="stop after proving"):
        postprocess.import_review()
