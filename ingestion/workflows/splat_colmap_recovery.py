"""Run and observe split COLMAP Jobs for one prepared Splat capture."""

from __future__ import annotations

import json
import math
import os
import re
import time
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any, NamedTuple
from urllib.error import URLError

from ingestion.kubernetes.kubernetes_job_identity import (
    bounded_kubernetes_job_name,
    kubernetes_stage_labels,
)
from ingestion.kubernetes.kubernetes_job_manifest import (
    build_kubernetes_job_manifest,
    kubernetes_job_resources,
)
from ingestion.workflows.splat_capture_planning import content_id
from ingestion.workflows.splat_execution_budget import (
    GpuStartupWait,
    api_time,
    mapping_budget_within,
    pod_startup_wait,
)
from k8s.nodes.cluster_node_exclusions import constrain_job_nodes
from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient

_PHASES = ("features", "matches", "mapping")
# The phases of a ground patch on the accepted model, all on CPU.
_GROUND_PHASES = ("guided", "triangulate", "admit", "screen")
_DEFAULTS = {
    "features": (8, "32Gi", 7200, "features.db"),
    "matches": (4, "24Gi", 5400, "matched.db"),
    "mapping": (8, "48Gi", 28800, "model"),
    # With 8 CPUs on B North the ground phases took 216, 97, 19 and 3 s on December 17.
    # The runner stops a triangulation after 3600 s.
    "guided": (8, "16Gi", 3600, "guided"),
    "triangulate": (8, "16Gi", 5400, "triangulate"),
    "admit": (4, "16Gi", 3600, "admit"),
    "screen": (2, "8Gi", 1800, "screen"),
}
# splat_ground_phases.HOLD_EXIT_CODE. We do not import the runner and its NumPy stages here.
_GROUND_HOLD_EXIT = 3
# colmap_mapping_handoff.HANDOFF_EXIT: the mapper used its budget and saved its best snapshot.
_MAPPING_HANDOFF_EXIT = 4
# Default number of mapping handoffs. Each one must register more images than the last.
_MAPPING_HANDOFFS = 3
# The keys of a patch spec that the runner reads, with their JSON types.
_GROUND_SPEC_TYPES = {
    "guided_directions": list,
    "holdout_directions": list,
    "guided_policy": dict,
    "admission_policy": dict,
    "audit_policy": dict,
    "name_pattern": str,
}
_INTERRUPTED = {"Evicted", "NodeLost", "Shutdown", "Preempted", "UnexpectedAdmissionError"}
# Job-level reason for an attempt deleted because its GPU sat idle before any container ran.
_GPU_STARTUP_RELEASE = "GPUStartupIdle"
_GPU_CHECK_SECONDS = 30
# Default queue allowance. Each phase deadline bounds only its run, from the Pod's start.
_SCHEDULING_WAIT_SECONDS = 1800


class _GroundPatch(NamedTuple):
    """One patch spec under a capture identity, and the root of its phase folders."""

    patch_id: str
    root: str
    spec: Mapping[str, Any]


def _check_ground_patch(spec: Any) -> None:
    """Reject a patch spec that the phase runner cannot read, before any Job starts."""
    if not isinstance(spec, dict):
        raise ValueError("ground_patch must be a JSON object")
    unknown = sorted(set(spec) - set(_GROUND_SPEC_TYPES))
    if unknown:
        raise ValueError(f"ground_patch has unknown keys: {unknown}")
    if not spec.get("holdout_directions"):
        raise ValueError("ground_patch must name its holdout_directions")
    for key, kind in _GROUND_SPEC_TYPES.items():
        if key in spec and not isinstance(spec[key], kind):
            raise ValueError(f"ground_patch {key} must be a JSON {kind.__name__}")
    for key in ("guided_directions", "holdout_directions"):
        if not all(isinstance(name, str) and name for name in spec.get(key, [])):
            raise ValueError(f"ground_patch {key} must list direction names")


def _check_plan(plan: Mapping[str, Any]) -> None:
    """Reject incomplete input and placement contracts before submitting work."""
    if not re.fullmatch(r".+@sha256:[0-9a-f]{64}", plan["image"]):
        raise ValueError("COLMAP image must be pinned by digest")
    if not re.fullmatch(r"[0-9a-f]{64}", plan["prepared_id"]):
        raise ValueError("prepared_id must be the SHA-256 of the prepared input manifest")
    path = PurePosixPath(plan["input_path"])
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError("input_path must be relative to the capture workspace")
    if type(plan["expected_images"]) is not int or plan["expected_images"] < 1:
        raise ValueError("expected_images must be a positive integer")
    pairs = plan.get("min_verified_pairs", 1)
    if type(pairs) is not int or pairs < 1:
        raise ValueError("min_verified_pairs must be a positive integer")
    if not plan.get("gpu_nodes") or not isinstance(plan["gpu_nodes"], list):
        raise ValueError("Supply a pool with the pinned match image already warmed")
    if not plan["request_id"] or not plan["preset"] or not plan["workspace_claim"]:
        raise ValueError("Supply a request ID, COLMAP preset, and workspace claim")
    if "ground_patch" in plan:
        _check_ground_patch(plan["ground_patch"])


def _job(
    plan: Mapping[str, Any],
    namespace: str,
    identity: str,
    stage: str,
    attempt: int,
    previous: str,
    patch: _GroundPatch | None = None,
) -> tuple[dict[str, Any], str]:
    """Assemble the native phase command with a deterministic attempt name and output path.

    A ground-patch phase reads the capture's mapping root and writes under the patch root.
    """
    cpu, memory, deadline, artifact = _DEFAULTS[stage]
    overrides = plan.get("resources", {}).get(stage, {})
    cpu = int(overrides.get("cpu", cpu))
    memory = str(overrides.get("memory", memory))
    deadline = int(overrides.get("deadline_seconds", deadline))
    wait = int(overrides.get("scheduling_wait_seconds", _SCHEDULING_WAIT_SECONDS))
    scratch = str(overrides.get("scratch", "30Gi"))
    if cpu < 1 or deadline < 1:
        raise ValueError(f"{stage} requires positive CPU and deadline values")
    gpu = stage == "matches"
    checkpoints = f"/workspace/colmap-checkpoints/{identity}"
    contract, logs, output = f"{identity}:{stage}:{attempt}", checkpoints, checkpoints
    if patch is not None:
        contract = f"{identity}:{patch.patch_id}:{stage}:{attempt}"
        logs, output = f"{patch.root}/logs", patch.root
    name = bounded_kubernetes_job_name(
        f"splat-{stage}", plan["request_id"], hash_value=contract
    )
    directory = f"{logs}/{stage}-{attempt}"
    env = {
        "WORK_DIR": "/scratch",
        "COLMAP_PRESET": plan["preset"],
        "COLMAP_CAMERA_PARAMS": plan.get("camera_params", ""),
        "COLMAP_GPU_COUNT": "1" if gpu else "0",
        "COLMAP_MAPPER_NUM_THREADS": str(cpu),
        "COLMAP_PHASE_THREADS": str(cpu),
        "COLMAP_EXPECTED_IMAGES": str(plan["expected_images"]),
        "COLMAP_PREPARED_ID": plan["prepared_id"],
        "COLMAP_REQUEST_ID": plan["request_id"],
        "COLMAP_INPUT": f"/workspace/{plan['input_path']}",
        "COLMAP_PHASE_OUTPUT": directory,
        "COLMAP_PHASE_PREVIOUS": previous,
        "COLMAP_MIN_VERIFIED_PAIRS": str(plan.get("min_verified_pairs", 1)),
        "COLMAP_IMAGE": plan["image"],
    }
    if not gpu:
        env["NVIDIA_VISIBLE_DEVICES"] = "void"
    if stage == "mapping":
        # The mapper stops inside the run deadline and leaves time to hand off its snapshot.
        budget = mapping_budget_within(deadline)
        env["COLMAP_MAPPER_TIMEOUT_SECONDS"] = str(budget["mapper_timeout_seconds"])
        snapshot_frames = max(25, math.ceil(plan["expected_images"] / 20))
        env["COLMAP_SNAPSHOT_FRAMES_FREQ"] = str(
            overrides.get("snapshot_frames", snapshot_frames)
        )
    if patch is not None:
        env["COLMAP_MAPPING_ROOT"] = checkpoints
        env["COLMAP_PATCH_ROOT"] = patch.root
        env["COLMAP_PATCH_SPEC"] = json.dumps(patch.spec, sort_keys=True)
    container = {
        "name": "colmap",
        "image": plan["image"],
        "imagePullPolicy": "Never" if gpu else "IfNotPresent",
        "command": ["bash", "/opt/splat/bin/run_colmap_phase.sh", stage],
        "env": [{"name": key, "value": value} for key, value in env.items()],
        "resources": kubernetes_job_resources(
            cpu=str(cpu),
            memory=memory,
            ephemeral_request=scratch,
            ephemeral_limit=scratch,
            gpu="1" if gpu else None,
        ),
        "volumeMounts": [
            {"name": mount, "mountPath": f"/{mount}"} for mount in ("workspace", "scratch")
        ],
    }
    job = build_kubernetes_job_manifest(
        name=name,
        namespace=namespace,
        labels=kubernetes_stage_labels("splat-colmap", identity, plan["request_id"], stage),
        active_deadline_seconds=deadline,
        scheduling_wait_seconds=wait,
        containers=[container],
        volumes=[
            {
                "name": "workspace",
                "persistentVolumeClaim": {"claimName": plan["workspace_claim"]},
            },
            {"name": "scratch", "emptyDir": {"sizeLimit": scratch}},
        ],
        node_selector={
            "kubernetes.io/os": "linux",
            "kubernetes.io/arch": "amd64",
            "topology.kubernetes.io/region": plan.get("region", "us-west"),
        },
    )
    metadata = job["metadata"]
    metadata["annotations"] = {"ihv.cenic/colmap-contract": contract}
    policy_exit = _GROUND_HOLD_EXIT if patch is not None else None
    if stage == "mapping":
        policy_exit = _MAPPING_HANDOFF_EXIT
    if policy_exit is not None:
        # The Job keeps a hold or a handoff as its failure reason after the Pod is deleted.
        job["spec"]["podFailurePolicy"] = {
            "rules": [
                {
                    "action": "FailJob",
                    "onExitCodes": {
                        "containerName": "colmap",
                        "operator": "In",
                        "values": [policy_exit],
                    },
                }
            ]
        }
    pod = job["spec"]["template"]["spec"]
    pod["imagePullSecrets"] = [{"name": plan.get("image_pull_secret", "gitlab-registry-push")}]
    pod["automountServiceAccountToken"] = False
    return constrain_job_nodes(
        job,
        profiles=["dagster-runs"],
        gpu_process="video-splat-gpu",
        phase="colmap",
        eligible_nodes=plan["gpu_nodes"] if gpu else plan.get("cpu_nodes"),
    ), f"{output}/{artifact}"


def _request(client: KubernetesServiceAccountClient, path: str, **kwargs: Any) -> Any:
    """Retry temporary API responses without repeating the underlying compute Job."""
    for retry in range(4):
        try:
            return client.request(path, **kwargs)
        except (KubernetesApiError, URLError, TimeoutError) as error:
            if isinstance(error, KubernetesApiError) and error.status_code not in {
                408,
                429,
                500,
                502,
                503,
                504,
            }:
                raise
            if retry == 3:
                raise
            time.sleep(2**retry)


def _requests_gpu(spec: Mapping[str, Any]) -> bool:
    """Return whether a pod spec asks for at least one NVIDIA GPU."""
    return any(
        float(container.get("resources", {}).get(kind, {}).get("nvidia.com/gpu", 0) or 0) > 0
        for container in spec.get("containers", []) + spec.get("initContainers", [])
        for kind in ("limits", "requests")
    )


def _main_container_started(status: Mapping[str, Any]) -> bool:
    """Return whether a main container runs, ran, or restarted, ignoring init containers."""
    for container in status.get("containerStatuses", []):
        state = container.get("state", {})
        if (
            container.get("restartCount")
            or "running" in state
            or "terminated" in state
            or "terminated" in container.get("lastState", {})
        ):
            return True
    return False


def _pod_startup_record(pod: Mapping[str, Any], now: datetime) -> dict[str, Any] | None:
    """Measure a scheduled GPU pod before its first main container starts.

    Returns:
        The pod, node, idle state, seconds since scheduling, and seconds until the pod was
        ready to start containers (``None`` while it is not). ``None`` for every other pod.
    """
    metadata, spec, status = pod["metadata"], pod.get("spec", {}), pod.get("status", {})
    if status.get("phase") != "Pending" or metadata.get("deletionTimestamp"):
        return None
    if not _requests_gpu(spec) or _main_container_started(status):
        return None
    wait = pod_startup_wait(status, now=now)
    return None if wait is None else _startup_record(pod, wait)


def _started_gpu_record(pod: Mapping[str, Any]) -> dict[str, Any] | None:
    """Measure a GPU pod from scheduling until its first main container started.

    Returns:
        The record of :func:`_pod_startup_record`, measured at the earliest main-container
        start. ``None`` for CPU pods and for pods without a started main container.
    """
    spec, status = pod.get("spec", {}), pod.get("status", {})
    starts = [
        api_time(run["startedAt"])
        for container in status.get("containerStatuses", [])
        for run in (
            container.get("state", {}).get("running"),
            container.get("state", {}).get("terminated"),
            container.get("lastState", {}).get("terminated"),
        )
        if run and run.get("startedAt")
    ]
    if not starts or not _requests_gpu(spec):
        return None
    wait = pod_startup_wait(status, now=min(starts))
    return None if wait is None else _startup_record(pod, wait)


def _startup_record(pod: Mapping[str, Any], wait: GpuStartupWait) -> dict[str, Any]:
    """Name the pod and node of a measured startup wait."""
    return {
        "pod": pod["metadata"]["name"],
        "node": pod.get("spec", {}).get("nodeName"),
        "state": wait.state,
        "waited_seconds": wait.waited_seconds,
        "mounts_ready_seconds": wait.mounts_ready_seconds,
    }


def _owned_pods(
    client: KubernetesServiceAccountClient, job: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """List the pods that the exact Job attempt controls."""
    metadata = job["metadata"]
    listed = _request(
        client,
        f"/api/v1/namespaces/{metadata['namespace']}/pods",
        query={"labelSelector": f"job-name={metadata['name']}"},
    )
    return [
        pod
        for pod in listed.get("items", [])
        if any(
            ref.get("uid") == metadata["uid"]
            for ref in pod["metadata"].get("ownerReferences", [])
        )
    ]


def _release_stalled_gpu(
    client: KubernetesServiceAccountClient,
    job: Mapping[str, Any],
    owned: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Delete the exact attempt when its GPU pod reaches the hard idle limit unstarted.

    No pod of the attempt may run a main container, so no checkpoint is in progress. The
    workspace claim keeps every earlier output. UID and resource-version preconditions skip
    the delete when the Job changed after it was read, and the next check reads it again.
    The caller treats the returned condition as an interruption and submits the next attempt.
    ``owned`` holds the attempt's pods from one listing.
    """
    metadata = job["metadata"]
    namespace, name, uid = metadata["namespace"], metadata["name"], metadata["uid"]
    if any(_main_container_started(pod.get("status", {})) for pod in owned):
        return None
    now = datetime.now(timezone.utc)
    for pod in owned:
        wait = _pod_startup_record(pod, now)
        if not wait or wait["state"] != "hard_limit":
            continue
        try:
            _request(
                client,
                f"/apis/batch/v1/namespaces/{namespace}/jobs/{name}",
                method="DELETE",
                payload={
                    "propagationPolicy": "Background",
                    "preconditions": {
                        "uid": uid,
                        "resourceVersion": metadata["resourceVersion"],
                    },
                },
                content_type="application/json",
            )
        except KubernetesApiError as error:
            if error.status_code == 409:
                return None
            if error.status_code != 404:
                raise
        return {
            "type": "Failed",
            "status": "True",
            "reason": _GPU_STARTUP_RELEASE,
            "message": (
                f"Released {wait['pod']} {wait['waited_seconds']:.0f} seconds after "
                "scheduling without a started main container"
            ),
            "gpu_startup": wait,
        }
    return None


def _watch(client: KubernetesServiceAccountClient, job: dict[str, Any]) -> tuple[str, Any]:
    """Adopt the exact attempt by annotation and wait for a terminal Job condition."""
    metadata = job["metadata"]
    url = f"/apis/batch/v1/namespaces/{metadata['namespace']}/jobs"
    path = f"{url}/{metadata['name']}"
    try:
        _request(client, path)
    except KubernetesApiError as error:
        if error.status_code != 404:
            raise
        try:
            _request(client, url, method="POST", payload=job, content_type="application/json")
        except KubernetesApiError as conflict:
            if conflict.status_code != 409:
                raise
    deadline = time.monotonic() + job["spec"]["activeDeadlineSeconds"] + 120
    requests_gpu = _requests_gpu(job["spec"]["template"]["spec"])
    next_gpu_check = time.monotonic()
    start_record: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        current = _request(client, path)
        if (
            current["metadata"].get("annotations", {}).get("ihv.cenic/colmap-contract")
            != metadata["annotations"]["ihv.cenic/colmap-contract"]
        ):
            raise RuntimeError(f"COLMAP Job identity mismatch: {metadata['name']}")
        for condition in current.get("status", {}).get("conditions", []):
            if condition["status"] == "True" and condition["type"] in {"Complete", "Failed"}:
                if start_record and start_record["state"] != "within_budget":
                    condition = {**condition, "gpu_startup": start_record}
                return str(current["metadata"]["uid"]), condition
        if requests_gpu and time.monotonic() >= next_gpu_check:
            next_gpu_check = time.monotonic() + _GPU_CHECK_SECONDS
            owned = _owned_pods(client, current)
            start_record = start_record or next(
                (record for pod in owned if (record := _started_gpu_record(pod))), None
            )
            released = _release_stalled_gpu(client, current, owned)
            if released:
                return str(current["metadata"]["uid"]), released
        time.sleep(10)
    raise TimeoutError(f"Timed out observing {metadata['name']}; next run can adopt the Job")


def _failed_pods(
    client: KubernetesServiceAccountClient, namespace: str, uid: str, name: str
) -> list[dict[str, Any]]:
    """Collect bounded diagnostics for the exact failed Job and all its containers."""
    root = f"/api/v1/namespaces/{namespace}/pods"
    result = []
    objects = _request(client, root, query={"labelSelector": f"job-name={name}"})
    for pod in objects.get("items", []):
        if not any(ref["uid"] == uid for ref in pod["metadata"].get("ownerReferences", [])):
            continue
        pod_name = pod["metadata"]["name"]
        status = pod.get("status", {})
        containers = []
        for container in status.get("initContainerStatuses", []) + status.get(
            "containerStatuses", []
        ):
            try:
                logs = _request(
                    client,
                    f"{root}/{pod_name}/log",
                    response_json=False,
                    query={
                        "container": container["name"],
                        "tailLines": "25",
                        "limitBytes": "4096",
                    },
                )
            except (KubernetesApiError, URLError, TimeoutError) as error:
                logs = f"Log read failed: {error}"
            containers.append(
                {"name": container["name"], "state": container["state"], "log_tail": logs}
            )
        result.append(
            {
                "name": pod_name,
                "reason": status.get("reason"),
                "node": pod.get("spec", {}).get("nodeName"),
                "containers": containers,
            }
        )
    return result


def _ended_on(
    condition: Mapping[str, Any], pods: list[dict[str, Any]], exit_code: int
) -> bool:
    """Return whether a Job ended on the one exit status of its Pod failure policy.

    A ground-patch phase holds with ``_GROUND_HOLD_EXIT``, and mapping hands off with
    ``_MAPPING_HANDOFF_EXIT``. The Pod's exit code also shows it while the Pod exists.
    """
    return condition.get("reason") == "PodFailurePolicy" or any(
        container["state"].get("terminated", {}).get("exitCode") == exit_code
        for pod in pods
        for container in pod["containers"]
    )


def run_colmap_phases(
    plan: Mapping[str, Any],
    client: KubernetesServiceAccountClient,
    record: Callable[[dict[str, Any]], None],
) -> dict[str, Any]:
    """Advance the prepared capture and retry a transient worker interruption once.

    A mapping attempt that reaches its budget hands off its best snapshot, and the next attempt
    resumes it, up to ``resources.mapping.handoffs`` times (default 3). With a ``ground_patch``
    spec, the guided, triangulate, admit and screen phases follow mapping. The spec gives the
    patch its own identity under the capture, so a changed spec reuses the mapping. A phase
    that holds ends the chain with a ``held`` patch, not an error.
    """
    _check_plan(plan)
    namespace = os.environ.get("MAP_SPLAT_JOB_NAMESPACE", "ihv-cenic")
    handoff_limit = (
        plan.get("resources", {}).get("mapping", {}).get("handoffs", _MAPPING_HANDOFFS)
    )
    if type(handoff_limit) is not int or handoff_limit < 0:
        raise ValueError("resources.mapping.handoffs must be a nonnegative integer")
    # Placement and budgets can change without invalidating an accepted computation.
    identity = content_id(
        {
            "version": 1,
            "min_verified_pairs": plan.get("min_verified_pairs", 1),
            "camera_params": plan.get("camera_params", ""),
            "namespace": namespace,
            **{
                key: plan.get(key)
                for key in (
                    "request_id",
                    "prepared_id",
                    "workspace_claim",
                    "input_path",
                    "expected_images",
                    "image",
                    "preset",
                )
            },
        }
    )[:32]
    patch: _GroundPatch | None = None
    if "ground_patch" in plan:
        patch_id = content_id(
            {"version": 1, "capture_identity": identity, "spec": plan["ground_patch"]}
        )[:16]
        root = f"/workspace/colmap-checkpoints/{identity}/patches/{patch_id}"
        patch = _GroundPatch(patch_id, root, plan["ground_patch"])
    stages: list[tuple[str, _GroundPatch | None]] = [(stage, None) for stage in _PHASES]
    stages += [(stage, patch) for stage in _GROUND_PHASES if patch is not None]
    previous = mapping = ""
    for stage, stage_patch in stages:
        attempt = retried = handoffs = 0
        while True:
            attempt += 1
            receipt: dict[str, Any] = {
                "stage": stage,
                "attempt": attempt,
                "namespace": namespace,
            }
            if stage_patch is not None:
                receipt["patch_id"] = stage_patch.patch_id
            try:
                job, output = _job(
                    plan, namespace, identity, stage, attempt, previous, stage_patch
                )
            except (OSError, ValueError) as error:
                record({**receipt, "status": "placement_failed", "reason": str(error)})
                raise
            name = job["metadata"]["name"]
            receipt.update(job_name=name, output=output)
            record({**receipt, "status": "observing"})
            try:
                uid, condition = _watch(client, job)
            except (KubernetesApiError, URLError, TimeoutError, RuntimeError) as error:
                record({**receipt, "status": "observation_failed", "reason": str(error)})
                raise
            receipt.update(job_uid=uid, reason=condition.get("reason"))
            if "gpu_startup" in condition:
                receipt["gpu_startup"] = condition["gpu_startup"]
            if condition["type"] == "Complete":
                record({**receipt, "status": "complete"})
                previous = output
                break
            try:
                pods = _failed_pods(client, namespace, uid, name)
            except (KubernetesApiError, URLError, TimeoutError) as error:
                record({**receipt, "status": "failed", "diagnostic_error": str(error)})
                raise
            if stage == "mapping" and _ended_on(condition, pods, _MAPPING_HANDOFF_EXIT):
                handoffs += 1
                record({**receipt, "status": "handed_off", "pods": pods})
                if handoffs > handoff_limit:
                    raise RuntimeError(f"COLMAP mapping handed off {handoffs} times by {name}")
                continue
            if stage_patch is not None and _ended_on(condition, pods, _GROUND_HOLD_EXIT):
                record({**receipt, "status": "held", "pods": pods})
                held = {**_patch_summary(stage_patch, "held"), "phase": stage}
                return {
                    "capture_identity": identity,
                    "mapping_path": mapping,
                    "ground_patch": held,
                }
            retryable = receipt["reason"] == _GPU_STARTUP_RELEASE or any(
                pod["reason"] in _INTERRUPTED for pod in pods
            )
            record({**receipt, "status": "failed", "pods": pods, "retryable": retryable})
            if not retryable or retried:
                raise RuntimeError(f"COLMAP {stage} failed in {name}: {receipt['reason']}")
            retried += 1
        if stage == "mapping":
            mapping = previous
    result: dict[str, Any] = {"capture_identity": identity, "mapping_path": mapping}
    if patch is not None:
        result["ground_patch"] = _patch_summary(patch, "admitted")
    return result


def _patch_summary(patch: _GroundPatch, status: str) -> dict[str, Any]:
    """Name the patch and its root for the Dagster report."""
    return {"patch_id": patch.patch_id, "root": patch.root, "status": status}
