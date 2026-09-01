"""Regression coverage for repository-wide deterministic count summaries."""

from __future__ import annotations

from importlib import import_module
from importlib.util import find_spec
from pathlib import Path

from dashboard.influxdb import (
    fleet_backfill_reporting,
    fleet_backfill_source_planning,
)
from dashboard.thingsboard import (
    backfill_hybrid_gdd,
    block_gdd_reporting,
    ksts_archive_source,
)
from map.ingestion import review_table_rendering
from scripts import summary_values
from scripts.ihv_sorter import report_section_chunks


MAP_COUNT_CONSUMERS = (
    "map.ingestion.asset_organizer",
    "map.ingestion.derivative_planning",
    "map.ingestion.i360_stitch_manifest",
    "map.ingestion.metadata_set_validation",
    "map.ingestion.publish_service",
    "map.ingestion.report_update_helpers",
    "map.ingestion.review_queue",
    "map.ingestion.sorted_metadata_report_merge",
    "map.ingestion.sorted_metadata_report_payload",
    "map.ingestion.sorted_odm_registration",
    "map.ingestion.spatial_classifier",
    "map.ingestion.split_candidate_sections",
    "map.ingestion.stac_registrar",
    "map.ingestion.storage_locations",
    "map.ingestion.unsorted_intake_extracted_metadata",
    "map.ingestion.unsorted_intake_report_payload",
)


def test_sorted_string_counts_coerces_before_counting_and_sorts_keys() -> None:
    """Preserve string collisions, false-like values, and lexical insertion order."""

    values = (value for value in [2, "2", None, "", False, 2])

    assert list(summary_values.sorted_string_counts(values).items()) == [
        ("", 1),
        ("2", 3),
        ("False", 1),
        ("None", 1),
    ]
    assert summary_values.__all__ == ["format_count", "sorted_string_counts"]


def test_format_count_preserves_units_and_optional_grouping() -> None:
    """Share singular selection without changing caller-owned number grouping."""

    assert summary_values.format_count(None, "file", "files") == "0 files"
    assert summary_values.format_count(1, "file", "files") == "1 file"
    assert summary_values.format_count(1_200, "file", "files") == "1200 files"
    assert (
        summary_values.format_count(
            "1200",
            "source set",
            "source sets",
            group_thousands=True,
        )
        == "1,200 source sets"
    )


def test_report_consumers_use_shared_count_formatting_directly() -> None:
    """Retire local plural branches from sorter and review-table rendering."""

    assert report_section_chunks._format_count is summary_values.format_count
    assert review_table_rendering._format_count is summary_values.format_count

    review_source = Path(review_table_rendering.__file__).read_text(encoding="utf-8")
    for retired_helper in ("_source_set_count_text", "_row_count_text"):
        assert f"def {retired_helper}(" not in review_source
    sorter_source = Path(report_section_chunks.__file__).read_text(encoding="utf-8")
    assert "count_unit = singular_unit if count == 1 else plural_unit" not in sorter_source


def test_map_consumers_use_the_repository_summary_owner() -> None:
    """Retire the map-local module without leaving import or forwarding compatibility."""

    assert find_spec("map.ingestion.summary_helpers") is None
    for module_name in MAP_COUNT_CONSUMERS:
        consumer = import_module(module_name)
        imported_owner = getattr(
            consumer,
            "_sorted_string_counts",
            getattr(consumer, "sorted_string_counts", None),
        )
        assert imported_owner is summary_values.sorted_string_counts


def test_dashboard_consumers_use_the_repository_summary_owner_directly() -> None:
    """Keep report schemas local while retiring the fleet measurement-count facade."""

    for consumer in (
        backfill_hybrid_gdd,
        block_gdd_reporting,
        fleet_backfill_reporting,
        fleet_backfill_source_planning,
        ksts_archive_source,
    ):
        assert consumer._sorted_string_counts is summary_values.sorted_string_counts
    assert not hasattr(fleet_backfill_reporting, "measurement_counts")
    assert fleet_backfill_reporting.__all__ == ["build_fleet_backfill_report"]
