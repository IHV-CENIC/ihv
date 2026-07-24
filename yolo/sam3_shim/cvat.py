"""Small CVAT/Nuclio compatibility helpers for the SAM3 shim."""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from typing import Any


DEFAULT_FUNCTION_NAME = "pth-facebookresearch-sam3"


def function_name() -> str:
    """Return the serverless function name advertised to CVAT."""
    return os.environ.get("SAM3_FUNCTION_NAME", DEFAULT_FUNCTION_NAME)


def function_document(name: str | None = None) -> dict[str, Any]:
    """Return the Nuclio dashboard function shape parsed by CVAT."""
    resolved = name or function_name()
    return {
        "metadata": {
            "name": resolved,
            "namespace": os.environ.get("SAM3_FUNCTION_NAMESPACE", "cvat"),
            "annotations": {
                "name": os.environ.get("SAM3_DISPLAY_NAME", "SAM3 Segment Anything"),
                "version": "2",
                "type": "interactor",
                "spec": "[]",
                "min_pos_points": os.environ.get("SAM3_MIN_POS_POINTS", "0"),
                "min_neg_points": os.environ.get("SAM3_MIN_NEG_POINTS", "0"),
                "startswith_box_optional": "true",
                "help_message": (
                    "Click positive and negative points, or draw an optional box, "
                    "to segment one object with SAM3."
                ),
            },
        },
        "spec": {
            "description": "Interactive object segmentation with SAM3",
            "runtime": "python:3.12",
            "handler": "yolo.sam3_shim.app:app",
        },
        "status": {
            "state": "ready",
            "httpPort": int(os.environ.get("SAM3_PUBLIC_PORT", "8070")),
        },
    }


def dashboard_versions() -> dict[str, Any]:
    """Return the minimal Nuclio dashboard version document CVAT expects."""
    return {
        "dashboard": {
            "arch": os.environ.get("SAM3_SHIM_ARCH", "amd64"),
            "gitCommit": os.environ.get("SAM3_SHIM_GIT_COMMIT", "local"),
            "label": os.environ.get("SAM3_SHIM_VERSION", "sam3-shim"),
            "os": "linux",
        }
    }


def mask_to_cvat_rle(
    mask: Sequence[int] | Iterable[int], width: int, height: int
) -> list[int]:
    """Encode a flattened binary mask using CVAT RLE with full-image bounds."""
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


def shape_from_mask(
    mask: Sequence[int] | Iterable[int],
    width: int,
    height: int,
    *,
    confidence: float | None = None,
) -> dict[str, Any]:
    """Convert one segmentation mask into CVAT's serverless response shape."""
    attributes = []
    if confidence is not None:
        attributes.append({"spec_id": 0, "value": f"{confidence:.6f}"})

    return {
        "type": "mask",
        "points": mask_to_cvat_rle(mask, width, height),
        "group": 0,
        "attributes": attributes,
        "occluded": False,
        "rotation": 0,
    }


def normalize_points(points: object) -> list[list[float]]:
    """Normalize one CVAT point list to numeric two-component points."""
    if not isinstance(points, list):
        return []

    normalized: list[list[float]] = []
    for item in points:
        if (
            isinstance(item, list)
            and len(item) >= 2
            and isinstance(item[0], int | float)
            and isinstance(item[1], int | float)
        ):
            normalized.append([float(item[0]), float(item[1])])
    return normalized


def normalize_first_box(obj_bbox: object) -> list[float] | None:
    """Convert the first two CVAT rectangle points into an xyxy box."""
    points = normalize_points(obj_bbox)
    if len(points) < 2:
        return None

    x_values = [points[0][0], points[1][0]]
    y_values = [points[0][1], points[1][1]]
    return [min(x_values), min(y_values), max(x_values), max(y_values)]
