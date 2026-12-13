"""Reconcile CVAT semantic run state through Kubernetes and S3.

Run controls and terminal attempts persist in ConfigMaps. Job manifests come from
``jobs``. This module owns stage ordering, retries, pause controls and saved run
state. The Kubernetes runtime owns clients, Job writes and status reads.
"""

from __future__ import annotations

import json
import threading
import time

from common.s3.client import is_missing_object_error

from botocore.exceptions import ClientError
from kubernetes import client
from kubernetes.client.exceptions import ApiException

from vision.semantic_launcher import jobs, kubernetes_runtime as kube
from vision.semantic_launcher.contracts import OUTPUT_ROOT, output_prefix
from vision.semantic_launcher.storage import client as s3_client, read_json as read_s3_json


# Each run keeps its spec and controls in one ConfigMap with this name prefix.
_RUN_PREFIX = "semantic-run-"
_LAUNCHER_SELECTOR = "app.kubernetes.io/name=semantic-launcher"


def _run_maps() -> list[client.V1ConfigMap]:
    """List the run ConfigMaps of the launcher."""
    maps = kube.CORE.list_namespaced_config_map(
        jobs.NAMESPACE, label_selector=_LAUNCHER_SELECTOR
    )
    return [cm for cm in maps.items if kube.config_map_name(cm).startswith(_RUN_PREFIX)]


def _run_identifier(cm: client.V1ConfigMap) -> str:
    return kube.config_map_name(cm).removeprefix(_RUN_PREFIX)


def _read_run_map(identifier: str) -> client.V1ConfigMap:
    return kube.CORE.read_namespaced_config_map(f"{_RUN_PREFIX}{identifier}", jobs.NAMESPACE)


def _run_record(cm: client.V1ConfigMap, name: str) -> dict:
    """Decode the ``spec`` or ``controls`` record of a run ConfigMap."""
    return json.loads(kube.config_map_data(cm)[f"{name}.json"])


def run_identifiers() -> list[str]:
    """Return the identifier of every saved run."""
    return [_run_identifier(cm) for cm in _run_maps()]


def read_json(key: str) -> dict | None:
    try:
        return read_s3_json(s3_client(), key)
    except ClientError as exc:
        if is_missing_object_error(exc):
            return None
        raise


def inspection_manifest(identifier: str) -> dict | None:
    return read_json(f"{OUTPUT_ROOT}/inspections/{identifier}/manifest.json")


def run_manifest(identifier: str) -> dict | None:
    return read_json(f"{output_prefix(identifier)}/manifest.json")


def result_manifest(identifier: str) -> dict | None:
    return read_json(f"{output_prefix(identifier)}/result.json")


def inspection_status(identifier: str) -> dict:
    manifest = inspection_manifest(identifier)
    job = kube.job_state(f"semantic-inspect-{identifier}")
    return {"state": "ready" if manifest else job["state"], "job": job, "manifest": manifest}


def create_inspection(identity: dict, identifier: str) -> None:
    """Create inspection work unless its S3 manifest already exists.

    Args:
        identity: Source object identity passed to the inspection worker.
        identifier: Inspection identity used for the Job and manifest.

    Raises:
        TimeoutError: If the prior terminal Job remains after 30 deletion polls.
    """
    if inspection_manifest(identifier):
        return
    name = f"semantic-inspect-{identifier}"
    current = kube.job_state(name)
    if current["state"] in ("failed", "complete"):
        kube.BATCH.delete_namespaced_job(name, jobs.NAMESPACE, propagation_policy="Foreground")
        for _ in range(30):
            if kube.get_job(name) is None:
                break
            time.sleep(1)
        else:
            raise TimeoutError("previous video inspection could not be cleared")
    kube.create_job(jobs.inspection_job(name, identity, identifier))


def _ensure_config_map(
    name: str, labels: dict[str, str], data: dict[str, str], *, immutable: bool | None = None
) -> client.V1ConfigMap:
    """Read one launcher ConfigMap, and create it first when it is missing.

    Two launches of the same run can create the map at the same time. The loser gets 409
    and reads the winner's map, so each caller must compare the returned data with its own.

    Args:
        name: ConfigMap name.
        labels: Labels for a new map.
        data: Data for a new map.
        immutable: Immutable flag for a new map, or None to omit it.

    Returns:
        The stored ConfigMap, which can hold another launch's data.

    Raises:
        ApiException: If the API rejects the read or create for another reason.
    """
    try:
        return kube.CORE.read_namespaced_config_map(name, jobs.NAMESPACE)
    except ApiException as exc:
        if exc.status != 404:
            raise
    try:
        kube.CORE.create_namespaced_config_map(
            jobs.NAMESPACE,
            client.V1ConfigMap(
                metadata=client.V1ObjectMeta(name=name, labels=labels),
                immutable=immutable,
                data=data,
            ),
        )
    except ApiException as conflict:
        if conflict.status != 409:
            raise
    return kube.CORE.read_namespaced_config_map(name, jobs.NAMESPACE)


def create_run(spec: dict, files: dict[str, bytes]) -> dict:
    profile_data = {key: value.decode() for key, value in files.items()}
    profile = _ensure_config_map(
        f"semantic-profile-{spec['id']}",
        {"app.kubernetes.io/name": "semantic-launcher"},
        profile_data,
        immutable=True,
    )
    if profile.data != profile_data:
        raise ValueError("existing run profile differs from the requested profile")
    controls = {
        "parallelism": 4,
        "paused": False,
        "attempts": {"prepare": 1, "gpu": 1, "dirt": 1, "import": 1},
        "completed": {},
        "failed": {},
    }
    run = _ensure_config_map(
        f"{_RUN_PREFIX}{spec['id']}",
        {"app.kubernetes.io/name": "semantic-launcher", "semantic-run": spec["id"]},
        {"spec.json": json.dumps(spec), "controls.json": json.dumps(controls)},
    )
    if _run_record(run, "spec") != spec:
        raise ValueError("existing run ID has a different specification")
    return _run_record(run, "controls")


def load_run(identifier: str) -> tuple[dict, dict, client.V1ConfigMap]:
    cm = _read_run_map(identifier)
    return _run_record(cm, "spec"), _run_record(cm, "controls"), cm


# Run states after which no stage will start again.
FINISHED_STATES = frozenset({"ready_for_review", "failed"})


def active_run_for(inspection_id: str, streams: tuple[int, ...], profile: str) -> dict | None:
    """Reopen a matching selection even after the launcher image changes."""
    matches = []
    for cm in _run_maps():
        spec = _run_record(cm, "spec")
        if (
            spec["inspection_id"] == inspection_id
            and spec["streams"] == list(streams)
            and spec["profile"] == profile
        ):
            matches.append(cm)
    latest = None
    for cm in sorted(
        matches, key=lambda item: kube.creation_timestamp(item.metadata), reverse=True
    ):
        current = status(_run_identifier(cm))
        if latest is None:
            latest = current
        if current["state"] not in FINISHED_STATES:
            return current
    return latest


def update_controls(identifier: str, change: dict) -> dict:
    spec, controls, cm = load_run(identifier)
    if "parallelism" in change:
        count = change["parallelism"]
        if type(count) is not int or not 1 <= count <= 16:
            raise ValueError("parallel GPU workers must be between 1 and 16")
        controls["parallelism"] = count
    if "paused" in change:
        if type(change["paused"]) is not bool:
            raise ValueError("paused must be true or false")
        controls["paused"] = change["paused"]
    if "retry" in change:
        stage = change["retry"]
        if stage not in controls["attempts"]:
            raise ValueError("unknown stage")
        current = kube.job_state(_stage_name(identifier, stage, controls))
        attempt = controls["attempts"][stage]
        if controls.get("failed", {}).get(stage, {}).get("attempt") == attempt:
            current["state"] = "failed"
        elif controls.get("completed", {}).get(stage) == attempt:
            current["state"] = "complete"
        missing_output = (
            stage == "prepare"
            and run_manifest(identifier) is None
            or stage == "import"
            and (
                (result := result_manifest(identifier)) is None
                or len(result.get("tasks", [])) < len(spec["streams"])
            )
        )
        if current["state"] != "failed" and not (
            current["state"] == "complete" and missing_output
        ):
            raise ValueError("only a failed stage may be retried")
        controls["attempts"][stage] += 1
    _save_controls(cm, controls)
    gpu = kube.get_job(_stage_name(identifier, "gpu", controls))
    if gpu and kube.job_state(gpu.metadata.name)["state"] == "running":
        kube.BATCH.patch_namespaced_job(
            gpu.metadata.name,
            jobs.NAMESPACE,
            {"spec": {"suspend": controls["paused"], "parallelism": controls["parallelism"]}},
        )
    return controls


def _save_controls(cm: client.V1ConfigMap, controls: dict) -> None:
    """Replace a run ConfigMap with new controls.

    The map keeps the resource version of its read, so a write that races another write fails
    with 409 and does not overwrite it.
    """
    kube.config_map_data(cm)["controls.json"] = json.dumps(controls)
    kube.CORE.replace_namespaced_config_map(kube.config_map_name(cm), jobs.NAMESPACE, cm)


def _stage_name(identifier: str, stage: str, controls: dict) -> str:
    return f"semantic-{stage}-{identifier}-a{controls['attempts'][stage]}"


def _durable_stage_state(identifier: str, stage: str, controls: dict) -> dict:
    """Keep terminal attempts durable after Kubernetes expires their Jobs."""
    attempt = controls["attempts"][stage]
    if controls.get("completed", {}).get(stage) == attempt:
        return {"state": "complete"}
    failure = controls.get("failed", {}).get(stage, {})
    if failure.get("attempt") == attempt:
        return failure["job"]
    job = kube.job_state(_stage_name(identifier, stage, controls))
    if job["state"] not in ("complete", "failed"):
        return job
    cm = _read_run_map(identifier)
    current = _run_record(cm, "controls")
    if current["attempts"][stage] != attempt:
        return {"state": "queued"}
    if job["state"] == "complete":
        current.setdefault("completed", {})[stage] = attempt
    else:
        current.setdefault("failed", {})[stage] = {"attempt": attempt, "job": job}
    _save_controls(cm, current)
    return job


def status(identifier: str) -> dict:
    spec, controls, _ = load_run(identifier)
    stages = {
        name: kube.job_state(_stage_name(identifier, name, controls))
        for name in controls["attempts"]
    }
    result = result_manifest(identifier)
    prepared = run_manifest(identifier)
    ready = (
        result is not None
        and result.get("status") == "ready_for_review"
        and len(result.get("tasks", [])) == len(spec["streams"])
    )
    for name, stage in stages.items():
        failure = controls.get("failed", {}).get(name, {})
        if ready or controls.get("completed", {}).get(name) == controls["attempts"][name]:
            stage.update(
                state="complete",
                succeeded=stage.get("completions", 1),
                completions=stage.get("completions", 1),
            )
        elif failure.get("attempt") == controls["attempts"][name]:
            stage.update(failure["job"])
    if prepared is not None and stages["prepare"]["state"] == "queued":
        stages["prepare"].update(state="complete", succeeded=1, completions=1)
    if stages["prepare"]["state"] == "complete" and prepared is None:
        stages["prepare"]["state"] = "failed"
    if stages["import"]["state"] == "complete" and (
        result is None or len(result.get("tasks", [])) < len(spec["streams"])
    ):
        stages["import"]["state"] = "failed"
    if ready:
        state = "ready_for_review"
    elif any(item["state"] == "failed" for item in stages.values()):
        state = "failed"
    elif controls["paused"] and stages["gpu"]["state"] in ("queued", "running"):
        state = "paused"
    else:
        state = next(
            (
                label
                for stage, label in (
                    ("import", "importing"),
                    ("dirt", "deriving_dirt"),
                    ("gpu", "running"),
                    ("prepare", "preparing"),
                )
                if stages[stage]["state"] == "running"
            ),
            "queued",
        )
    return {
        "id": identifier,
        "state": state,
        "source": spec["source"],
        "streams": spec["streams"],
        "profile": spec["profile"],
        "controls": controls,
        "stages": stages,
        "result": result,
    }


def reconcile(identifier: str) -> None:
    """Submit the next eligible stage without restarting terminal attempts.

    Args:
        identifier: Persisted semantic run identity.

    Raises:
        ValueError: If prepared streams differ from the selection or have no segments.
    """
    spec, controls, _ = load_run(identifier)
    result = result_manifest(identifier)
    if (
        result is not None
        and result.get("status") == "ready_for_review"
        and len(result.get("tasks", [])) == len(spec["streams"])
    ):
        return
    manifest = run_manifest(identifier)
    if manifest is None:
        if _durable_stage_state(identifier, "prepare", controls)["state"] in (
            "complete",
            "failed",
        ):
            return
        kube.create_job(jobs.prepare_job(_stage_name(identifier, "prepare", controls), spec))
        return
    if len(manifest["streams"]) != len(spec["streams"]):
        raise ValueError("prepared stream count differs from selected streams")
    counts = [len(stream["segments"]) for stream in manifest["streams"]]
    if any(count < 1 for count in counts):
        raise ValueError("prepared run has an empty stream")
    gpu_name = _stage_name(identifier, "gpu", controls)
    gpu_state = _durable_stage_state(identifier, "gpu", controls)["state"]
    if gpu_state != "complete":
        if gpu_state != "failed" and not controls["paused"]:
            kube.create_job(
                jobs.gpu_job(
                    gpu_name, {**spec, "segment_counts": counts}, controls["parallelism"]
                )
            )
        return
    dirt_name = _stage_name(identifier, "dirt", controls)
    dirt_state = _durable_stage_state(identifier, "dirt", controls)["state"]
    if dirt_state != "complete":
        if dirt_state == "failed":
            return
        kube.create_job(jobs.dirt_job(dirt_name, spec, counts))
        return
    if result is None or len(result.get("tasks", [])) < len(spec["streams"]):
        if _durable_stage_state(identifier, "import", controls)["state"] in (
            "complete",
            "failed",
        ):
            return
        kube.create_job(
            jobs.import_job(_stage_name(identifier, "import", controls), spec, identifier)
        )


def reconcile_loop() -> None:
    while True:
        try:
            for identifier in run_identifiers():
                try:
                    reconcile(identifier)
                except Exception as exc:
                    print(f"reconcile {_RUN_PREFIX}{identifier}: {exc}", flush=True)
        except Exception as exc:
            print(f"reconcile listing: {exc}", flush=True)
        time.sleep(20)


def start_reconciler() -> None:
    threading.Thread(target=reconcile_loop, daemon=True).start()
