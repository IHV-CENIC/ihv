"""Compose one YOLO26 detector into the shared CVAT HTTP application."""

from __future__ import annotations

from fastapi import FastAPI

from vision.cvat.cvat_shim_contracts import CvatDashboardVersionSettings, CvatShimAppSettings
from vision.cvat.cvat_shim_http import create_cvat_shim_app
from vision.yolo26_shim.backends import DetectorBackend, yolo26_backend_from_env
from vision.yolo26_shim.cvat import function_document, function_name


def create_app(backend: DetectorBackend | None = None) -> FastAPI:
    """Create YOLO26's CVAT detector API without eager model loading.

    Args:
        backend: Optional detector backend, primarily for controlled tests.

    Returns:
        The shared CVAT route application configured with the selected YOLO26 role.
    """

    return create_cvat_shim_app(
        CvatShimAppSettings(
            title="CVAT YOLO26 Detector Shim",
            preload_environment="YOLO26_LOAD_ON_STARTUP",
            logger_name="yolo26_shim",
            failure_label="YOLO26",
            function_name=function_name,
            function_document=function_document,
            dashboard_version=CvatDashboardVersionSettings(
                environment_prefix="YOLO26_SHIM",
                default_label="yolo26-shim",
            ),
        ),
        backend_factory=yolo26_backend_from_env,
        backend=backend,
    )


app = create_app()
