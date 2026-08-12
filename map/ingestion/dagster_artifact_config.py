"""Define the shared S3 root for intermediate Dagster artifacts."""

from __future__ import annotations

import os as _os


DEFAULT_DAGSTER_S3_ARTIFACT_ROOT = "s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion"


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


__all__ = ["DEFAULT_DAGSTER_S3_ARTIFACT_ROOT", "dagster_artifact_root_default"]
