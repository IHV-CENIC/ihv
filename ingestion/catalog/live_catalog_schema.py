"""Execute the planned live map catalog schema through a database cursor."""

from __future__ import annotations

from typing import Any

from ingestion.catalog.live_catalog_schema_plan import (
    build_live_catalog_schema_plan as _build_live_catalog_schema_plan,
)


def initialize_live_catalog_schema(cursor: Any, schema: str) -> None:
    """Create live catalog objects and indexes in their required order.

    Args:
        cursor: Open DB-API cursor used by the caller's initialization transaction.
        schema: Trusted PostGIS schema containing the live catalog.
    """

    plan = _build_live_catalog_schema_plan(schema)
    for statement in plan.statements:
        cursor.execute(statement)


__all__ = ["initialize_live_catalog_schema"]
