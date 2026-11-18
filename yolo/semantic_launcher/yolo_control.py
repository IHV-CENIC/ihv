"""Owner controls for the two CVAT YOLO detector deployments."""

from __future__ import annotations

import json
from pathlib import Path

from storage.s3.s3_client import is_missing_object_error

from botocore.exceptions import ClientError
from kubernetes import client

from yolo.semantic_launcher import jobs, kubernetes_runtime as kube
from yolo.semantic_launcher.storage import BUCKET, client as s3_client

APPS = client.AppsV1Api()
MODELS = {
    "semantic": {
        "deployment": "cvat-yolo26-sem-shim",
        "prefix": "_cvat/models/yolo26m-sem-vineyard-v2-trial/",
        "function": "pth-ultralytics-yolo26m-sem-vineyard-v2-trial",
    },
    "instance": {
        "deployment": "cvat-yolo26-seg-shim",
        "prefix": "_cvat/models/yolo26m-seg-vineyard/",
        "function": "pth-ultralytics-yolo26m-seg-vineyard",
    },
}
INSTANCE_LABELS = ("vine", "trunk", "grape_cluster", "trellis_post", "disease_region")


def expected_labels(role: str) -> tuple[str, ...]:
    if role == "instance":
        return INSTANCE_LABELS
    labels = json.loads(Path("/profile/labels.json").read_text())
    return tuple(item["name"] for item in labels)


def staged_model(role: str) -> dict:
    """Report whether the fixed detector has a plausible checkpoint and sidecar."""
    profile = MODELS[role]
    s3 = s3_client()
    try:
        raw = s3.get_object(Bucket=BUCKET, Key=profile["prefix"] + "model.json")["Body"].read()
        checkpoint = s3.head_object(Bucket=BUCKET, Key=profile["prefix"] + "best.pt")
    except ClientError as exc:
        if is_missing_object_error(exc):
            return {"available": False, "reason": "No checkpoint and model record are staged."}
        raise
    try:
        metadata = json.loads(raw)
    except (TypeError, ValueError):
        return {"available": False, "reason": "The model record is invalid JSON."}
    labels = expected_labels(role)
    if (
        metadata.get("model_family") != "YOLO26"
        or metadata.get("model_role") != role
        or metadata.get("checkpoint") != "best.pt"
        or tuple(metadata.get("labels", ())) != labels
        or not isinstance(metadata.get("checkpoint_sha256"), str)
        or len(metadata["checkpoint_sha256"]) != 64
        or checkpoint["ContentLength"] <= 0
    ):
        return {
            "available": False,
            "reason": "The checkpoint record does not match this detector.",
        }
    if metadata.get("validation_status") != "reviewed_approved":
        return {
            "available": False,
            "reason": f"The {role} model requires reviewed approval before it can start.",
        }
    return {
        "available": True,
        "checkpoint_sha256": metadata["checkpoint_sha256"],
        "validation_status": metadata.get("validation_status", "unspecified"),
        "training_run": metadata.get("training_run"),
        "labels": labels,
    }


def status(role: str) -> dict:
    if role not in MODELS:
        raise ValueError("Choose semantic or instance YOLO")
    profile = MODELS[role]
    deployment = APPS.read_namespaced_deployment(profile["deployment"], jobs.NAMESPACE)
    desired = deployment.spec.replicas or 0
    deployment_status = deployment.status or client.V1DeploymentStatus()
    ready = deployment_status.ready_replicas or 0
    staged = staged_model(role)
    failure = None
    if desired and ready < desired:
        pods = kube.CORE.list_namespaced_pod(
            jobs.NAMESPACE,
            label_selector=f"app.kubernetes.io/name={profile['deployment']}",
        )
        for pod in pods.items:
            pod_status = pod.status or client.V1PodStatus()
            statuses = list(pod_status.init_container_statuses or [])
            statuses.extend(pod_status.container_statuses or [])
            for item in statuses:
                waiting = item.state.waiting if item.state else None
                if waiting and waiting.reason in {
                    "CrashLoopBackOff",
                    "CreateContainerConfigError",
                    "ErrImagePull",
                    "ImagePullBackOff",
                    "RunContainerError",
                }:
                    failure = f"{item.name}: {waiting.reason}. {waiting.message or ''}".strip()
                    break
            if failure:
                break
        for condition in deployment_status.conditions or ():
            if condition.reason == "ProgressDeadlineExceeded":
                failure = condition.message or condition.reason
    if desired == 0:
        state = "parked"
    elif ready >= desired:
        state = "ready"
    elif failure:
        state = "failed"
    else:
        state = "starting"
    return {
        "role": role,
        "state": state,
        "desired": desired,
        "ready": ready,
        "function": profile["function"],
        "model": staged,
        "failure": failure,
    }


def set_running(role: str, running: bool) -> dict:
    if role not in MODELS:
        raise ValueError("Choose semantic or instance YOLO")
    if running and not staged_model(role)["available"]:
        raise ValueError("Stage a matching checkpoint and model record before starting YOLO")
    profile = MODELS[role]
    APPS.patch_namespaced_deployment_scale(
        profile["deployment"],
        jobs.NAMESPACE,
        {"spec": {"replicas": 1 if running else 0}},
    )
    return status(role)
