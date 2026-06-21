"""Runtime context helpers for production Dagster assets."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from map.ingestion.dagster_production_config import MAP_PRODUCTION_INGESTION_DEFAULTS


def production_config_from_context(context: Any, **overrides: Any) -> dict[str, Any]:
    """Return production defaults merged with Dagster op config and overrides.

    Args:
        context: Dagster execution context exposing an ``op_config`` mapping.
        overrides: Final values that should override defaults and op config.

    Returns:
        Production ingestion config for one asset materialization.
    """

    return {
        **MAP_PRODUCTION_INGESTION_DEFAULTS,
        **dict(context.op_config),
        **overrides,
    }


def stage_output_path(stage_output: Mapping[str, Any]) -> str:
    """Return the report output path from a previous production stage."""

    return str(stage_output["output_path"])


def registration_store_overrides(registration_output: Mapping[str, Any]) -> dict[str, str]:
    """Return store settings propagated from STAC registration to publish decisions."""

    return {
        "store_root": str(registration_output["store_root"]),
        "store_kind": str(registration_output["store_kind"]),
    }


def registration_publish_report(registration_output: Mapping[str, Any]) -> dict[str, Any]:
    """Return the minimal registration report consumed by the publish stage."""

    return {
        "summary": registration_output["summary"],
        "registered_dataset_ids": registration_output.get("registered_dataset_ids", []),
    }


__all__ = [
    "production_config_from_context",
    "registration_publish_report",
    "registration_store_overrides",
    "stage_output_path",
]
