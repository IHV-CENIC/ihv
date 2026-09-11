"""Build the safe run-config contract for selected sorted-set extraction.

The selected extractor job consumes this owner while ``dagster_run_config_helpers``
owns the common Dagster ``ops`` envelope.
"""

from __future__ import annotations

from typing import Any as _Any

from ingestion.dagster.dagster_sorted_extractor_config import (
    SORTED_EXTRACTOR_DEFAULTS as _SORTED_EXTRACTOR_DEFAULTS,
)
from ingestion.dagster.dagster_run_config_helpers import (
    ops_run_config as _ops_run_config,
)


def map_sorted_extractor_run_config() -> dict[str, _Any]:
    """Return selected-extractor config that plans without downloading media.

    Returns:
        Dagster config for the selected extractor asset. Extraction remains
        disabled until an operator explicitly enables it.
    """

    return _ops_run_config({"map_sorted_extractor": _SORTED_EXTRACTOR_DEFAULTS})


__all__ = ["map_sorted_extractor_run_config"]
