"""Tests for the report-to-dataset metadata owner."""

from __future__ import annotations

from importlib import import_module

from map.ingestion.stac_dataset_metadata import group_derivative_jobs_by_set


def test_group_derivative_jobs_by_set_ignores_malformed_rows() -> None:
    """Derivative planning rows should group by set ID without leaking malformed values."""

    assert group_derivative_jobs_by_set(
        [
            {"set_id": "m3m-001", "product_name": "cog"},
            {"set_id": "m3m-001", "product_name": "thumbnail"},
            {"product_name": "missing-set"},
            "invalid-row",
        ]
    ) == {
        "m3m-001": [
            {"set_id": "m3m-001", "product_name": "cog"},
            {"set_id": "m3m-001", "product_name": "thumbnail"},
        ]
    }


def test_stac_registrar_exposes_only_registration_operations() -> None:
    """Catalog registration should not re-export report metadata implementation helpers."""

    module = import_module("map.ingestion.stac_registrar")

    assert module.__all__ == [
        "register_report_stac_items",
        "register_report_stac_items_from_path",
    ]
    assert not hasattr(module, "build_dataset_metadata")
    assert not hasattr(module, "group_derivative_jobs_by_set")
