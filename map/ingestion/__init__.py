"""Map dataset ingestion helpers.

This package provides the first implementation slice for the map ingestion plan: data-contract
validation, IHV S3 prefix generation, filesystem-backed catalog writes for local development,
and CLI/Dagster entrypoints that can later be wired to PostGIS, pgSTAC, and S3 clients.
"""

from map.ingestion.contracts import (
    DatasetRecord,
    NoteRecord,
    ValidationError,
    validate_dataset_record,
    validate_note_record,
)
from map.ingestion.asset_organizer import (
    build_asset_organization_report,
    organize_unsorted_report_assets,
    write_asset_organization_report,
)
from map.ingestion.boundaries import (
    DEFAULT_BOUNDARY_SOURCE,
    DEFAULT_BOUNDARY_TYPE,
    boundary_records_from_source,
)
from map.ingestion.classifier import MediaClassification, classify_sorted_media_set
from map.ingestion.derivative_generator import (
    build_derivative_generation_report,
    plan_derivatives_for_report,
    write_derivative_generation_report,
)
from map.ingestion.live_catalog import LiveCatalogStore
from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report,
    write_sorted_media_metadata_report,
)
from map.ingestion.pipeline import (
    attach_asset,
    process_dataset,
    publish_dataset,
    register_dataset,
    register_sorted_media_scan,
    search_datasets,
)
from map.ingestion.review_table import (
    build_unsorted_review_table,
    write_unsorted_review_table_artifacts,
)
from map.ingestion.review_actions import (
    ReviewActionWorkflowRequest,
    write_review_action_workflow,
)
from map.ingestion.review_action_updates import apply_review_actions
from map.ingestion.review_action_s3 import run_rollback_request
from map.ingestion.review_decisions import parse_review_sheet
from map.ingestion.prefixes import processed_prefix, sorted_set_prefix, unsorted_set_prefix
from map.ingestion.publish_service import (
    apply_publish_report,
    apply_publish_report_from_path,
)
from map.ingestion.s3_scanner import (
    DEFAULT_SORTED_MEDIA_URI,
    SortedMediaScan,
    SortedMediaSet,
    scan_sorted_media,
)
from map.ingestion.sensors import DEFAULT_SENSOR_SOURCE, sensor_records_from_csv
from map.ingestion.spatial_classifier import (
    build_spatial_classification_report,
    classify_unsorted_report_spatially,
    write_spatial_classification_report,
)
from map.ingestion.spatial_geometry import (
    build_capture_geometry,
    build_spatial_record_candidates,
)
from map.ingestion.storage_locations import (
    build_storage_location_report,
    locate_report_storage,
    write_storage_location_report,
)
from map.ingestion.sorting_approval import (
    build_sorting_approval_plan,
    build_sorting_rollback_plan,
    write_sorting_approval_workflow,
)
from map.ingestion.sorted_paths import (
    SortedPathParts,
    dataset_metadata_from_sorted_set,
    parse_sorted_set_path,
)
from map.ingestion.stac import (
    CatalogSearchQuery,
)
from map.ingestion.stac_registrar import (
    register_report_stac_items,
    register_report_stac_items_from_path,
)
from map.ingestion.stac_serialization import (
    dataset_to_stac_item,
    initial_stac_collections,
)
from map.ingestion.unsorted_intake import (
    DEFAULT_UNSORTED_MEDIA_URI,
    UnsortedIntakeOptions,
    build_unsorted_media_intake_report,
    write_unsorted_media_intake_report,
)

__all__ = [
    "CatalogSearchQuery",
    "DEFAULT_BOUNDARY_SOURCE",
    "DEFAULT_BOUNDARY_TYPE",
    "DEFAULT_SENSOR_SOURCE",
    "DEFAULT_SORTED_MEDIA_URI",
    "DEFAULT_UNSORTED_MEDIA_URI",
    "DatasetRecord",
    "MediaClassification",
    "MetadataReportOptions",
    "LiveCatalogStore",
    "NoteRecord",
    "ReviewActionWorkflowRequest",
    "SortedMediaScan",
    "SortedMediaSet",
    "SortedPathParts",
    "UnsortedIntakeOptions",
    "ValidationError",
    "attach_asset",
    "apply_publish_report",
    "apply_publish_report_from_path",
    "apply_review_actions",
    "build_asset_organization_report",
    "build_capture_geometry",
    "build_spatial_classification_report",
    "boundary_records_from_source",
    "build_storage_location_report",
    "build_sorting_approval_plan",
    "build_sorting_rollback_plan",
    "build_derivative_generation_report",
    "build_spatial_record_candidates",
    "build_sorted_media_metadata_report",
    "build_unsorted_media_intake_report",
    "build_unsorted_review_table",
    "classify_sorted_media_set",
    "classify_unsorted_report_spatially",
    "dataset_to_stac_item",
    "dataset_metadata_from_sorted_set",
    "initial_stac_collections",
    "locate_report_storage",
    "organize_unsorted_report_assets",
    "plan_derivatives_for_report",
    "process_dataset",
    "processed_prefix",
    "publish_dataset",
    "register_dataset",
    "register_report_stac_items",
    "register_report_stac_items_from_path",
    "register_sorted_media_scan",
    "scan_sorted_media",
    "sensor_records_from_csv",
    "search_datasets",
    "parse_sorted_set_path",
    "parse_review_sheet",
    "run_rollback_request",
    "sorted_set_prefix",
    "unsorted_set_prefix",
    "validate_dataset_record",
    "validate_note_record",
    "write_sorted_media_metadata_report",
    "write_spatial_classification_report",
    "write_asset_organization_report",
    "write_derivative_generation_report",
    "write_storage_location_report",
    "write_review_action_workflow",
    "write_sorting_approval_workflow",
    "write_unsorted_media_intake_report",
    "write_unsorted_review_table_artifacts",
]
