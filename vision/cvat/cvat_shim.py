"""Run one direct CVAT model shim: its settings, its HTTP app, and the CVAT protocol helpers.

SAM3 and YOLO26 each supply a model key, a title, their dashboard function, and an inference
backend. This module derives the environment names of the model from its key, and it builds the
app over the shared routes of ``cvat_shim_routes``, which the serverless gateway also uses. It
also owns the invariant dashboard document, request-image decoding, model-output arrays, and
full-image mask RLE that both shims expose to CVAT.
"""

from __future__ import annotations

import base64
from collections.abc import AsyncIterator, Callable, Iterable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
import io
import logging
import os
import sys
from typing import Any, Protocol, TypeVar

from fastapi import FastAPI, HTTPException

from vision.cvat.cvat_shim_routes import register_cvat_api_routes


_Backend = TypeVar("_Backend")


class CvatInvocationBackend(Protocol):
    """Describe the model-specific operation required by the shared HTTP routes."""

    def invoke(self, payload: Mapping[str, Any]) -> Any:
        """Return a JSON-serializable CVAT response for one invocation payload."""


@dataclass(frozen=True)
class CvatShimAppSettings:
    """Supply model-specific values to the invariant CVAT HTTP application.

    The model key names the environment variables and the logger of the model. For the key
    ``SAM3``, ``SAM3_LOAD_ON_STARTUP=1`` preloads the model at startup. ``SAM3_SHIM_ARCH``,
    ``SAM3_SHIM_GIT_COMMIT``, and ``SAM3_SHIM_VERSION`` fill the dashboard version, whose
    default label is ``sam3-shim``. Logger ``sam3_shim`` reports a failed invocation.

    Attributes:
        model: Upper-case model key, such as ``SAM3`` or ``YOLO26``.
        title: OpenAPI title for the model-specific service.
        function_name: Resolve the only dashboard function this service exposes.
        function_document: Build the dashboard document for discovery or a targeted lookup.
    """

    model: str
    title: str
    function_name: Callable[[], str]
    function_document: Callable[[str | None], dict[str, Any]]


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


def cvat_dashboard_versions(model: str) -> dict[str, Any]:
    """Resolve and build one model's Nuclio dashboard-version document.

    Args:
        model: Model key. The owner reads ``<model>_SHIM_ARCH``, ``<model>_SHIM_GIT_COMMIT``,
            and ``<model>_SHIM_VERSION``. The default label is the lower-case key plus
            ``-shim``.

    Returns:
        The dashboard metadata payload with the required Linux platform field.
    """

    prefix = f"{model}_SHIM"
    return {
        "dashboard": {
            "arch": os.environ.get(f"{prefix}_ARCH", "amd64"),
            "gitCommit": os.environ.get(f"{prefix}_GIT_COMMIT", "local"),
            "label": os.environ.get(f"{prefix}_VERSION", f"{model.lower()}-shim"),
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


class _DirectCvatRouteProvider:
    """Adapt one direct model shim to the canonical CVAT route contract."""

    def __init__(
        self,
        settings: CvatShimAppSettings,
        backend: CvatInvocationBackend,
    ) -> None:
        """Bind one model's settings, backend, and logger.

        Args:
            settings: Model-specific dashboard identity and failure policy.
            backend: Ready model-specific invocation backend.
        """

        self._settings = settings
        self._backend = backend
        self._logger = logging.getLogger(f"{settings.model.lower()}_shim")

    def versions(self) -> Mapping[str, Any]:
        """Return the direct model's environment-derived dashboard version."""

        return cvat_dashboard_versions(self._settings.model)

    def functions(self) -> Mapping[str, dict[str, Any]]:
        """Return the direct service's single current function document."""

        document = self._settings.function_document(None)
        return {document["metadata"]["name"]: document}

    def invoke(self, requested_name: str | None, payload: Any) -> Any:
        """Invoke this model after validating its public function identity.

        Args:
            requested_name: Function selected by the canonical target-header policy.
            payload: Parsed JSON request passed unchanged to the model backend.

        Returns:
            Model-specific JSON-compatible inference response.

        Raises:
            HTTPException: With status 404 for another function, 400 for invalid model input,
                or 503 for an unexpected model failure.
        """

        if requested_name != self._settings.function_name():
            raise HTTPException(status_code=404, detail="function not found")
        try:
            return self._backend.invoke(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            self._logger.exception("%s invocation failed", self._settings.model)
            raise HTTPException(status_code=503, detail=str(exc)) from exc


def create_cvat_shim_app(
    settings: CvatShimAppSettings,
    *,
    backend_factory: Callable[[], CvatInvocationBackend],
    backend: CvatInvocationBackend | None = None,
) -> FastAPI:
    """Create one CVAT-compatible model shim without merging model ownership.

    Args:
        settings: Model key, title, and dashboard function of one model.
        backend_factory: Construct the model backend when callers do not inject one.
        backend: Optional ready backend for unit tests or an explicitly composed service.

    Returns:
        An ASGI application exposing Nuclio versions, function discovery, invocation, and
        health endpoints.
    """

    resolved_backend = backend or backend_factory()

    @asynccontextmanager
    async def model_lifecycle(_: FastAPI) -> AsyncIterator[None]:
        """Preload only when the model-specific opt-in environment variable requests it."""
        if os.environ.get(f"{settings.model}_LOAD_ON_STARTUP", "0") == "1":
            preload = getattr(resolved_backend, "preload", None)
            if preload is not None:
                preload()
        yield

    app = FastAPI(title=settings.title, lifespan=model_lifecycle)
    register_cvat_api_routes(
        app,
        _DirectCvatRouteProvider(settings, resolved_backend),
    )
    return app


__all__ = [
    "CvatFunctionDocumentSettings",
    "CvatInvocationBackend",
    "CvatShimAppSettings",
    "backend_factory_from_environment",
    "build_cvat_function_document",
    "create_cvat_shim_app",
    "cvat_dashboard_versions",
    "decode_cvat_image",
    "mask_to_cvat_rle",
    "model_output_array",
]
