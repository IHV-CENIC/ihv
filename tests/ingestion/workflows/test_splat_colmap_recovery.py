"""Verify split COLMAP stage recovery through the Kubernetes handoff."""

import pytest

from ingestion.workflows import splat_colmap_recovery as recovery
from tests.support.k8s_manifest_support import pod_spec_of


class FakeCluster:
    """Expose deterministic Jobs and simulate one transient interruption."""

    def __init__(self, *, failure_reason: str = "Evicted") -> None:
        self.jobs = {}
        self.launched = []
        self.failure_reason = failure_reason
        self.failed_matching = False

    def request(self, path, *, method="GET", payload=None, query=None, **kwargs):
        if path.endswith("/pods"):
            return {
                "items": [
                    {
                        "metadata": {
                            "name": "worker",
                            "ownerReferences": [{"uid": query["labelSelector"].split("=")[1]}],
                        },
                        "status": {
                            "reason": self.failure_reason,
                            "containerStatuses": [
                                {"name": "colmap", "state": {"terminated": {"exitCode": 1}}}
                            ],
                        },
                    }
                ]
            }
        if path.endswith("/log"):
            return "checkpoint or runtime diagnostics"
        if method == "POST":
            metadata = payload["metadata"]
            stage = metadata["labels"]["ihv.cenic/stage"]
            self.launched.append((stage, payload))
            reason = "Succeeded"
            if stage == "matches" and not self.failed_matching:
                self.failed_matching = True
                reason = "BackoffLimitExceeded"
            document = {
                "metadata": {**metadata, "uid": metadata["name"]},
                "status": {
                    "conditions": [
                        {
                            "type": "Complete" if reason == "Succeeded" else "Failed",
                            "status": "True",
                            "reason": reason,
                        }
                    ]
                },
            }
            self.jobs[f"{path}/{metadata['name']}"] = document
            return document
        if path not in self.jobs:
            raise recovery.KubernetesApiError("GET", path, 404, "not found")
        return self.jobs[path]


def plan():
    """Provide a digest-pinned input contract with explicit prewarmed match nodes."""
    return {
        "request_id": "test-capture",
        "prepared_id": "a" * 64,
        "workspace_claim": "test-workspace",
        "input_path": "prepared/test",
        "expected_images": 12,
        "image": "registry.example/colmap@sha256:" + "b" * 64,
        "preset": "balanced_video",
        "gpu_nodes": ["test-gpu"],
    }


def test_colmap_retry_resumes_matching_without_repeating_features():
    """Retry an evicted match stage once without new feature work, and reuse finished Jobs."""
    cluster = FakeCluster()
    receipts = []
    result = recovery.run_colmap_phases(plan(), cluster, receipts.append)
    assert [stage for stage, _ in cluster.launched] == [
        "features",
        "matches",
        "matches",
        "mapping",
    ]
    decisions = [receipt for receipt in receipts if receipt["status"] != "observing"]
    assert [(r["stage"], r["status"]) for r in decisions] == [
        ("features", "complete"),
        ("matches", "failed"),
        ("matches", "complete"),
        ("mapping", "complete"),
    ]
    assert decisions[1]["retryable"] is True
    assert "checkpoint or runtime diagnostics" in str(decisions[1]["pods"])
    assert result["mapping_path"].endswith("/model")
    recovery.run_colmap_phases(plan(), cluster, receipts.append)
    assert len(cluster.launched) == 4
    for stage, job in cluster.launched:
        container = pod_spec_of(job)["containers"][0]
        assert ("nvidia.com/gpu" in container["resources"]["limits"]) == (stage == "matches")
        if stage == "matches":
            assert container["imagePullPolicy"] == "Never"


def test_colmap_validation_failure_preserves_receipt_and_stops():
    """Stop on a stage failure that is not an interruption and record it as not retryable."""
    cluster = FakeCluster(failure_reason="Error")
    receipts = []
    with pytest.raises(RuntimeError, match="matches"):
        recovery.run_colmap_phases(plan(), cluster, receipts.append)
    assert [stage for stage, _ in cluster.launched] == ["features", "matches"]
    assert not receipts[-1]["retryable"]


def test_colmap_rejects_unpinned_runtime_before_submitting():
    """Reject a COLMAP image without a digest pin before any Job is submitted."""
    cluster = FakeCluster()
    invalid = {**plan(), "image": "registry.example/colmap:latest"}
    with pytest.raises(ValueError, match="digest"):
        recovery.run_colmap_phases(invalid, cluster, lambda receipt: None)
    assert not cluster.launched


def test_colmap_transport_retry_adopts_created_job(monkeypatch):
    """A dropped create response must not start a second attempt."""
    cluster = FakeCluster()
    request = cluster.request
    lost = False

    def drop_response(path, **kwargs):
        nonlocal lost
        if kwargs.get("method") == "POST" and path.endswith("/jobs") and lost:
            name = kwargs["payload"]["metadata"]["name"]
            if f"{path}/{name}" in cluster.jobs:
                raise recovery.KubernetesApiError("POST", path, 409, "already exists")
        response = request(path, **kwargs)
        if kwargs.get("method") == "POST" and not lost:
            lost = True
            raise TimeoutError("response lost after creation")
        return response

    monkeypatch.setattr(cluster, "request", drop_response)
    monkeypatch.setattr(recovery.time, "sleep", lambda seconds: None)
    recovery.run_colmap_phases(plan(), cluster, lambda receipt: None)
    assert [stage for stage, _ in cluster.launched].count("features") == 1


def test_colmap_gpu_placement_names_the_colmap_phase(monkeypatch):
    """GPU matching uses the COLMAP phase, so a training capacity limit cannot block it."""
    calls = []
    real = recovery.constrain_job_nodes

    def record(job, **kwargs):
        calls.append(kwargs)
        return real(job, **kwargs)

    monkeypatch.setattr(recovery, "constrain_job_nodes", record)
    recovery.run_colmap_phases(plan(), FakeCluster(), lambda receipt: None)
    assert calls
    assert all(call["gpu_process"] == "video-splat-gpu" for call in calls)
    assert all(call["phase"] == "colmap" for call in calls)
