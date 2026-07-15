"""Build the run-config contract for selected sorted-set extraction."""

from __future__ import annotations

from typing import Any

from map.ingestion.dagster_sorted_extractor_config import (
    SORTED_EXTRACTOR_DEFAULTS as _SORTED_EXTRACTOR_DEFAULTS,
)


def map_sorted_extractor_run_config() -> dict[str, Any]:
    """Return Dagster run config that defaults to planning without extraction."""

    return {
        "ops": {
            "map_sorted_extractor": {
                "config": dict(_SORTED_EXTRACTOR_DEFAULTS),
            }
        }
    }


__all__ = ["map_sorted_extractor_run_config"]
