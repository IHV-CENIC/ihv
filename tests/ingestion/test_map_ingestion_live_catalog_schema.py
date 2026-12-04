"""Regression tests for live catalog DDL planning and execution ownership."""

from __future__ import annotations

from ingestion.catalog import live_catalog_schema
from ingestion.catalog import live_catalog_schema_plan

_CATALOG_RELATIONS = (
    "map_catalog_datasets",
    "map_catalog_assets",
    "map_catalog_products",
    "map_catalog_review_queue",
    "map_catalog_boundaries",
    "map_catalog_sensors",
    "map_catalog_gis_archives",
    "map_catalog_gis_features",
    "map_catalog_gis_resources",
    "map_catalog_capture_paths",
    "map_catalog_dataset_footprints",
    "map_catalog_probe_depths",
    "map_catalog_audit",
)


class _RecordingCursor:
    """Retain schema statements submitted by the executor."""

    def __init__(self) -> None:
        """Initialize empty statement history."""

        self.statements: list[str] = []

    def execute(self, statement: str) -> None:
        """Record one submitted DDL statement.

        Args:
            statement: Complete SQL statement selected by the schema executor.
        """

        self.statements.append(statement)


def test_schema_plan_exposes_exact_direct_surface() -> None:
    """Keep typed DDL planning separate from the cursor execution surface."""

    assert live_catalog_schema_plan.__all__ == [
        "LiveCatalogSchemaPlan",
        "build_live_catalog_schema_plan",
    ]
    assert live_catalog_schema.__all__ == ["initialize_live_catalog_schema"]
    for moved_name in ("LiveCatalogSchemaPlan", "build_live_catalog_schema_plan"):
        assert moved_name not in vars(live_catalog_schema)


def test_schema_plan_orders_objects_before_indexes() -> None:
    """Declare every relation and additive migration before its dependent indexes."""

    plan = live_catalog_schema_plan.build_live_catalog_schema_plan("gis")
    object_sql = "\n".join(plan.object_statements)
    index_sql = "\n".join(plan.index_statements)

    assert len(plan.object_statements) == 16
    assert len(plan.index_statements) == 9
    assert plan.statements == (*plan.object_statements, *plan.index_statements)
    assert plan.object_statements[:2] == (
        "create extension if not exists postgis",
        "create schema if not exists gis",
    )
    for relation in _CATALOG_RELATIONS:
        assert f"create table if not exists gis.{relation}" in object_sql
    assert "add column if not exists altitude_asl_m double precision" in object_sql
    assert "create index" not in object_sql
    assert index_sql.count("create index if not exists") == 9


def test_schema_plan_applies_the_requested_schema_to_catalog_sql() -> None:
    """Render every relation and index target under the caller's trusted schema."""

    plan = live_catalog_schema_plan.build_live_catalog_schema_plan("field_map")

    assert all("field_map" in statement for statement in plan.object_statements[1:])
    assert all("field_map" in statement for statement in plan.index_statements)
    assert all("gis." not in statement for statement in plan.statements)


def test_schema_executor_submits_the_complete_plan_in_order() -> None:
    """Execute the direct plan without retaining DDL in the cursor owner."""

    cursor = _RecordingCursor()
    expected = live_catalog_schema_plan.build_live_catalog_schema_plan("gis")

    live_catalog_schema.initialize_live_catalog_schema(cursor, "gis")

    assert tuple(cursor.statements) == expected.statements
