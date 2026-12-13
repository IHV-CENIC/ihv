"""Name the source of every catalog change in the live and local audit rows."""

from __future__ import annotations

import os


def catalog_change_source() -> str:
    """Return the audit source label applied to every catalog mutation.

    Returns:
        Configured source label, or the stable local-catalog default.
    """

    return os.environ.get("MAP_INGESTION_CHANGE_SOURCE", "local_catalog_store")


__all__ = ["catalog_change_source"]
