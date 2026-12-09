"""Define where map-ingestion Dagster jobs write reports and intermediate artifacts.

Reports go to the worker PVC below ``DAGSTER_REPORT_DIR``. Write-heavy intermediate
artifacts go below the S3 root that ``dagster_artifact_root_default`` returns.
"""

from __future__ import annotations

import os as _os


DEFAULT_DAGSTER_S3_ARTIFACT_ROOT = "s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion"
DAGSTER_REPORT_DIR = "/var/lib/map-ingestion/reports"


def dagster_artifact_root_default(*parts: str) -> str:
    """Return the configured S3-backed root for intermediate Dagster artifacts.

    Args:
        *parts: Optional path components appended below the configured artifact root.

    Returns:
        The configured artifact root with empty or slash-padded components normalized.
    """

    root = _os.environ.get(
        "MAP_DAGSTER_ARTIFACT_ROOT",
        DEFAULT_DAGSTER_S3_ARTIFACT_ROOT,
    )
    clean_parts = [part.strip("/") for part in parts if part.strip("/")]
    return "/".join([root.rstrip("/"), *clean_parts])


def dagster_report_path(name: str) -> str:
    """Return the default PVC path of one report file or directory.

    Args:
        name: File or directory name below ``DAGSTER_REPORT_DIR``.

    Returns:
        The absolute report path on the ingestion worker PVC.
    """

    return f"{DAGSTER_REPORT_DIR}/{name}"


__all__ = [
    "DAGSTER_REPORT_DIR",
    "DEFAULT_DAGSTER_S3_ARTIFACT_ROOT",
    "dagster_artifact_root_default",
    "dagster_report_path",
]
