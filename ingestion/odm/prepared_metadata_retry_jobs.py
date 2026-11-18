"""Prove prepared-retry Job identity against requested fields and native server defaults."""

from collections.abc import Mapping
from copy import deepcopy
from hashlib import sha256
import json
from typing import Any

from ingestion.odm.direct_odm_batch_job_support import DIRECT_ODM_JOB_NAMESPACE


def mapping(value: Any) -> dict[str, Any]:
    """Serialize native observations and captured JSON without executing payloads."""
    if isinstance(value, Mapping):
        return deepcopy(dict(value))
    from kubernetes import client

    result = client.ApiClient().sanitize_for_serialization(value)
    if not isinstance(result, dict):
        raise ValueError("Retry Job observation is invalid")
    return result


def read_job(api: Any, name: str) -> dict[str, Any] | None:
    """Read one exact canonical Job and require its authoritative UID."""
    try:
        job = mapping(
            api.read_namespaced_job(
                name=name, namespace=DIRECT_ODM_JOB_NAMESPACE, _request_timeout=(3, 20)
            )
        )
    except Exception as exc:
        if getattr(exc, "status", None) == 404:
            return None
        raise
    meta = job.get("metadata", {})
    uid = meta.get("uid")
    if (
        meta.get("name") != name
        or meta.get("namespace") != DIRECT_ODM_JOB_NAMESPACE
        or not isinstance(uid, str)
        or not uid
        or uid != uid.strip()
    ):
        raise ValueError("Retry Job identity differs")
    return job


def fingerprint(job: dict[str, Any]) -> str:
    """Compare configuration apart from controller IDs and provider creator provenance."""
    value = deepcopy(job)
    meta = value["metadata"]
    uid, name = meta.get("uid"), meta["name"]
    annotations = meta.get("annotations", {})
    principal = annotations.pop("nrp.ai/username", None)
    if principal is not None and (not isinstance(principal, str) or not principal.strip()):
        raise ValueError("Provider Job identity is invalid")
    if not annotations:
        meta.pop("annotations", None)
    if not isinstance(uid, str) or not uid or uid != uid.strip():
        raise ValueError("Retry Job UID is missing")
    for key in [
        "uid",
        "resourceVersion",
        "generation",
        "creationTimestamp",
        "managedFields",
        "selfLink",
    ]:
        meta.pop(key, None)
    labels = value["spec"]["template"]["metadata"]["labels"]
    selector = value["spec"].get("selector", {}).get("matchLabels", {})
    for key in ["batch.kubernetes.io/controller-uid", "controller-uid"]:
        for row in [labels, selector]:
            if key in row:
                if row[key] != uid:
                    raise ValueError("Retry controller identity differs")
                row[key] = "__CONTROLLER_UID__"
    for key in ["batch.kubernetes.io/job-name", "job-name"]:
        if key in labels and labels[key] != name:
            raise ValueError("Retry controller name differs")
    return sha256(
        json.dumps(
            {"metadata": meta, "spec": value["spec"]}, sort_keys=True, allow_nan=False
        ).encode()
    ).hexdigest()


def verify_admission(actual: dict[str, Any], requested: dict[str, Any]) -> None:
    """Allow native defaults and preserve approved resources, placement and commands."""
    uid = actual.get("metadata", {}).get("uid")
    name = requested["metadata"]["name"]
    defaults = {
        "spec.completionMode": "NonIndexed",
        "spec.completions": 1,
        "spec.manualSelector": False,
        "spec.parallelism": 1,
        "spec.podReplacementPolicy": "TerminatingOrFailed",
        "spec.suspend": False,
        "spec.template.metadata.creationTimestamp": None,
        "spec.template.spec.dnsPolicy": "ClusterFirst",
        "spec.template.spec.schedulerName": "default-scheduler",
        "spec.template.spec.securityContext": {},
        "spec.template.spec.terminationGracePeriodSeconds": 30,
    }
    for group in ["containers", "initContainers"]:
        for key, value in {
            "imagePullPolicy": "IfNotPresent",
            "terminationMessagePath": "/dev/termination-log",
            "terminationMessagePolicy": "File",
            "stdin": False,
            "stdinOnce": False,
            "tty": False,
        }.items():
            defaults[f"spec.template.spec.{group}.*.{key}"] = value

    def equal(a, b):
        return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)

    def extra(path, value):
        if path in {
            "metadata.uid",
            "metadata.resourceVersion",
            "metadata.generation",
            "metadata.creationTimestamp",
            "metadata.managedFields",
            "status",
        }:
            return True
        if path == "metadata.annotations":
            return (
                isinstance(value, dict)
                and set(value) == {"nrp.ai/username"}
                and isinstance(value["nrp.ai/username"], str)
                and bool(value["nrp.ai/username"].strip())
            )
        if path == "metadata.annotations.nrp.ai/username":
            return isinstance(value, str) and bool(value.strip())
        if path == "spec.selector":
            labels = value.get("matchLabels", {}) if isinstance(value, dict) else {}
            return (
                bool(labels)
                and set(value) == {"matchLabels"}
                and all(
                    k in {"batch.kubernetes.io/controller-uid", "controller-uid"} and v == uid
                    for k, v in labels.items()
                )
            )
        if path.startswith("spec.template.metadata.labels."):
            key = path.removeprefix("spec.template.metadata.labels.")
            if key in {"batch.kubernetes.io/controller-uid", "controller-uid"}:
                return value == uid
            if key in {"batch.kubernetes.io/job-name", "job-name"}:
                return value == name
        return path in defaults and equal(value, defaults[path])

    def matches(a, b, path=""):
        if isinstance(b, dict):
            return (
                isinstance(a, dict)
                and all(
                    k in a and matches(a[k], v, f"{path}.{k}".lstrip("."))
                    for k, v in b.items()
                )
                and all(
                    extra(f"{path}.{k}".lstrip("."), v) for k, v in a.items() if k not in b
                )
            )
        if isinstance(b, list):
            return (
                isinstance(a, list)
                and len(a) == len(b)
                and all(matches(x, y, path + ".*") for x, y in zip(a, b))
            )
        return equal(a, b)

    if not matches(actual, requested):
        raise ValueError("Retry admission changes reviewed fields")
    fingerprint(actual)
