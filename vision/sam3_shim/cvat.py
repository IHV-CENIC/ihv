"""Adapt SAM3-specific interaction settings to CVAT's shared shim protocol."""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from typing import Any

from vision.cvat.cvat_shim import (
    CvatFunctionDocumentSettings,
    build_cvat_function_document,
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

    description = "SAM3 object segmentation with clicks, boxes, or a label text prompt"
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
                "to segment one object with SAM3. "
                "Enable the label text prompt to find matching instances."
            ),
            handler="vision.sam3_shim.app:app",
            public_port=int(os.environ.get("SAM3_PUBLIC_PORT", "8070")),
            annotation_extras={
                "min_pos_points": os.environ.get("SAM3_MIN_POS_POINTS", "0"),
                "min_neg_points": os.environ.get("SAM3_MIN_NEG_POINTS", "0"),
                "startswith_box_optional": "true",
            },
        )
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
        "points": _mask_points(mask, width, height),
        "group": 0,
        "attributes": attributes,
        "occluded": False,
        "rotation": 0,
    }


def _mask_points(mask: Sequence[int] | Iterable[int], width: int, height: int) -> list[int]:
    """Encode one mask as CVAT RLE, with a vectorized path for NumPy arrays.

    The list encoder visits each pixel in Python, which took about 1.1 s for one 5280 by
    3956 drone photo. Arrays give the same runs, bounds, and five-zero sentinel from NumPy.

    Args:
        mask: Row-major binary-like values for one image-sized mask.
        width: Source image width in pixels.
        height: Source image height in pixels.

    Returns:
        CVAT's run-length encoding followed by full-image bounds, as ``mask_to_cvat_rle``
        returns it.
    """
    if not hasattr(mask, "dtype"):
        return mask_to_cvat_rle(mask, width, height)
    import numpy as np

    values = np.asarray(mask).reshape(-1)
    if values.dtype.kind == "f":
        # int() in the list encoder truncates, so 0.5 counts as background there too.
        values = np.trunc(values)
    flags = values != 0
    if not flags.size:
        return [0, 0, 0, 0, 0]
    edges = np.flatnonzero(flags[1:] != flags[:-1]) + 1
    runs = np.diff(np.concatenate(([0], edges, [flags.size])))
    if flags[0]:
        # CVAT runs start with background, so a mask that starts with foreground leads with 0.
        runs = np.concatenate(([0], runs))
    if runs.size < 2:
        return [0, 0, 0, 0, 0]
    return [int(run) for run in runs.tolist()] + [0, 0, width - 1, height - 1]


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
