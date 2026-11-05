"""Own semantic launcher Kubernetes clients, guarded Job writes and status reads.

Import selects the existing in-cluster or local configuration and creates clients.
Run attempt ordering and persisted control decisions remain with the controller.
"""

from __future__ import annotations

from datetime import datetime
import os

from kubernetes import client, config
from kubernetes.client.exceptions import ApiException

from yolo.semantic_launcher import jobs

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


def config_map_name(cm: client.V1ConfigMap) -> str:
    """Require the saved ConfigMap name before selection or a control write."""
    if cm.metadata is None or not cm.metadata.name:
        raise ValueError("ConfigMap metadata must contain a name")
    return cm.metadata.name


def config_map_data(cm: client.V1ConfigMap) -> dict[str, str]:
    """Require saved run data before decoding or updating controls."""
    if cm.data is None:
        raise ValueError("ConfigMap data must contain the saved run")
    return cm.data


def creation_timestamp(metadata: client.V1ObjectMeta | None) -> datetime:
    """Require a creation timestamp before choosing the latest resource."""
    if metadata is None or metadata.creation_timestamp is None:
        raise ValueError("Metadata must contain a creation timestamp")
    return metadata.creation_timestamp


def get_job(name: str):
    """Read a stage Job, returning no Job only for a Kubernetes 404."""
    try:
        return BATCH.read_namespaced_job(name, jobs.NAMESPACE)
    except ApiException as exc:
        if exc.status == 404:
            return None
        raise


def create_job(job: dict) -> None:
    """Submit a complete Job and validate its identity after a create conflict."""
    if get_job(job["metadata"]["name"]) is None:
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
            existing = get_job(job["metadata"]["name"])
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


def job_state(name: str) -> dict:
    """Read Job progress and retain bounded logs from the latest failed Pod."""
    job = get_job(name)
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
            pods.sort(key=lambda pod: creation_timestamp(pod.metadata), reverse=True)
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
