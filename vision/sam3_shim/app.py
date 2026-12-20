"""Compose SAM3's backend and metadata into the shared CVAT HTTP application.

The same app also serves the Label Studio ML backend routes, so both tools share one model.
"""

from __future__ import annotations

from fastapi import FastAPI

from vision.cvat.cvat_shim import CvatShimAppSettings, create_cvat_shim_app
from vision.sam3_shim.backends import SegmentationBackend, sam3_backend_from_env
from vision.sam3_shim.cvat import function_document, function_name
from vision.sam3_shim.label_studio import label_studio_router


def create_app(backend: SegmentationBackend | None = None) -> FastAPI:
    """Create SAM3's CVAT API while retaining its backend injection seam.

    Args:
        backend: Optional SAM3 inference backend, primarily for controlled tests.

    Returns:
        The shared CVAT route application configured with SAM3's public contract, plus the
        Label Studio ML backend routes on the same backend.
    """

    resolved = backend or sam3_backend_from_env()
    app = create_cvat_shim_app(
        CvatShimAppSettings(
            model="SAM3",
            title="CVAT SAM3 Nuclio Shim",
            function_name=function_name,
            function_document=function_document,
        ),
        backend_factory=sam3_backend_from_env,
        backend=resolved,
    )
    app.include_router(label_studio_router(resolved))
    return app


app = create_app()
