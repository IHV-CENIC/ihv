"""CVAT detector metadata and mask encoders for YOLO26 vineyard models."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Sequence
from typing import Any


SEMANTIC_LABELS = ("canopy", "ground_soil", "sky_road", "trellis_row")
INSTANCE_LABELS = ("vine", "trunk", "grape_cluster", "trellis_post", "disease_region")


def model_kind() -> str:
    """Return the configured detector role and reject an ambiguous service."""
    kind = os.environ.get("YOLO26_MODEL_KIND", "semantic").strip().lower()
    if kind not in {"semantic", "instance"}:
        raise ValueError("YOLO26_MODEL_KIND must be 'semantic' or 'instance'")
    return kind


def labels_for_kind(kind: str | None = None) -> tuple[str, ...]:
    """Return labels for one task-specific detector, excluding semantic background."""
    resolved = kind or model_kind()
    if resolved == "semantic":
        return SEMANTIC_LABELS
    if resolved == "instance":
        return INSTANCE_LABELS
    raise ValueError(f"unsupported YOLO26 model kind: {resolved}")


def function_name() -> str:
    """Return the function name CVAT resolves through the dashboard gateway."""
    default = f"pth-ultralytics-yolo26m-{model_kind()}-vineyard"
    return os.environ.get("YOLO26_FUNCTION_NAME", default)


def function_document(name: str | None = None) -> dict[str, Any]:
    """Advertise a fixed-label CVAT detector rather than an interactor."""
    kind = model_kind()
    labels = [{"name": label, "type": "mask"} for label in labels_for_kind(kind)]
    display = os.environ.get(
        "YOLO26_DISPLAY_NAME",
        "YOLO26m-sem Vineyard Review Candidates"
        if kind == "semantic"
        else "YOLO26m-seg Vineyard Instances",
    )
    description = (
        "Dense semantic candidate regions for human review; they are not instance truth."
        if kind == "semantic"
        else "Reviewed vineyard instance-segmentation detector for unattended annotation."
    )
    return {
        "metadata": {
            "name": name or function_name(),
            "namespace": os.environ.get("YOLO26_FUNCTION_NAMESPACE", "cvat"),
            "annotations": {
                "name": display,
                "version": "2",
                "type": "detector",
                "spec": json.dumps(labels, separators=(",", ":")),
                "model_role": kind,
                "help_message": description,
            },
        },
        "spec": {
            "description": description,
            "runtime": "python:3.12",
            "handler": "yolo.yolo26_shim.app:app",
        },
        "status": {
            "state": "ready",
            "httpPort": int(os.environ.get("YOLO26_PUBLIC_PORT", "8070")),
        },
    }


def dashboard_versions() -> dict[str, Any]:
    """Return the minimal dashboard metadata CVAT checks before discovery."""
    return {
        "dashboard": {
            "arch": os.environ.get("YOLO26_SHIM_ARCH", "amd64"),
            "gitCommit": os.environ.get("YOLO26_SHIM_GIT_COMMIT", "local"),
            "label": os.environ.get("YOLO26_SHIM_VERSION", "yolo26-shim"),
            "os": "linux",
        }
    }


def mask_to_cvat_rle(
    mask: Sequence[int] | Iterable[int], width: int, height: int
) -> list[int]:
    """Encode one binary full-image mask using CVAT's RLE plus image bounds."""
    values = [1 if int(value) else 0 for value in mask]
    if not values:
        return [0, 0, 0, 0, 0]

    rle: list[int] = [0]
    if values[0]:
        rle.append(1)
    else:
        rle[0] = 1
    previous = values[0]
    for value in values[1:]:
        if value == previous:
            rle[-1] += 1
        else:
            rle.append(1)
            previous = value
    if len(rle) < 2:
        return [0, 0, 0, 0, 0]
    rle.extend([0, 0, width - 1, height - 1])
    return rle


def annotation_from_mask(
    label: str,
    mask: Sequence[int] | Iterable[int],
    width: int,
    height: int,
) -> dict[str, Any]:
    """Return one detector annotation accepted by CVAT's result converter."""
    if label not in labels_for_kind():
        raise ValueError(f"label {label!r} is not allowed for this YOLO26 detector")
    return {
        "label": label,
        "type": "mask",
        "mask": mask_to_cvat_rle(mask, width, height),
    }
