"""Use the image-owned trainer runtime without per-run source ConfigMaps."""

from __future__ import annotations

import copy
import json
import re
from pathlib import PurePosixPath

GPU_WORKER_SERVICE_ACCOUNT = "splat-gpu-worker"
"""Identity that can only get Pods, so that the trainer reads its own scheduling time."""

_POD_IDENTITY = {"POD_NAME": "metadata.name", "POD_NAMESPACE": "metadata.namespace"}


def use_training_runtime_image(job: dict, *, image: str, input_model_hashes: dict) -> dict:
    """Keep placement and resources while replacing the legacy source mount with an image.

    Model identities remain small run data. The image owns the execution guard,
    input staging, cache loader, native checks, training, evaluation and export.
    The Pod runs as ``splat-gpu-worker`` with its own name and namespace, so the guard
    can start the GPU idle clock at scheduling instead of at container start.
    """
    if not re.fullmatch(r"[^\s@]+@sha256:[0-9a-f]{64}", image):
        raise ValueError("A digest-pinned trainer runtime image is required")
    if not input_model_hashes:
        raise ValueError("Native model file identities are required")
    for name, record in input_model_hashes.items():
        if (
            not isinstance(name, str)
            or PurePosixPath(name).name != name
            or "\\" in name
            or not name.endswith(".bin")
            or not isinstance(record, dict)
            or not isinstance(record.get("bytes"), int)
            or isinstance(record["bytes"], bool)
            or record["bytes"] < 1
            or not isinstance(record.get("sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])
        ):
            raise ValueError("Invalid native model file identity")
    result = copy.deepcopy(job)
    pod = result["spec"]["template"]["spec"]
    if len(pod.get("containers", [])) != 1 or pod.get("initContainers"):
        raise ValueError(
            "A single trainer container without initialization containers is required"
        )
    container = pod["containers"][0]
    volumes = pod.get("volumes", [])
    if sum(v["name"] == "code" and "configMap" in v for v in volumes) != 1:
        raise ValueError("One legacy trainer code volume is required")
    env = container.setdefault("env", [])
    values = {row["name"]: row.get("value") for row in env}
    if values.get("COMPARISON_SCENE_DIR"):
        raise ValueError("Matched comparison execution needs its own image qualification")
    paths = [
        path
        for path in (values.get("PYTHONPATH") or "").split(":")
        if path and path not in ["/qualification", "/opt/splat/runtime"]
    ]
    updates = {
        "PYTHONPATH": ":".join(["/opt/splat/runtime", *paths]),
        "SPLAT_INPUT_MODEL_HASHES_JSON": json.dumps(
            input_model_hashes, sort_keys=True, separators=(",", ":")
        ),
    }
    container["env"] = (
        [row for row in env if row["name"] not in updates.keys() | _POD_IDENTITY.keys()]
        + [{"name": name, "value": value} for name, value in updates.items()]
        + [
            {"name": name, "valueFrom": {"fieldRef": {"fieldPath": path}}}
            for name, path in _POD_IDENTITY.items()
        ]
    )
    pod.update(
        serviceAccountName=GPU_WORKER_SERVICE_ACCOUNT, automountServiceAccountToken=True
    )
    pod["volumes"] = [volume for volume in volumes if volume["name"] != "code"]
    container["volumeMounts"] = [
        mount for mount in container.get("volumeMounts", []) if mount["name"] != "code"
    ]
    container.update(
        image=image, command=["python3", "/opt/splat/runtime/guarded_training.py"]
    )
    container.pop("args", None)
    return result
