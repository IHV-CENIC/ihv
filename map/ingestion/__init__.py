"""Map dataset ingestion helpers.

This package exposes the public map-ingestion helper surface lazily. Direct
submodule imports such as ``map.ingestion.spatial_kml`` stay lightweight for
standalone sorter jobs that only need shared KML parsing, while existing
``from map.ingestion import ...`` callers keep the same exported names.
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

_EXPORTS = {
    "CatalogSearchQuery": ("map.ingestion.stac", "CatalogSearchQuery"),
    "DEFAULT_BOUNDARY_SOURCE": ("map.ingestion.boundaries", "DEFAULT_BOUNDARY_SOURCE"),
    "DEFAULT_BOUNDARY_TYPE": ("map.ingestion.boundaries", "DEFAULT_BOUNDARY_TYPE"),
    "DEFAULT_INFLUX_DEVICE_SOURCE": (
        "map.ingestion.sensors",
        "DEFAULT_INFLUX_DEVICE_SOURCE",
    ),
    "DEFAULT_SENSOR_SOURCE": ("map.ingestion.sensors", "DEFAULT_SENSOR_SOURCE"),
    "DEFAULT_SORTED_MEDIA_URI": ("map.ingestion.s3_scanner", "DEFAULT_SORTED_MEDIA_URI"),
    "DEFAULT_UNSORTED_MEDIA_URI": (
        "map.ingestion.unsorted_intake",
        "DEFAULT_UNSORTED_MEDIA_URI",
    ),
    "DatasetRecord": ("map.ingestion.contracts", "DatasetRecord"),
    "LiveCatalogStore": ("map.ingestion.live_catalog", "LiveCatalogStore"),
    "MediaClassification": ("map.ingestion.classifier", "MediaClassification"),
    "MetadataReportOptions": ("map.ingestion.metadata_report", "MetadataReportOptions"),
    "NoteRecord": ("map.ingestion.contracts", "NoteRecord"),
    "ReviewActionWorkflowRequest": (
        "map.ingestion.review_action_requests",
        "ReviewActionWorkflowRequest",
    ),
    "SortedMediaScan": ("map.ingestion.s3_scanner", "SortedMediaScan"),
    "SortedMediaSet": ("map.ingestion.s3_scanner", "SortedMediaSet"),
    "SortedPathParts": ("map.ingestion.sorted_paths", "SortedPathParts"),
    "UnsortedIntakeOptions": ("map.ingestion.unsorted_intake", "UnsortedIntakeOptions"),
    "ValidationError": ("map.ingestion.contracts", "ValidationError"),
    "apply_publish_report": ("map.ingestion.publish_service", "apply_publish_report"),
    "apply_publish_report_from_path": (
        "map.ingestion.publish_service",
        "apply_publish_report_from_path",
    ),
    "apply_review_actions": ("map.ingestion.review_action_updates", "apply_review_actions"),
    "attach_asset": ("map.ingestion.pipeline", "attach_asset"),
    "boundary_records_from_source": (
        "map.ingestion.boundaries",
        "boundary_records_from_source",
    ),
    "build_asset_organization_report": (
        "map.ingestion.asset_organizer",
        "build_asset_organization_report",
    ),
    "build_capture_geometry": ("map.ingestion.spatial_geometry", "build_capture_geometry"),
    "build_derivative_generation_report": (
        "map.ingestion.derivative_generator",
        "build_derivative_generation_report",
    ),
    "build_sorting_approval_plan": (
        "map.ingestion.sorting_approval",
        "build_sorting_approval_plan",
    ),
    "build_sorting_rollback_plan": (
        "map.ingestion.sorting_approval",
        "build_sorting_rollback_plan",
    ),
    "build_sorted_media_metadata_report": (
        "map.ingestion.metadata_report",
        "build_sorted_media_metadata_report",
    ),
    "build_spatial_classification_report": (
        "map.ingestion.spatial_classifier",
        "build_spatial_classification_report",
    ),
    "build_spatial_record_candidates": (
        "map.ingestion.spatial_geometry",
        "build_spatial_record_candidates",
    ),
    "build_storage_location_report": (
        "map.ingestion.storage_locations",
        "build_storage_location_report",
    ),
    "build_unsorted_media_intake_report": (
        "map.ingestion.unsorted_intake",
        "build_unsorted_media_intake_report",
    ),
    "build_unsorted_review_table": (
        "map.ingestion.review_table",
        "build_unsorted_review_table",
    ),
    "classify_sorted_media_set": (
        "map.ingestion.classifier",
        "classify_sorted_media_set",
    ),
    "classify_unsorted_report_spatially": (
        "map.ingestion.spatial_classifier",
        "classify_unsorted_report_spatially",
    ),
    "dataset_metadata_from_sorted_set": (
        "map.ingestion.sorted_paths",
        "dataset_metadata_from_sorted_set",
    ),
    "dataset_to_stac_item": ("map.ingestion.stac_serialization", "dataset_to_stac_item"),
    "initial_stac_collections": (
        "map.ingestion.stac_serialization",
        "initial_stac_collections",
    ),
    "locate_report_storage": ("map.ingestion.storage_locations", "locate_report_storage"),
    "organize_unsorted_report_assets": (
        "map.ingestion.asset_organizer",
        "organize_unsorted_report_assets",
    ),
    "parse_review_sheet": ("map.ingestion.review_decisions", "parse_review_sheet"),
    "parse_sorted_set_path": ("map.ingestion.sorted_paths", "parse_sorted_set_path"),
    "plan_derivatives_for_report": (
        "map.ingestion.derivative_generator",
        "plan_derivatives_for_report",
    ),
    "process_dataset": ("map.ingestion.pipeline", "process_dataset"),
    "processed_prefix": ("map.ingestion.prefixes", "processed_prefix"),
    "publish_dataset": ("map.ingestion.pipeline", "publish_dataset"),
    "register_dataset": ("map.ingestion.pipeline", "register_dataset"),
    "register_report_stac_items": (
        "map.ingestion.stac_registrar",
        "register_report_stac_items",
    ),
    "register_report_stac_items_from_path": (
        "map.ingestion.stac_registrar",
        "register_report_stac_items_from_path",
    ),
    "register_sorted_media_scan": (
        "map.ingestion.pipeline",
        "register_sorted_media_scan",
    ),
    "run_rollback_request": ("map.ingestion.review_action_s3", "run_rollback_request"),
    "scan_sorted_media": ("map.ingestion.s3_scanner", "scan_sorted_media"),
    "search_datasets": ("map.ingestion.pipeline", "search_datasets"),
    "sensor_records_from_csv": ("map.ingestion.sensors", "sensor_records_from_csv"),
    "sorted_set_prefix": ("map.ingestion.prefixes", "sorted_set_prefix"),
    "unsorted_set_prefix": ("map.ingestion.prefixes", "unsorted_set_prefix"),
    "validate_dataset_record": ("map.ingestion.contracts", "validate_dataset_record"),
    "validate_note_record": ("map.ingestion.contracts", "validate_note_record"),
    "write_asset_organization_report": (
        "map.ingestion.asset_organizer",
        "write_asset_organization_report",
    ),
    "write_derivative_generation_report": (
        "map.ingestion.derivative_generator",
        "write_derivative_generation_report",
    ),
    "write_review_action_workflow": (
        "map.ingestion.review_actions",
        "write_review_action_workflow",
    ),
    "write_sorted_media_metadata_report": (
        "map.ingestion.metadata_report",
        "write_sorted_media_metadata_report",
    ),
    "write_sorting_approval_workflow": (
        "map.ingestion.sorting_approval",
        "write_sorting_approval_workflow",
    ),
    "write_spatial_classification_report": (
        "map.ingestion.spatial_classifier",
        "write_spatial_classification_report",
    ),
    "write_storage_location_report": (
        "map.ingestion.storage_locations",
        "write_storage_location_report",
    ),
    "write_unsorted_media_intake_report": (
        "map.ingestion.unsorted_intake",
        "write_unsorted_media_intake_report",
    ),
    "write_unsorted_review_table_artifacts": (
        "map.ingestion.review_table",
        "write_unsorted_review_table_artifacts",
    ),
}

__all__ = sorted(_EXPORTS)


def __getattr__(name: str) -> Any:
    """Resolve a public map-ingestion export on first access."""
    try:
        module_name, attribute_name = _EXPORTS[name]
    except KeyError as exc:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from exc
    value = getattr(import_module(module_name), attribute_name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    """Return the normal module names plus lazy public exports."""
    return sorted(set(globals()) | set(__all__))
