"""Compose SAM3's backend and metadata into the shared CVAT HTTP application."""

from __future__ import annotations

from fastapi import FastAPI

from vision.cvat.cvat_shim_contracts import CvatDashboardVersionSettings, CvatShimAppSettings
from vision.cvat.cvat_shim_http import create_cvat_shim_app
from vision.sam3_shim.backends import SegmentationBackend, sam3_backend_from_env
from vision.sam3_shim.cvat import function_document, function_name


def create_app(backend: SegmentationBackend | None = None) -> FastAPI:
    """Create SAM3's CVAT API while retaining its backend injection seam.

    Args:
        backend: Optional SAM3 inference backend, primarily for controlled tests.

    Returns:
        The shared CVAT route application configured with SAM3's public contract.
    """

    return create_cvat_shim_app(
        CvatShimAppSettings(
            title="CVAT SAM3 Nuclio Shim",
            preload_environment="SAM3_LOAD_ON_STARTUP",
            logger_name="sam3_shim",
            failure_label="SAM3",
            function_name=function_name,
            function_document=function_document,
            dashboard_version=CvatDashboardVersionSettings(
                environment_prefix="SAM3_SHIM",
                default_label="sam3-shim",
            ),
        ),
        backend_factory=sam3_backend_from_env,
        backend=backend,
    )


app = create_app()
