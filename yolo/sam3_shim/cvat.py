"""Adapt SAM3-specific interaction settings to CVAT's shared shim protocol."""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from typing import Any

from yolo.cvat_shim_support import (
    CvatFunctionDocumentSettings,
    build_cvat_function_document,
    cvat_dashboard_versions,
    mask_to_cvat_rle,
)


DEFAULT_FUNCTION_NAME = "pth-facebookresearch-sam3"


def function_name() -> str:
    """Return the environment-overridable serverless function name advertised to CVAT.

    Returns:
        The configured ``SAM3_FUNCTION_NAME`` or the stable SAM3 dashboard default.
    """

    return os.environ.get("SAM3_FUNCTION_NAME", DEFAULT_FUNCTION_NAME)


def function_document(name: str | None = None) -> dict[str, Any]:
    """Return SAM3's CVAT interactor document through the common protocol owner.

    Args:
        name: Optional function name returned for a targeted dashboard lookup.

    Returns:
        Ready CVAT metadata that preserves SAM3's point and optional-box interaction contract.
    """

    description = "Interactive object segmentation with SAM3"
    return build_cvat_function_document(
        CvatFunctionDocumentSettings(
            name=name or function_name(),
            namespace=os.environ.get("SAM3_FUNCTION_NAMESPACE", "cvat"),
            display_name=os.environ.get("SAM3_DISPLAY_NAME", "SAM3 Segment Anything"),
            function_type="interactor",
            annotation_spec="[]",
            description=description,
            help_message=(
                "Click positive and negative points, or draw an optional box, "
                "to segment one object with SAM3."
            ),
            handler="yolo.sam3_shim.app:app",
            public_port=int(os.environ.get("SAM3_PUBLIC_PORT", "8070")),
            annotation_extras={
                "min_pos_points": os.environ.get("SAM3_MIN_POS_POINTS", "0"),
                "min_neg_points": os.environ.get("SAM3_MIN_NEG_POINTS", "0"),
                "startswith_box_optional": "true",
            },
        )
    )


def dashboard_versions() -> dict[str, Any]:
    """Return SAM3's build metadata through the common dashboard-version owner."""

    return cvat_dashboard_versions(
        os.environ.get("SAM3_SHIM_ARCH", "amd64"),
        os.environ.get("SAM3_SHIM_GIT_COMMIT", "local"),
        os.environ.get("SAM3_SHIM_VERSION", "sam3-shim"),
    )


def shape_from_mask(
    mask: Sequence[int] | Iterable[int],
    width: int,
    height: int,
    *,
    confidence: float | None = None,
) -> dict[str, Any]:
    """Convert one SAM3 segmentation mask into CVAT's serverless response shape.

    Args:
        mask: Row-major binary-like values for one image-sized mask.
        width: Source image width in pixels.
        height: Source image height in pixels.
        confidence: Optional model confidence preserved as a CVAT attribute.

    Returns:
        A CVAT mask shape with full-image RLE points and an optional confidence attribute.
    """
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
    """Normalize one CVAT point list to numeric two-component points.

    Args:
        points: Untrusted CVAT point payload.

    Returns:
        Valid ``[x, y]`` coordinate pairs in input order, or an empty list for invalid input.
    """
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
    """Convert the first two CVAT rectangle points into an ordered ``xyxy`` box.

    Args:
        obj_bbox: Untrusted CVAT rectangle-point payload.

    Returns:
        ``[left, top, right, bottom]`` when two valid corners exist; otherwise ``None``.
    """
    points = normalize_points(obj_bbox)
    if len(points) < 2:
        return None

    x_values = [points[0][0], points[1][0]]
    y_values = [points[0][1], points[1][1]]
    return [min(x_values), min(y_values), max(x_values), max(y_values)]
