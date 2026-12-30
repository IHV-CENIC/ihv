"""Shared CVAT/Nuclio protocol primitives for direct model-service shims.

SAM3 and YOLO26 own their model-specific labels, annotations, and environment settings. This
module owns backend selection plus the invariant dashboard document, request-image decoding,
model-output array normalization, and full-image mask-RLE shapes that both deployed shims must
expose to CVAT.
"""

from __future__ import annotations

import base64
import io
import os
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
import sys
from typing import Any, TypeVar

import vision.cvat.cvat_shim_contracts as _contracts


_Backend = TypeVar("_Backend")


@dataclass(frozen=True)
class CvatFunctionDocumentSettings:
    """Describe one model-specific CVAT function within the shared dashboard shape.

    Attributes:
        name: Function name resolved by the CVAT dashboard gateway.
        namespace: Nuclio namespace advertised to CVAT.
        display_name: Human-readable dashboard label.
        function_type: CVAT function category, such as ``interactor`` or ``detector``.
        annotation_spec: JSON-encoded CVAT label specification.
        description: Operator-facing behavior and safety description.
        help_message: Dashboard annotation guidance, which may be more specific than the
            description.
        handler: Python ASGI entrypoint supplied by the image.
        public_port: Ready-service HTTP port advertised to the dashboard.
        annotation_extras: Model-specific annotation fields retained beside the common CVAT
            contract.
    """

    name: str
    namespace: str
    display_name: str
    function_type: str
    annotation_spec: str
    description: str
    help_message: str
    handler: str
    public_port: int
    annotation_extras: Mapping[str, str] = field(default_factory=dict)


def backend_factory_from_environment(
    variable: str,
    *,
    default: str,
    constructors: Mapping[str, Callable[[], _Backend]],
    invalid_value: Callable[[str], Exception],
) -> Callable[[], _Backend]:
    """Build a backend factory driven by one normalized environment value.

    Args:
        variable: Environment-variable name read each time the returned factory is invoked.
        default: Backend name used when ``variable`` is absent.
        constructors: Normalized backend names mapped to their model-specific constructors.
        invalid_value: Model-specific exception builder for an unsupported normalized name.

    Returns:
        A zero-argument factory that selects and constructs the configured backend.

    Raises:
        Exception: The model-specific exception returned by ``invalid_value`` when selection
            names an unsupported backend.
    """

    available_constructors = dict(constructors)

    def create_backend() -> _Backend:
        """Construct the backend selected by the current environment."""

        name = os.environ.get(variable, default).strip().lower()
        constructor = available_constructors.get(name)
        if constructor is None:
            raise invalid_value(name)
        return constructor()

    return create_backend


def build_cvat_function_document(settings: CvatFunctionDocumentSettings) -> dict[str, Any]:
    """Build the ready Nuclio function document parsed by CVAT discovery.

    Args:
        settings: Model-specific values inserted into the shared CVAT protocol envelope.

    Returns:
        A ready function document keyed by ``metadata``, ``spec``, and ``status``.
    """

    annotations = {
        "name": settings.display_name,
        "version": "2",
        "type": settings.function_type,
        "spec": settings.annotation_spec,
        **settings.annotation_extras,
        "help_message": settings.help_message,
    }
    return {
        "metadata": {
            "name": settings.name,
            "namespace": settings.namespace,
            "annotations": annotations,
        },
        "spec": {
            "description": settings.description,
            "runtime": f"python:{sys.version_info.major}.{sys.version_info.minor}",
            "handler": settings.handler,
        },
        "status": {"state": "ready", "httpPort": settings.public_port},
    }


def cvat_dashboard_versions(
    settings: _contracts.CvatDashboardVersionSettings,
) -> dict[str, Any]:
    """Resolve and build one model's Nuclio dashboard-version document.

    Args:
        settings: Model-specific environment prefix and default build label. The shared owner
            reads ``<prefix>_ARCH``, ``<prefix>_GIT_COMMIT``, and ``<prefix>_VERSION``.

    Returns:
        The dashboard metadata payload with the required Linux platform field.
    """

    prefix = settings.environment_prefix
    return {
        "dashboard": {
            "arch": os.environ.get(f"{prefix}_ARCH", "amd64"),
            "gitCommit": os.environ.get(f"{prefix}_GIT_COMMIT", "local"),
            "label": os.environ.get(f"{prefix}_VERSION", settings.default_label),
            "os": "linux",
        }
    }


def decode_cvat_image(payload: Mapping[str, Any]) -> Any:
    """Decode a CVAT request's required base64 image as an RGB Pillow image.

    Args:
        payload: CVAT invocation payload containing a non-empty ``image`` base64 string.

    Returns:
        The decoded RGB Pillow image used by a model-specific inference backend.

    Raises:
        ValueError: If ``payload.image`` is missing, empty, or not a string.
    """

    from PIL import Image

    encoded = payload.get("image")
    if not isinstance(encoded, str) or not encoded:
        raise ValueError("payload.image must be a non-empty base64 string")
    return Image.open(io.BytesIO(base64.b64decode(encoded))).convert("RGB")


def model_output_array(value: Any) -> Any:
    """Convert one tensor-like or array-like model output to a CPU NumPy array.

    Tensor outputs are detached from autograd and moved to the CPU before conversion. Plain
    array-like values use NumPy's ordinary ``asarray`` normalization.

    Args:
        value: Torch-style tensor or NumPy-compatible model output.

    Returns:
        NumPy array preserving the input values and dimensions.
    """

    import numpy as np

    if hasattr(value, "detach"):
        return value.detach().cpu().numpy()
    return np.asarray(value)


def mask_to_cvat_rle(
    mask: Sequence[int] | Iterable[int],
    width: int,
    height: int,
) -> list[int]:
    """Encode a flattened binary mask as CVAT RLE with full-image bounds.

    Args:
        mask: Row-major binary-like values for one image-sized mask.
        width: Source image width in pixels.
        height: Source image height in pixels.

    Returns:
        CVAT's run-length encoding followed by ``[left, top, right, bottom]`` bounds. An empty
        or all-background mask uses CVAT's five-zero sentinel.
    """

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


__all__ = [
    "CvatFunctionDocumentSettings",
    "backend_factory_from_environment",
    "build_cvat_function_document",
    "cvat_dashboard_versions",
    "decode_cvat_image",
    "mask_to_cvat_rle",
    "model_output_array",
]
