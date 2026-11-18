"""Direct live-catalog aggregate, dataset, and pgSTAC surface regressions."""

from __future__ import annotations

from importlib import import_module
from importlib.util import find_spec
import inspect


def test_live_catalog_exposes_only_the_store_owner() -> None:
    """Keep SQL, schema, dataset, and pgSTAC helpers private to their owners."""

    module = import_module("ingestion.catalog.live_catalog")

    assert module.__all__ == ["LiveCatalogStore"]
    for name in (
        "DatasetRecord",
        "validate_dataset_record",
        "save_live_dataset",
        "load_live_assets",
        "load_live_products",
        "save_live_asset",
        "save_live_product",
        "initialize_live_catalog_schema",
        "json_adapter",
        "load_related",
        "previous_record",
        "upsert_boundary",
        "upsert_spatial_record",
        "upsert_sensor",
        "write_audit",
        "upsert_stac_collections",
        "upsert_stac_item",
    ):
        assert not hasattr(module, name)


def test_live_catalog_dataset_owners_have_direct_surfaces() -> None:
    """Keep dataset reads separate from audited SQL and review mutations."""

    query_module = import_module("ingestion.catalog.live_catalog_dataset_queries")
    write_module = import_module("ingestion.catalog.live_catalog_dataset_writes")

    assert find_spec("ingestion.live_catalog_datasets") is None
    assert query_module.__all__ == ["LiveDatasetQuery"]
    assert write_module.__all__ == ["LiveDatasetWriter"]
    for name in (
        "DatasetRecord",
        "previous_dataset_geometry",
        "previous_record",
        "write_audit",
        "dataset_geometry_params",
        "dataset_params",
        "geojson_text",
        "json_adapter",
        "review_reasons",
        "save_live_dataset",
    ):
        assert not hasattr(write_module, name)
    assert not hasattr(query_module, "save_live_dataset")


def test_live_catalog_stac_writer_exposes_only_its_operations() -> None:
    """Keep shared pgSTAC reads private and expose only typed operations."""

    module = import_module("ingestion.catalog.live_catalog_stac")

    assert module.__all__ == [
        "LiveStacCatalog",
        "pgstac_collection",
        "pgstac_item",
        "upsert_stac_collections",
        "upsert_stac_item",
    ]
    assert not hasattr(module, "write_audit")
    assert not hasattr(module, "json_adapter")
    assert "cursor.fetchone()" in inspect.getsource(module._pgstac_payload)
    for reader_name in ("pgstac_collection", "pgstac_item"):
        reader_source = inspect.getsource(getattr(module, reader_name))
        assert "return _pgstac_payload(" in reader_source
        assert "cursor.fetchone()" not in reader_source
