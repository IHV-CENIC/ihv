"""Project durable outputs between production Dagster asset stages."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def stage_output_path(stage_output: Mapping[str, Any]) -> str:
    """Return the report output path from a previous production stage.

    Args:
        stage_output: Materialized stage payload containing ``output_path``.

    Returns:
        String form of the required report path.

    Raises:
        KeyError: If the upstream stage omitted ``output_path``.
    """

    return str(stage_output["output_path"])


def registration_store_overrides(registration_output: Mapping[str, Any]) -> dict[str, str]:
    """Return store settings propagated from STAC registration to publish decisions.

    Args:
        registration_output: Registration-stage payload containing its durable catalog store.

    Returns:
        String-valued store root and kind for the publish-stage runtime config.

    Raises:
        KeyError: If either required store value is absent.
    """

    return {
        "store_root": str(registration_output["store_root"]),
        "store_kind": str(registration_output["store_kind"]),
    }


def registration_publish_report(registration_output: Mapping[str, Any]) -> dict[str, Any]:
    """Return the minimal registration report consumed by the publish stage.

    Args:
        registration_output: Registration-stage payload with summary and optional dataset IDs.

    Returns:
        Registration summary and a stable list of registered dataset IDs.

    Raises:
        KeyError: If the registration summary is absent.
    """

    return {
        "summary": registration_output["summary"],
        "registered_dataset_ids": registration_output.get("registered_dataset_ids", []),
    }


__all__ = [
    "registration_publish_report",
    "registration_store_overrides",
    "stage_output_path",
]
