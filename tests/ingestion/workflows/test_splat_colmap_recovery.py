"""Verify split COLMAP stage recovery through the Kubernetes handoff."""

from datetime import datetime, timedelta, timezone
import json

import pytest

from ingestion.workflows import splat_colmap_recovery as recovery
from tests.support.k8s_manifest_support import pod_spec_of


class FakeCluster:
    """Expose deterministic Jobs and simulate one transient interruption."""

    def __init__(
        self,
        *,
        failure_reason: str = "Evicted",
        stall_gpu: bool = False,
        start_gpu_after: int | None = None,
    ) -> None:
        self.jobs = {}
        self.launched = []
        self.failure_reason = failure_reason
        self.failed_matching = False
        self.stall_gpu = stall_gpu
        self.stalled_job = ""
        self.start_gpu_after = start_gpu_after
        self.started_job = ""
        self.deleted = []

    def request(self, path, *, method="GET", payload=None, query=None, **kwargs):
        if path.endswith("/pods") and query["labelSelector"] == f"job-name={self.stalled_job}":
            return {"items": [_unstarted_gpu_pod(self.stalled_job, waited=905)]}
        if path.endswith("/pods") and query["labelSelector"] == f"job-name={self.started_job}":
            # The attempt completes after the owner has seen its started pod.
            [job] = [
                job for job in self.jobs.values() if job["metadata"]["uid"] == self.started_job
            ]
            job["status"]["conditions"] = [
                {"type": "Complete", "status": "True", "reason": "Succeeded"}
            ]
            return {
                "items": [
                    _started_gpu_pod(self.started_job, started_after=self.start_gpu_after)
                ]
            }
        if method == "DELETE":
            self.deleted.append((path, payload))
            self.jobs.pop(path)
            return {}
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
            if stage == "matches" and self.stall_gpu and not self.failed_matching:
                self.failed_matching = True
                self.stalled_job = metadata["name"]
                reason = ""
            if stage == "matches" and self.start_gpu_after is not None:
                self.failed_matching = True
                self.started_job = metadata["name"]
                reason = ""
            if stage == "matches" and not self.failed_matching:
                self.failed_matching = True
                reason = "BackoffLimitExceeded"
            document = {
                "metadata": {**metadata, "uid": metadata["name"], "resourceVersion": "1"},
                "status": {
                    "conditions": [
                        {
                            "type": "Complete" if reason == "Succeeded" else "Failed",
                            "status": "True",
                            "reason": reason,
                        }
                    ]
                    if reason
                    else []
                },
            }
            self.jobs[f"{path}/{metadata['name']}"] = document
            return document
        if path not in self.jobs:
            raise recovery.KubernetesApiError("GET", path, 404, "not found")
        return self.jobs[path]


def _unstarted_gpu_pod(job: str, *, waited: int, mounted_after: int | None = None) -> dict:
    """Return a scheduled GPU pod of ``job`` whose container has not started."""
    scheduled = datetime.now(timezone.utc) - timedelta(seconds=waited)

    def stamp(offset: int) -> str:
        return (scheduled + timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%SZ")

    conditions = [{"type": "PodScheduled", "status": "True", "lastTransitionTime": stamp(0)}]
    if mounted_after is not None:
        conditions.append(
            {
                "type": "PodReadyToStartContainers",
                "status": "True",
                "lastTransitionTime": stamp(mounted_after),
            }
        )
    return {
        "metadata": {"name": f"{job}-pod", "ownerReferences": [{"uid": job}]},
        "spec": {
            "nodeName": "test-gpu",
            "containers": [
                {"name": "colmap", "resources": {"limits": {"nvidia.com/gpu": "1"}}}
            ],
        },
        "status": {
            "phase": "Pending",
            "conditions": conditions,
            "containerStatuses": [
                {
                    "name": "colmap",
                    "restartCount": 0,
                    "state": {"waiting": {"reason": "ContainerCreating"}},
                }
            ],
        },
    }


def _started_gpu_pod(
    job: str, *, started_after: int, restarted_after: int | None = None
) -> dict:
    """Return a GPU pod of ``job`` whose main container started after scheduling.

    The pod became ready to start containers 40 seconds after scheduling. With
    ``restarted_after``, the running container replaced one that started first.
    """
    pod = _unstarted_gpu_pod(job, waited=2000, mounted_after=40)
    scheduled = datetime.fromisoformat(pod["status"]["conditions"][0]["lastTransitionTime"])

    def stamp(offset: int) -> str:
        return (scheduled + timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%SZ")

    status = pod["status"]
    status["phase"] = "Running"
    container = status["containerStatuses"][0]
    if restarted_after is None:
        container["state"] = {"running": {"startedAt": stamp(started_after)}}
    else:
        container["restartCount"] = 1
        container["state"] = {"running": {"startedAt": stamp(restarted_after)}}
        container["lastState"] = {"terminated": {"startedAt": stamp(started_after)}}
    return pod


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


def test_colmap_releases_a_gpu_attempt_that_never_starts(monkeypatch):
    """A match Job idle 900 seconds after scheduling is deleted and retried once."""
    cluster = FakeCluster(stall_gpu=True)
    clock = iter(range(0, 10**7, 60))
    monkeypatch.setattr(recovery.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(recovery.time, "sleep", lambda seconds: None)
    receipts = []
    recovery.run_colmap_phases(plan(), cluster, receipts.append)
    assert [stage for stage, _ in cluster.launched] == [
        "features",
        "matches",
        "matches",
        "mapping",
    ]
    [released] = [r for r in receipts if r.get("reason") == "GPUStartupIdle"]
    assert released["status"] == "failed"
    assert released["retryable"] is True
    startup = released["gpu_startup"]
    assert startup["pod"] == f"{cluster.stalled_job}-pod"
    assert startup["node"] == "test-gpu"
    assert 905 <= startup["waited_seconds"] < 915
    assert startup["mounts_ready_seconds"] is None
    [(path, body)] = cluster.deleted
    assert path.endswith(f"/jobs/{cluster.stalled_job}")
    assert body == {
        "propagationPolicy": "Background",
        "preconditions": {"uid": cluster.stalled_job, "resourceVersion": "1"},
    }


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("hard", ("hard_limit", 40.0)),
        ("soft", ("soft_limit", None)),
        ("init-finished", ("hard_limit", 40.0)),
        ("started", None),
        ("cpu-only", None),
        ("terminating", None),
        ("unscheduled", None),
    ],
)
def test_pod_startup_record_reads_only_unstarted_gpu_pods(change, expected):
    """Count init time as startup. Skip started, CPU-only, terminating, unscheduled pods."""
    pod = _unstarted_gpu_pod("job", waited=905, mounted_after=40)
    if change == "soft":
        pod = _unstarted_gpu_pod("job", waited=600)
    elif change == "init-finished":
        pod["status"]["initContainerStatuses"] = [
            {"name": "stage", "restartCount": 0, "state": {"terminated": {"exitCode": 0}}}
        ]
    elif change == "started":
        pod["status"]["containerStatuses"][0]["state"] = {"running": {}}
    elif change == "cpu-only":
        pod["spec"]["containers"][0]["resources"] = {"limits": {"cpu": "8"}}
    elif change == "terminating":
        pod["metadata"]["deletionTimestamp"] = "2026-12-12T23:00:00Z"
    elif change == "unscheduled":
        pod["status"]["conditions"] = []
    wait = recovery._pod_startup_record(pod, datetime.now(timezone.utc))
    if expected is None:
        assert wait is None
    else:
        assert (wait["state"], wait["mounts_ready_seconds"]) == expected


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("slow", ("soft_limit", 400.0, 40.0)),
        ("fast", ("within_budget", 100.0, 40.0)),
        ("restarted", ("soft_limit", 400.0, 40.0)),
        ("unstarted", None),
        ("cpu-only", None),
    ],
)
def test_started_gpu_record_measures_until_the_first_main_container_start(change, expected):
    """The wait ends at the earliest main-container start, including a restarted one."""
    pod = _started_gpu_pod("job", started_after=100 if change == "fast" else 400)
    if change == "restarted":
        pod = _started_gpu_pod("job", started_after=400, restarted_after=1200)
    elif change == "unstarted":
        pod = _unstarted_gpu_pod("job", waited=400)
    elif change == "cpu-only":
        pod["spec"]["containers"][0]["resources"] = {"limits": {"cpu": "8"}}
    record = recovery._started_gpu_record(pod)
    if expected is None:
        assert record is None
    else:
        assert (record["pod"], record["node"]) == ("job-pod", "test-gpu")
        assert (
            record["state"],
            record["waited_seconds"],
            record["mounts_ready_seconds"],
        ) == expected


@pytest.mark.parametrize(("started_after", "recorded"), [(400, True), (100, False)])
def test_colmap_records_a_gpu_attempt_that_started_after_the_soft_limit(
    monkeypatch, started_after, recorded
):
    """A match attempt that started late keeps its wait and mount delay in the receipt."""
    cluster = FakeCluster(start_gpu_after=started_after)
    clock = iter(range(0, 10**7, 60))
    monkeypatch.setattr(recovery.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(recovery.time, "sleep", lambda seconds: None)
    receipts = []
    recovery.run_colmap_phases(plan(), cluster, receipts.append)
    [matches] = [r for r in receipts if r["stage"] == "matches" and r["status"] == "complete"]
    if recorded:
        assert matches["gpu_startup"] == {
            "pod": f"{cluster.started_job}-pod",
            "node": "test-gpu",
            "state": "soft_limit",
            "waited_seconds": 400.0,
            "mounts_ready_seconds": 40.0,
        }
    else:
        assert "gpu_startup" not in matches
    assert cluster.deleted == []


class PodListClient:
    """Answer pod listings with fixed pods and record Job deletes."""

    def __init__(self, pods: list[dict], *, delete_status: int | None = None) -> None:
        self.pods = pods
        self.delete_status = delete_status
        self.deletes = []

    def request(self, path, *, method="GET", payload=None, query=None, **kwargs):
        if method == "DELETE":
            self.deletes.append(payload)
            if self.delete_status:
                raise recovery.KubernetesApiError(
                    "DELETE", path, self.delete_status, "conflict"
                )
            return {}
        return {"items": self.pods}


JOB = {"metadata": {"namespace": "test", "name": "job", "uid": "job", "resourceVersion": "7"}}


def test_release_skips_an_attempt_with_a_running_pod():
    """A running main container may write a checkpoint, so the attempt Job stays."""
    running = _unstarted_gpu_pod("job", waited=905)
    running["status"]["phase"] = "Running"
    running["status"]["containerStatuses"][0]["state"] = {"running": {}}
    client = PodListClient([])
    owned = [_unstarted_gpu_pod("job", waited=905), running]
    assert recovery._release_stalled_gpu(client, JOB, owned) is None
    assert client.deletes == []


def test_release_skips_the_delete_when_the_job_changed():
    """A 409 from the resource-version precondition waits for the next check."""
    client = PodListClient([], delete_status=409)
    owned = [_unstarted_gpu_pod("job", waited=905)]
    assert recovery._release_stalled_gpu(client, JOB, owned) is None
    assert client.deletes == [
        {
            "propagationPolicy": "Background",
            "preconditions": {"uid": "job", "resourceVersion": "7"},
        }
    ]


def test_colmap_phase_deadlines_keep_the_queue_wait_out_of_the_run():
    """Bound each phase run on its Pod, and add the queue wait only to the Job cap."""
    cluster = FakeCluster()
    custom = plan()
    custom["resources"] = {
        "features": {"deadline_seconds": 600, "scheduling_wait_seconds": 120}
    }
    recovery.run_colmap_phases(custom, cluster, lambda receipt: None)
    deadlines = {
        stage: (
            job["spec"]["activeDeadlineSeconds"],
            pod_spec_of(job)["activeDeadlineSeconds"],
        )
        for stage, job in cluster.launched
    }
    assert deadlines["features"] == (720, 600)
    assert deadlines["mapping"] == (28800 + 1800, 28800)


SPEC = {"guided_directions": ["view-02"], "holdout_directions": ["view-01", "view-02"]}


class PatchCluster(FakeCluster):
    """Complete every Job except an optional held ground-patch phase."""

    def __init__(self, *, hold: str = "") -> None:
        super().__init__()
        self.failed_matching = True
        self.hold = hold

    def request(self, path, *, method="GET", payload=None, query=None, **kwargs):
        if method == "POST":
            document = super().request(path, method=method, payload=payload, **kwargs)
            if payload["metadata"]["labels"]["ihv.cenic/stage"] == self.hold:
                document["status"]["conditions"] = [
                    {"type": "Failed", "status": "True", "reason": "BackoffLimitExceeded"}
                ]
            return document
        if path.endswith("/pods"):
            terminated = {"exitCode": recovery._GROUND_HOLD_EXIT, "reason": "Error"}
            owner = query["labelSelector"].split("=")[1]
            return {
                "items": [
                    {
                        "metadata": {"name": "worker", "ownerReferences": [{"uid": owner}]},
                        "status": {
                            "reason": None,
                            "containerStatuses": [
                                {"name": "colmap", "state": {"terminated": terminated}}
                            ],
                        },
                    }
                ]
            }
        return super().request(path, method=method, payload=payload, query=query, **kwargs)


def _env(job: dict) -> dict:
    return {item["name"]: item["value"] for item in pod_spec_of(job)["containers"][0]["env"]}


def test_colmap_runs_the_ground_patch_phases_after_mapping():
    """Run guided, triangulate, admit and screen on CPU when the plan has a patch spec."""
    cluster = PatchCluster()
    receipts = []
    result = recovery.run_colmap_phases(
        {**plan(), "ground_patch": SPEC}, cluster, receipts.append
    )
    stages = [stage for stage, _ in cluster.launched]
    assert stages == [
        "features",
        "matches",
        "mapping",
        "guided",
        "triangulate",
        "admit",
        "screen",
    ]
    identity = result["capture_identity"]
    patch = result["ground_patch"]
    root = f"/workspace/colmap-checkpoints/{identity}/patches/{patch['patch_id']}"
    assert patch == {"patch_id": patch["patch_id"], "root": root, "status": "admitted"}
    assert result["mapping_path"] == f"/workspace/colmap-checkpoints/{identity}/model"
    for stage, job in cluster.launched[3:]:
        env = _env(job)
        assert json.loads(env["COLMAP_PATCH_SPEC"]) == SPEC
        assert env["COLMAP_PATCH_ROOT"] == root
        assert env["COLMAP_MAPPING_ROOT"] == f"/workspace/colmap-checkpoints/{identity}"
        assert env["COLMAP_PHASE_OUTPUT"] == f"{root}/logs/{stage}-1"
        assert "nvidia.com/gpu" not in pod_spec_of(job)["containers"][0]["resources"]["limits"]
    assert receipts[-1]["output"] == f"{root}/screen"
    recovery.run_colmap_phases({**plan(), "ground_patch": SPEC}, cluster, receipts.append)
    assert len(cluster.launched) == 7


def test_colmap_patch_hold_ends_the_chain_without_a_failure():
    """Return a held patch, with its phase, when the runner exits with the hold status."""
    cluster = PatchCluster(hold="admit")
    receipts = []
    result = recovery.run_colmap_phases(
        {**plan(), "ground_patch": SPEC}, cluster, receipts.append
    )
    assert [stage for stage, _ in cluster.launched][3:] == ["guided", "triangulate", "admit"]
    assert result["ground_patch"]["status"] == "held"
    assert result["ground_patch"]["phase"] == "admit"
    assert receipts[-1]["status"] == "held"
    assert receipts[-1]["pods"][0]["containers"][0]["log_tail"]


def test_colmap_hold_status_applies_only_to_ground_patch_phases():
    """A mapping Job that exits with the hold status is still a failure."""
    cluster = PatchCluster(hold="mapping")
    with pytest.raises(RuntimeError, match="mapping"):
        recovery.run_colmap_phases({**plan(), "ground_patch": SPEC}, cluster, lambda r: None)


def test_colmap_patch_spec_changes_only_the_patch_identity():
    """Reuse the mapping Jobs for a second patch spec, and give its phases a new root."""
    cluster = PatchCluster()
    first = recovery.run_colmap_phases(
        {**plan(), "ground_patch": SPEC}, cluster, lambda r: None
    )
    other = {**SPEC, "admission_policy": {"minimum_training_views": 4}}
    second = recovery.run_colmap_phases(
        {**plan(), "ground_patch": other}, cluster, lambda r: None
    )
    assert first["capture_identity"] == second["capture_identity"]
    assert first["ground_patch"]["patch_id"] != second["ground_patch"]["patch_id"]
    stages = [stage for stage, _ in cluster.launched]
    assert stages.count("mapping") == 1
    assert stages.count("guided") == 2


@pytest.mark.parametrize(
    "spec",
    [
        {"guided_directions": ["view-02"]},
        {**SPEC, "holdout_directions": "view-01"},
        {**SPEC, "admission_policy": [3]},
        {**SPEC, "holdout_direction": ["view-01"]},
    ],
)
def test_colmap_rejects_an_invalid_patch_spec_before_submitting(spec):
    """Reject a patch spec without held-out directions, or with a wrong or unknown key."""
    cluster = PatchCluster()
    with pytest.raises(ValueError, match="ground_patch"):
        recovery.run_colmap_phases({**plan(), "ground_patch": spec}, cluster, lambda r: None)
    assert not cluster.launched


def test_colmap_hold_status_matches_the_phase_runner():
    """The owner reads a hold from the exit status that the phase runner gives."""
    from ingestion.workflows import splat_ground_phases

    assert recovery._GROUND_HOLD_EXIT == splat_ground_phases.HOLD_EXIT_CODE


class CollectedPatchCluster(PatchCluster):
    """Fail the held phase by the Job's Pod failure policy, after its Pod was deleted."""

    def request(self, path, *, method="GET", payload=None, query=None, **kwargs):
        if path.endswith("/pods"):
            return {"items": []}
        document = super().request(path, method=method, payload=payload, query=query, **kwargs)
        if method == "POST" and payload["metadata"]["labels"]["ihv.cenic/stage"] == self.hold:
            document["status"]["conditions"] = [
                {"type": "Failed", "status": "True", "reason": "PodFailurePolicy"}
            ]
        return document


def test_colmap_patch_hold_outlasts_the_deletion_of_its_pod():
    """Read a hold from the Job's failure reason when the cluster has deleted the Pod."""
    cluster = CollectedPatchCluster(hold="screen")
    result = recovery.run_colmap_phases(
        {**plan(), "ground_patch": SPEC}, cluster, lambda r: None
    )
    assert result["ground_patch"]["status"] == "held"
    assert result["ground_patch"]["phase"] == "screen"
    policies = {stage: job["spec"].get("podFailurePolicy") for stage, job in cluster.launched}
    hold = {"containerName": "colmap", "operator": "In", "values": [3]}
    handoff = {**hold, "values": [4]}
    assert {stage: policies[stage] for stage in ("features", "matches", "mapping")} == {
        "features": None,
        "matches": None,
        "mapping": {"rules": [{"action": "FailJob", "onExitCodes": handoff}]},
    }
    for stage in ("guided", "triangulate", "admit", "screen"):
        assert policies[stage] == {"rules": [{"action": "FailJob", "onExitCodes": hold}]}


class HandoffCluster(FakeCluster):
    """Hand off the first ``handoffs`` mapping attempts, then complete mapping.

    With ``collected``, the cluster has deleted each Pod, so only the Job's failure reason
    shows the handoff.
    """

    def __init__(self, handoffs: int, *, collected: bool = False) -> None:
        super().__init__()
        self.failed_matching = True
        self.handoffs = handoffs
        self.collected = collected
        self.mapping_jobs: list[str] = []

    def request(self, path, *, method="GET", payload=None, query=None, **kwargs):
        if method == "POST" and payload["metadata"]["labels"]["ihv.cenic/stage"] == "mapping":
            document = super().request(path, method=method, payload=payload, **kwargs)
            self.mapping_jobs.append(payload["metadata"]["name"])
            if len(self.mapping_jobs) <= self.handoffs:
                reason = "PodFailurePolicy" if self.collected else "BackoffLimitExceeded"
                document["status"]["conditions"] = [
                    {"type": "Failed", "status": "True", "reason": reason}
                ]
            return document
        if path.endswith("/pods"):
            if self.collected:
                return {"items": []}
            owner = query["labelSelector"].split("=")[1]
            terminated = {"exitCode": recovery._MAPPING_HANDOFF_EXIT, "reason": "Error"}
            container = {"name": "colmap", "state": {"terminated": terminated}}
            return {
                "items": [
                    {
                        "metadata": {"name": "worker", "ownerReferences": [{"uid": owner}]},
                        "status": {"reason": None, "containerStatuses": [container]},
                    }
                ]
            }
        return super().request(path, method=method, payload=payload, query=query, **kwargs)


def test_colmap_mapping_resumes_after_each_handoff():
    """Start a new mapping attempt after each handoff, and adopt all of them on a rerun."""
    cluster = HandoffCluster(2)
    receipts = []
    result = recovery.run_colmap_phases(plan(), cluster, receipts.append)
    mapping = [r for r in receipts if r["stage"] == "mapping" and r["status"] != "observing"]
    assert [(r["attempt"], r["status"]) for r in mapping] == [
        (1, "handed_off"),
        (2, "handed_off"),
        (3, "complete"),
    ]
    assert len(set(cluster.mapping_jobs)) == 3
    outputs = [_env(job)["COLMAP_PHASE_OUTPUT"] for stage, job in cluster.launched[2:]]
    assert [output.rsplit("/", 1)[1] for output in outputs] == [
        "mapping-1",
        "mapping-2",
        "mapping-3",
    ]
    assert (
        result["mapping_path"]
        == f"/workspace/colmap-checkpoints/{result['capture_identity']}/model"
    )
    recovery.run_colmap_phases(plan(), cluster, receipts.append)
    assert len(cluster.launched) == 5


@pytest.mark.parametrize("collected", [False, True])
def test_colmap_mapping_stops_after_its_handoff_limit(collected):
    """Fail the capture when mapping still hands off after the configured number of times."""
    cluster = HandoffCluster(9, collected=collected)
    custom = plan()
    custom["resources"] = {"mapping": {"handoffs": 1}}
    receipts = []
    with pytest.raises(RuntimeError, match="handed off 2 times"):
        recovery.run_colmap_phases(custom, cluster, receipts.append)
    assert len(cluster.mapping_jobs) == 2
    assert receipts[-1]["status"] == "handed_off"


def test_colmap_mapping_budget_sets_the_mapper_timeout_and_snapshots():
    """Stop the mapper 900 s before its 8-hour run deadline, and snapshot about 20 times."""
    cluster = HandoffCluster(0)
    recovery.run_colmap_phases({**plan(), "expected_images": 3000}, cluster, lambda r: None)
    jobs = dict(cluster.launched)
    env = _env(jobs["mapping"])
    assert env["COLMAP_MAPPER_TIMEOUT_SECONDS"] == "27900"
    assert env["COLMAP_SNAPSHOT_FRAMES_FREQ"] == "150"
    assert pod_spec_of(jobs["mapping"])["activeDeadlineSeconds"] == 28800
    for stage in ("features", "matches"):
        assert "COLMAP_MAPPER_TIMEOUT_SECONDS" not in _env(jobs[stage])
    job, _ = recovery._job(plan(), "ihv-cenic", "identity", "mapping", 1, "matched.db")
    assert _env(job)["COLMAP_SNAPSHOT_FRAMES_FREQ"] == "25"


def test_colmap_mapping_rejects_a_deadline_without_registration_time():
    """Refuse a mapping deadline that leaves no time to register images before the handoff."""
    cluster = HandoffCluster(0)
    custom = plan()
    custom["resources"] = {"mapping": {"deadline_seconds": 2700}}
    receipts = []
    with pytest.raises(ValueError, match="no registration interval"):
        recovery.run_colmap_phases(custom, cluster, receipts.append)
    assert [stage for stage, _ in cluster.launched] == ["features", "matches"]
    assert receipts[-1]["status"] == "placement_failed"


@pytest.mark.parametrize("handoffs", [-1, 1.5, True])
def test_colmap_rejects_an_invalid_handoff_limit(handoffs):
    """Reject a handoff limit that is not a nonnegative integer before any Job starts."""
    cluster = FakeCluster()
    custom = plan()
    custom["resources"] = {"mapping": {"handoffs": handoffs}}
    with pytest.raises(ValueError, match="handoffs"):
        recovery.run_colmap_phases(custom, cluster, lambda r: None)
    assert not cluster.launched


def test_colmap_handoff_status_matches_the_mapping_runner():
    """The owner reads a handoff from the exit status that the mapping runner gives."""
    from splat.scripts import colmap_mapping_handoff

    assert recovery._MAPPING_HANDOFF_EXIT == colmap_mapping_handoff.HANDOFF_EXIT
