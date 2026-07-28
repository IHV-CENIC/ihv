"""Adapt YOLO26 detector settings to CVAT's shared shim protocol."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Sequence
from typing import Any

from yolo.cvat_shim_support import (
    CvatFunctionDocumentSettings,
    build_cvat_function_document,
    cvat_dashboard_versions,
    mask_to_cvat_rle,
)


SEMANTIC_LABELS = ("canopy", "ground_soil", "sky_road", "trellis_row")
INSTANCE_LABELS = ("vine", "trunk", "grape_cluster", "trellis_post", "disease_region")


def model_kind() -> str:
    """Return the configured detector role and reject an ambiguous service.

    Returns:
        The normalized ``semantic`` or ``instance`` detector role.

    Raises:
        ValueError: If ``YOLO26_MODEL_KIND`` is not one supported detector role.
    """
    kind = os.environ.get("YOLO26_MODEL_KIND", "semantic").strip().lower()
    if kind not in {"semantic", "instance"}:
        raise ValueError("YOLO26_MODEL_KIND must be 'semantic' or 'instance'")
    return kind


def labels_for_kind(kind: str | None = None) -> tuple[str, ...]:
    """Return labels for one task-specific detector, excluding semantic background.

    Args:
        kind: Optional detector role. When omitted, uses ``YOLO26_MODEL_KIND``.

    Returns:
        Ordered CVAT label names allowed for the selected detector role.

    Raises:
        ValueError: If the resolved role is not a supported YOLO26 detector role.
    """
    resolved = kind or model_kind()
    if resolved == "semantic":
        return SEMANTIC_LABELS
    if resolved == "instance":
        return INSTANCE_LABELS
    raise ValueError(f"unsupported YOLO26 model kind: {resolved}")


def function_name() -> str:
    """Return the environment-overridable function name resolved through the dashboard gateway.

    Returns:
        The configured ``YOLO26_FUNCTION_NAME`` or the selected role's stable default.
    """
    default = f"pth-ultralytics-yolo26m-{model_kind()}-vineyard"
    return os.environ.get("YOLO26_FUNCTION_NAME", default)


def function_document(name: str | None = None) -> dict[str, Any]:
    """Advertise one fixed-label YOLO26 detector through the common protocol owner.

    Args:
        name: Optional function name returned for a targeted dashboard lookup.

    Returns:
        Ready CVAT metadata for the selected semantic or instance detector role.
    """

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
    return build_cvat_function_document(
        CvatFunctionDocumentSettings(
            name=name or function_name(),
            namespace=os.environ.get("YOLO26_FUNCTION_NAMESPACE", "cvat"),
            display_name=display,
            function_type="detector",
            annotation_spec=json.dumps(labels, separators=(",", ":")),
            description=description,
            help_message=description,
            handler="yolo.yolo26_shim.app:app",
            public_port=int(os.environ.get("YOLO26_PUBLIC_PORT", "8070")),
            annotation_extras={"model_role": kind},
        )
    )


def dashboard_versions() -> dict[str, Any]:
    """Return YOLO26's build metadata through the common dashboard-version owner."""

    return cvat_dashboard_versions(
        os.environ.get("YOLO26_SHIM_ARCH", "amd64"),
        os.environ.get("YOLO26_SHIM_GIT_COMMIT", "local"),
        os.environ.get("YOLO26_SHIM_VERSION", "yolo26-shim"),
    )


def annotation_from_mask(
    label: str,
    mask: Sequence[int] | Iterable[int],
    width: int,
    height: int,
) -> dict[str, Any]:
    """Return one detector annotation accepted by CVAT's result converter.

    Args:
        label: Detector label assigned to the predicted mask.
        mask: Row-major binary-like values for one image-sized mask.
        width: Source image width in pixels.
        height: Source image height in pixels.

    Returns:
        One CVAT detector annotation with full-image RLE mask data.

    Raises:
        ValueError: If ``label`` is not permitted by the selected detector role.
    """
    if label not in labels_for_kind():
        raise ValueError(f"label {label!r} is not allowed for this YOLO26 detector")
    return {
        "label": label,
        "type": "mask",
        "mask": mask_to_cvat_rle(mask, width, height),
    }
