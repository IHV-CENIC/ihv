"""Normalize links from source datasets to planned or generated derived products."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from common.values.text_values import stripped_text as _stripped_text

VEGETATION_INDEX_PRODUCT_NAMES = frozenset({"ndvi", "ndvi-cog", "ndvi_cog"})
VEGETATION_INDEX_PRODUCT_TYPES = frozenset({"ndvi_cog", "vegetation_index"})

PRODUCT_LINK_FIELDS = (
    ("destination_prefix", "destination_prefix"),
    ("destination_uri", "destination_uri"),
    ("job_id", "job_id"),
    ("product_name", "product_name"),
    ("product_type", "product_type"),
    ("required_tool", "required_tool"),
    ("set_id", "source_set_id"),
    ("source_asset_class", "source_asset_class"),
    ("source_prefix", "source_prefix"),
    ("source_uri", "source_uri"),
    ("status", "status"),
)


def vegetation_index_product_links(
    jobs: Iterable[Mapping[str, Any]],
) -> list[dict[str, str]]:
    """Return stable vegetation-index product links from derivative job rows."""

    links: list[dict[str, str]] = []
    for job in jobs:
        if not _is_vegetation_index_product(job):
            continue
        link = _product_link(job)
        if link:
            links.append(link)
    return links


def _is_vegetation_index_product(job: Mapping[str, Any]) -> bool:
    """Return whether a derivative job represents an NDVI or vegetation-index output."""

    product_name = _stripped_text(job.get("product_name")).lower()
    product_type = _stripped_text(job.get("product_type")).lower()
    return (
        product_name in VEGETATION_INDEX_PRODUCT_NAMES
        or product_type in VEGETATION_INDEX_PRODUCT_TYPES
    )


def _product_link(job: Mapping[str, Any]) -> dict[str, str]:
    """Return a compact link payload for a derived product job."""

    link = {
        target: value
        for source, target in PRODUCT_LINK_FIELDS
        for value in [_stripped_text(job.get(source))]
        if value
    }
    if not link.get("destination_prefix") and not link.get("destination_uri"):
        return {}
    return link
