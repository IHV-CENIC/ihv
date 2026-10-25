"""Reconcile CVAT semantic run state through Kubernetes and S3.

Run controls and terminal attempts persist in ConfigMaps. Job manifests come from
``jobs``. This module owns stage ordering, retries, pause controls, and client
operations. Import loads Kubernetes configuration and creates API clients.
"""

from __future__ import annotations

from datetime import datetime
import json
import os
import threading
import time

from botocore.exceptions import ClientError
from kubernetes import client, config
from kubernetes.client.exceptions import ApiException

from yolo.semantic_launcher import jobs
from yolo.semantic_launcher.contracts import OUTPUT_ROOT, output_prefix
from yolo.semantic_launcher.storage import client as s3_client, read_json as read_s3_json

config.load_incluster_config() if os.environ.get(
    "KUBERNETES_SERVICE_HOST"
) else config.load_kube_config()
# Kubernetes client 36's generated API expects BearerToken, while its in-cluster
# loader still writes the service account credential under authorization.
configuration = client.Configuration.get_default_copy()
if "BearerToken" not in configuration.api_key and "authorization" in configuration.api_key:
    configuration.api_key["BearerToken"] = configuration.api_key["authorization"]
    client.Configuration.set_default(configuration)
BATCH = client.BatchV1Api()
CORE = client.CoreV1Api()


def _config_map_name(cm: client.V1ConfigMap) -> str:
    if cm.metadata is None or not cm.metadata.name:
        raise ValueError("ConfigMap metadata must contain a name")
    return cm.metadata.name


def _config_map_data(cm: client.V1ConfigMap) -> dict[str, str]:
    if cm.data is None:
        raise ValueError("ConfigMap data must contain the saved run")
    return cm.data


def _creation_timestamp(metadata: client.V1ObjectMeta | None) -> datetime:
    if metadata is None or metadata.creation_timestamp is None:
        raise ValueError("Metadata must contain a creation timestamp")
    return metadata.creation_timestamp


def read_json(key: str) -> dict | None:
    try:
        return read_s3_json(s3_client(), key)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
            return None
        raise


def inspection_manifest(identifier: str) -> dict | None:
    return read_json(f"{OUTPUT_ROOT}/inspections/{identifier}/manifest.json")


def run_manifest(identifier: str) -> dict | None:
    return read_json(f"{output_prefix(identifier)}/manifest.json")


def result_manifest(identifier: str) -> dict | None:
    return read_json(f"{output_prefix(identifier)}/result.json")


def _get_job(name: str):
    try:
        return BATCH.read_namespaced_job(name, jobs.NAMESPACE)
    except ApiException as exc:
        if exc.status == 404:
            return None
        raise


def _create_job(job: dict) -> None:
    if _get_job(job["metadata"]["name"]) is None:
        try:
            BATCH.create_namespaced_job(
                jobs.NAMESPACE,
                client.V1Job(
                    api_version=job.get("apiVersion"),
                    kind=job.get("kind"),
                    metadata=job["metadata"],
                    spec=job["spec"],
                ),
            )
        except ApiException as exc:
            if exc.status != 409:
                raise
            existing = _get_job(job["metadata"]["name"])
            if existing is None:
                raise
            expected = job["spec"]["template"]["spec"]["containers"][0]
            actual = existing.spec.template.spec.containers[0]
            labels = job["metadata"].get("labels", {})
            if (
                any(
                    existing.metadata.labels.get(key) != value for key, value in labels.items()
                )
                or actual.image != expected["image"]
                or (actual.command or []) != expected.get("command", [])
                or (actual.args or []) != expected.get("args", [])
            ):
                raise ValueError("existing Job differs from the requested stage") from exc


def _job_state(name: str) -> dict:
    job = _get_job(name)
    if job is None:
        return {"state": "queued", "name": name}
    status = job.status or client.V1JobStatus()
    conditions = {item.type: item.status for item in status.conditions or []}
    state = (
        "failed"
        if conditions.get("Failed") == "True"
        else "complete"
        if conditions.get("Complete") == "True"
        else "running"
    )
    result = {
        "state": state,
        "name": name,
        "active": status.active or 0,
        "succeeded": status.succeeded or 0,
        "failed": status.failed or 0,
        "completions": job.spec.completions or 1,
        "parallelism": job.spec.parallelism or 0,
    }
    if state == "failed":
        result["error"] = next(
            (item.message for item in status.conditions or [] if item.type == "Failed"),
            "Job failed",
        )
        try:
            pods = CORE.list_namespaced_pod(
                jobs.NAMESPACE, label_selector=f"batch.kubernetes.io/job-name={name}"
            ).items
            pods.sort(key=lambda pod: _creation_timestamp(pod.metadata), reverse=True)
            if pods:
                metadata = pods[0].metadata
                if metadata is None or not metadata.name:
                    raise ValueError("Pod metadata must contain a name")
                lines = CORE.read_namespaced_pod_log(
                    metadata.name, jobs.NAMESPACE, tail_lines=25
                )
                result["log_tail"] = lines[-4000:]
        except ApiException:
            pass
    return result


def inspection_status(identifier: str) -> dict:
    manifest = inspection_manifest(identifier)
    job = _job_state(f"semantic-inspect-{identifier}")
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
    current = _job_state(name)
    if current["state"] in ("failed", "complete"):
        BATCH.delete_namespaced_job(name, jobs.NAMESPACE, propagation_policy="Foreground")
        for _ in range(30):
            if _get_job(name) is None:
                break
            time.sleep(1)
        else:
            raise TimeoutError("previous video inspection could not be cleared")
    _create_job(jobs.inspection_job(name, identity, identifier))


def create_run(spec: dict, files: dict[str, bytes]) -> dict:
    name = f"semantic-run-{spec['id']}"
    profile_name = f"semantic-profile-{spec['id']}"
    profile_data = {key: value.decode() for key, value in files.items()}

    def profile_map():
        return CORE.read_namespaced_config_map(profile_name, jobs.NAMESPACE)

    try:
        profile = profile_map()
    except ApiException as exc:
        if exc.status != 404:
            raise
        try:
            CORE.create_namespaced_config_map(
                jobs.NAMESPACE,
                client.V1ConfigMap(
                    metadata=client.V1ObjectMeta(
                        name=profile_name,
                        labels={"app.kubernetes.io/name": "semantic-launcher"},
                    ),
                    immutable=True,
                    data=profile_data,
                ),
            )
        except ApiException as conflict:
            if conflict.status != 409:
                raise
        profile = profile_map()
    if profile.data != profile_data:
        raise ValueError("existing run profile differs from the requested profile")

    try:
        old = CORE.read_namespaced_config_map(name, jobs.NAMESPACE)
    except ApiException as exc:
        if exc.status != 404:
            raise
        controls = {
            "parallelism": 4,
            "paused": False,
            "attempts": {"prepare": 1, "gpu": 1, "dirt": 1, "import": 1},
            "completed": {},
            "failed": {},
        }
        try:
            CORE.create_namespaced_config_map(
                jobs.NAMESPACE,
                client.V1ConfigMap(
                    metadata=client.V1ObjectMeta(
                        name=name,
                        labels={
                            "app.kubernetes.io/name": "semantic-launcher",
                            "semantic-run": spec["id"],
                        },
                    ),
                    data={
                        "spec.json": json.dumps(spec),
                        "controls.json": json.dumps(controls),
                    },
                ),
            )
        except ApiException as conflict:
            if conflict.status != 409:
                raise
        old = CORE.read_namespaced_config_map(name, jobs.NAMESPACE)
    if json.loads(_config_map_data(old)["spec.json"]) != spec:
        raise ValueError("existing run ID has a different specification")
    return json.loads(_config_map_data(old)["controls.json"])


def load_run(identifier: str) -> tuple[dict, dict, client.V1ConfigMap]:
    cm = CORE.read_namespaced_config_map(f"semantic-run-{identifier}", jobs.NAMESPACE)
    return (
        json.loads(_config_map_data(cm)["spec.json"]),
        json.loads(_config_map_data(cm)["controls.json"]),
        cm,
    )


def active_run_for(inspection_id: str, streams: tuple[int, ...], profile: str) -> dict | None:
    """Reopen a matching selection even after the launcher image changes."""
    maps = CORE.list_namespaced_config_map(
        jobs.NAMESPACE, label_selector="app.kubernetes.io/name=semantic-launcher"
    )
    matches = []
    for cm in maps.items:
        if not _config_map_name(cm).startswith("semantic-run-"):
            continue
        spec = json.loads(_config_map_data(cm)["spec.json"])
        if (
            spec["inspection_id"] == inspection_id
            and spec["streams"] == list(streams)
            and spec["profile"] == profile
        ):
            matches.append(cm)
    latest = None
    for cm in sorted(
        matches, key=lambda item: _creation_timestamp(item.metadata), reverse=True
    ):
        identifier = _config_map_name(cm).removeprefix("semantic-run-")
        current = status(identifier)
        if latest is None:
            latest = current
        if current["state"] not in ("ready_for_review", "failed"):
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
        current = _job_state(_stage_name(identifier, stage, controls))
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
    _config_map_data(cm)["controls.json"] = json.dumps(controls)
    CORE.replace_namespaced_config_map(_config_map_name(cm), jobs.NAMESPACE, cm)
    gpu = _get_job(_stage_name(identifier, "gpu", controls))
    if gpu and _job_state(gpu.metadata.name)["state"] == "running":
        BATCH.patch_namespaced_job(
            gpu.metadata.name,
            jobs.NAMESPACE,
            {"spec": {"suspend": controls["paused"], "parallelism": controls["parallelism"]}},
        )
    return controls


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
    job = _job_state(_stage_name(identifier, stage, controls))
    if job["state"] not in ("complete", "failed"):
        return job
    cm = CORE.read_namespaced_config_map(f"semantic-run-{identifier}", jobs.NAMESPACE)
    current = json.loads(_config_map_data(cm)["controls.json"])
    if current["attempts"][stage] != attempt:
        return {"state": "queued"}
    if job["state"] == "complete":
        current.setdefault("completed", {})[stage] = attempt
    else:
        current.setdefault("failed", {})[stage] = {"attempt": attempt, "job": job}
    _config_map_data(cm)["controls.json"] = json.dumps(current)
    CORE.replace_namespaced_config_map(_config_map_name(cm), jobs.NAMESPACE, cm)
    return job


def status(identifier: str) -> dict:
    spec, controls, _ = load_run(identifier)
    stages = {
        name: _job_state(_stage_name(identifier, name, controls))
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
        _create_job(jobs.prepare_job(_stage_name(identifier, "prepare", controls), spec))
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
            _create_job(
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
        _create_job(jobs.dirt_job(dirt_name, spec, counts))
        return
    if result is None or len(result.get("tasks", [])) < len(spec["streams"]):
        if _durable_stage_state(identifier, "import", controls)["state"] in (
            "complete",
            "failed",
        ):
            return
        _create_job(
            jobs.import_job(_stage_name(identifier, "import", controls), spec, identifier)
        )


def reconcile_loop() -> None:
    while True:
        try:
            maps = CORE.list_namespaced_config_map(
                jobs.NAMESPACE, label_selector="app.kubernetes.io/name=semantic-launcher"
            )
            for cm in maps.items:
                if _config_map_name(cm).startswith("semantic-run-"):
                    try:
                        reconcile(_config_map_name(cm).removeprefix("semantic-run-"))
                    except Exception as exc:
                        print(f"reconcile {_config_map_name(cm)}: {exc}", flush=True)
        except Exception as exc:
            print(f"reconcile listing: {exc}", flush=True)
        time.sleep(20)


def start_reconciler() -> None:
    threading.Thread(target=reconcile_loop, daemon=True).start()
