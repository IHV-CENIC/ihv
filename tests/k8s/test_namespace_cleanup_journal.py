"""Protect snapshot, deletion, and report ordering without cluster requests."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from kubernetes import client

from k8s.diagnostics.namespace_cleanup.cleanup_journal import CleanupJournal


@pytest.fixture
def resource() -> SimpleNamespace:
    """Provide the exact resource identity used for snapshot and deletion guards."""

    return SimpleNamespace(
        kind="Pod",
        metadata=SimpleNamespace(
            namespace="ns", name="pod", uid="uid-1", resource_version="rv-2"
        ),
    )


class Serializer:
    """Serialize local resource fixtures without a Kubernetes transport."""

    def sanitize_for_serialization(self, obj: Any) -> dict[str, Any]:
        """Keep identity and non-ASCII text visible in the snapshot contract."""

        return {"kind": obj.kind, "metadata": vars(obj.metadata), "unicode": "é"}


def test_snapshot_precedes_guarded_delete_and_success_log(
    tmp_path: Path, resource: SimpleNamespace, capsys: pytest.CaptureFixture[str]
) -> None:
    """Write a private snapshot before deletion and retain prior actions in the log."""

    prior = {"action": "prior"}
    journal = CleanupJournal(Serializer(), tmp_path, [prior])
    calls = []

    def delete(name: str, namespace: str, *, body: client.V1DeleteOptions) -> None:
        """Inspect local evidence and exact preconditions at the deletion boundary."""

        snapshot = tmp_path / "ns-pod-pod.json"
        assert snapshot.read_text() == json.dumps(
            Serializer().sanitize_for_serialization(resource), indent=2
        )
        assert snapshot.stat().st_mode & 0o777 == 0o600
        assert not (tmp_path / "actions.json").exists()
        assert (name, namespace) == ("pod", "ns")
        assert body.preconditions.uid == "uid-1"
        assert body.preconditions.resource_version == "rv-2"
        assert body.propagation_policy == "Background"
        calls.append(name)

    journal.remove(resource, delete)
    event = {
        "namespace": "ns",
        "kind": "Pod",
        "name": "pod",
        "uid": "uid-1",
        "action": "deleted",
    }
    assert calls == ["pod"]
    assert (tmp_path / "actions.json").read_text() == json.dumps([prior, event], indent=2)
    assert journal.action_count == 2
    assert capsys.readouterr().out == str(event) + "\n"


def test_failed_delete_keeps_snapshot_without_success_event(
    tmp_path: Path, resource: SimpleNamespace, capsys: pytest.CaptureFixture[str]
) -> None:
    """A failed request preserves the snapshot and does not alter the action log."""

    path = tmp_path / "actions.json"
    path.write_text('[{"action": "prior"}]')
    journal = CleanupJournal(Serializer(), tmp_path, [{"action": "prior"}])

    def delete(*args: Any, **kwargs: Any) -> None:
        """Fail after snapshot creation without contacting Kubernetes."""

        raise RuntimeError("delete failed")

    with pytest.raises(RuntimeError, match="delete failed"):
        journal.remove(resource, delete)
    assert (tmp_path / "ns-pod-pod.json").exists()
    assert path.read_text() == '[{"action": "prior"}]'
    assert journal.action_count == 1
    assert capsys.readouterr().out == ""


def test_snapshot_failure_prevents_delete(tmp_path: Path, resource: SimpleNamespace) -> None:
    """A missing output directory fails before dispatching a deletion request."""

    calls = []
    journal = CleanupJournal(Serializer(), tmp_path / "missing", [])
    with pytest.raises(FileNotFoundError):
        journal.remove(resource, lambda *args, **kwargs: calls.append(args))
    assert calls == []
    assert journal.action_count == 0


def test_record_preserves_patch_action_without_delete_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Record non-delete actions in order without printing a deletion message."""

    journal = CleanupJournal(Serializer(), tmp_path, [])
    event = {
        "namespace": "ns",
        "kind": "Service",
        "name": "service",
        "action": "selector and targetPort repaired",
    }
    journal.record(event)
    assert (tmp_path / "actions.json").read_text() == json.dumps([event], indent=2)
    assert journal.action_count == 1
    assert capsys.readouterr().out == ""


def test_log_failure_preserves_completed_delete_in_memory(
    tmp_path: Path, resource: SimpleNamespace, capsys: pytest.CaptureFixture[str]
) -> None:
    """A log-write failure follows deletion and append, but precedes success output."""

    (tmp_path / "actions.json").mkdir()
    calls = []
    journal = CleanupJournal(Serializer(), tmp_path, [])
    with pytest.raises(IsADirectoryError):
        journal.remove(resource, lambda *args, **kwargs: calls.append(args))
    assert calls == [("pod", "ns")]
    assert journal.action_count == 1
    assert (tmp_path / "ns-pod-pod.json").exists()
    assert capsys.readouterr().out == ""


def test_snapshot_serialization_failure_prevents_delete(
    tmp_path: Path, resource: SimpleNamespace
) -> None:
    """An invalid snapshot value fails before file creation or deletion."""

    resource.metadata.extra = object()
    calls = []
    journal = CleanupJournal(Serializer(), tmp_path, [])
    with pytest.raises(TypeError):
        journal.remove(resource, lambda *args, **kwargs: calls.append(args))
    assert calls == []
    assert list(tmp_path.iterdir()) == []
    assert journal.action_count == 0


@pytest.mark.parametrize(
    "missing",
    ["pod-status", "pod-metadata", "job-spec", "job-status", "job-metadata", "job-name"],
)
def test_cleanup_rejects_missing_required_observation(monkeypatch, missing):
    import runpy
    import sys
    from unittest.mock import Mock
    from kubernetes import client
    from k8s.diagnostics.namespace_cleanup import cleanup_journal

    pod = client.V1Pod(
        metadata=client.V1ObjectMeta(name="pod"), status=client.V1PodStatus(phase="Succeeded")
    )
    job = client.V1Job(
        metadata=client.V1ObjectMeta(name="job"),
        spec=client.V1JobSpec(template=client.V1PodTemplateSpec(), suspend=True),
        status=client.V1JobStatus(),
    )
    if missing == "pod-status":
        pod.status = None
    elif missing == "pod-metadata":
        pod.metadata = None
    elif missing == "job-spec":
        job.spec = None
    elif missing == "job-status":
        job.status = None
    elif missing == "job-metadata":
        job.metadata = None
    else:
        job.metadata.name = None
    journal = Mock()
    core = Mock()
    core.read_namespaced_pod.return_value = pod
    core.list_namespaced_pod.return_value.items = []
    monkeypatch.setattr(client, "CoreV1Api", lambda: core)
    monkeypatch.setattr(client, "AppsV1Api", Mock())
    batch = Mock()
    batch.read_namespaced_job.return_value = job
    monkeypatch.setattr(client, "BatchV1Api", lambda: batch)
    monkeypatch.setattr(client.Configuration, "set_default", lambda _: None)
    monkeypatch.setattr(cleanup_journal, "CleanupJournal", lambda *_: journal)
    monkeypatch.setattr(sys, "path", list(sys.path))
    with pytest.raises(AssertionError):
        runpy.run_path("k8s/diagnostics/namespace_cleanup/cleanup.py")
    expected = 0 if missing.startswith("pod-") else 7
    assert journal.remove.call_count == expected
    assert all(call.args[0] is pod for call in journal.remove.call_args_list)
    core.delete_namespaced_pod.assert_not_called()
    batch.delete_namespaced_job.assert_not_called()
