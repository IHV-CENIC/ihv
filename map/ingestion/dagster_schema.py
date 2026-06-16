"""Shared Dagster config-schema helpers for map ingestion."""

from __future__ import annotations

from typing import Any, Mapping


def config_schema_from_defaults(
    defaults: Mapping[str, Any],
    field_types: Mapping[str, Any],
) -> dict[str, Any]:
    """Build a Dagster config schema from a defaults mapping."""

    from dagster import Field  # type: ignore[import-not-found]

    return {
        name: Field(kind, default_value=defaults[name])
        for name, kind in field_types.items()
    }
