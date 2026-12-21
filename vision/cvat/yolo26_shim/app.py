"""Compose one YOLO26 detector into the shared CVAT HTTP application."""

from __future__ import annotations

from fastapi import FastAPI
from vision.cvat.cvat_shim import CvatShimAppSettings, create_cvat_shim_app
from vision.cvat.yolo26_shim.backends import DetectorBackend, yolo26_backend_from_env
from vision.cvat.yolo26_shim.cvat import function_document, function_name


def create_app(backend: DetectorBackend | None = None) -> FastAPI:
    """Create YOLO26's CVAT detector API without eager model loading.

    Args:
        backend: Optional detector backend, primarily for controlled tests.

    Returns:
        The shared CVAT route application configured with the selected YOLO26 role.
    """

    return create_cvat_shim_app(
        CvatShimAppSettings(
            model="YOLO26",
            title="CVAT YOLO26 Detector Shim",
            function_name=function_name,
            function_document=function_document,
        ),
        backend_factory=yolo26_backend_from_env,
        backend=backend,
    )


app = create_app()
