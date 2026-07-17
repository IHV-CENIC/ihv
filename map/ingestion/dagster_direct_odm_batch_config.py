"""Environment-backed defaults for the approved capacity-driven ODM batch."""

from __future__ import annotations

import os as _os
from typing import Any

from map.ingestion.dagster_env import bool_env as _bool_env

DIRECT_ODM_BATCH_REPORT_DIR = "/var/lib/map-ingestion/reports"


def direct_odm_batch_defaults() -> dict[str, Any]:
    """Return safe defaults for the durable direct-ODM batch advance job."""

    return {
        "approval_manifest_path": _os.environ.get(
            "MAP_DIRECT_ODM_BATCH_APPROVAL_MANIFEST",
            f"{DIRECT_ODM_BATCH_REPORT_DIR}/direct-odm-batch-approval.json",
        ),
        "approved_by": _os.environ.get("MAP_DIRECT_ODM_BATCH_APPROVED_BY", "operator"),
        "create_approval": _bool_env("MAP_DIRECT_ODM_BATCH_CREATE_APPROVAL", False),
        "metadata_report_path": _os.environ.get(
            "MAP_DIRECT_ODM_BATCH_METADATA_REPORT_PATH",
            f"{DIRECT_ODM_BATCH_REPORT_DIR}/sorted-media-metadata-report.json",
        ),
        "report_root": _os.environ.get(
            "MAP_DIRECT_ODM_BATCH_REPORT_ROOT", DIRECT_ODM_BATCH_REPORT_DIR
        ),
        "store_kind": _os.environ.get("MAP_DIRECT_ODM_BATCH_STORE_KIND", "local"),
        "store_root": _os.environ.get(
            "MAP_DIRECT_ODM_BATCH_STORE_ROOT",
            f"{DIRECT_ODM_BATCH_REPORT_DIR}/direct-odm-batch-catalog",
        ),
        "submit": _bool_env("MAP_DIRECT_ODM_BATCH_SUBMIT", False),
        "titiler_url": _os.environ.get(
            "MAP_DIRECT_ODM_BATCH_TITILER_URL",
            "http://map-titiler.ihv-cenic.svc:8000",
        ),
    }


DIRECT_ODM_BATCH_DEFAULTS = direct_odm_batch_defaults()

__all__ = [
    "DIRECT_ODM_BATCH_DEFAULTS",
    "DIRECT_ODM_BATCH_REPORT_DIR",
    "direct_odm_batch_defaults",
]
