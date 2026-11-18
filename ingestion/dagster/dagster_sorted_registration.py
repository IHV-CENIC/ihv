"""Sorted-media registration helpers for standalone Dagster assets."""

from __future__ import annotations

import os
from typing import Any, Mapping

from ingestion.catalog.catalog_backends import (
    catalog_store_from_config as _catalog_store_from_config,
)
from ingestion.sorting.sorted_media_registration import register_sorted_media_scan
from common.values.numeric_values import positive_int_or_none as _positive_int_or_none


def sorted_registration_summary(
    config: Mapping[str, Any],
    *,
    default_store_root: str,
) -> dict[str, Any]:
    """Batch-register discovered sorted S3 media sets for a Dagster asset.

    Args:
        config: Dagster op config with the source ``s3_uri``, store settings,
            optional endpoint override, and optional scan limits.
        default_store_root: Local catalog root used when ``config`` selects the
            default local store.

    Returns:
        Registration summary fields from the pipeline plus the selected store
        root and store kind for Dagster metadata.
    """

    summary = register_sorted_media_scan(
        _catalog_store_from_config(config, default_store_root),
        uri=str(config["s3_uri"]),
        endpoint_url=config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL"),
        max_sets=_positive_int_or_none(config.get("max_sets")),
        sample_limit=config.get("sample_limit", 25),
    )
    return {
        **summary,
        "store_root": config["store_root"],
        "store_kind": config.get("store_kind", "local"),
    }


__all__ = ["sorted_registration_summary"]
