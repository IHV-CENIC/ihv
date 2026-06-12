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
from map.ingestion.classifier import MediaClassification, classify_sorted_media_set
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
    apply_review_actions,
    parse_review_sheet,
    run_rollback_request,
    write_review_action_workflow,
)
from map.ingestion.prefixes import processed_prefix, sorted_set_prefix, unsorted_set_prefix
from map.ingestion.s3_scanner import (
    DEFAULT_SORTED_MEDIA_URI,
    SortedMediaScan,
    SortedMediaSet,
    scan_sorted_media,
)
from map.ingestion.spatial_geometry import (
    build_capture_geometry,
    build_spatial_record_candidates,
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
    "DEFAULT_SORTED_MEDIA_URI",
    "DEFAULT_UNSORTED_MEDIA_URI",
    "DatasetRecord",
    "MediaClassification",
    "MetadataReportOptions",
    "LiveCatalogStore",
    "NoteRecord",
    "SortedMediaScan",
    "SortedMediaSet",
    "SortedPathParts",
    "UnsortedIntakeOptions",
    "ValidationError",
    "attach_asset",
    "apply_review_actions",
    "build_capture_geometry",
    "build_sorting_approval_plan",
    "build_sorting_rollback_plan",
    "build_spatial_record_candidates",
    "build_sorted_media_metadata_report",
    "build_unsorted_media_intake_report",
    "build_unsorted_review_table",
    "classify_sorted_media_set",
    "dataset_to_stac_item",
    "dataset_metadata_from_sorted_set",
    "initial_stac_collections",
    "process_dataset",
    "processed_prefix",
    "publish_dataset",
    "register_dataset",
    "register_sorted_media_scan",
    "scan_sorted_media",
    "search_datasets",
    "parse_sorted_set_path",
    "parse_review_sheet",
    "run_rollback_request",
    "sorted_set_prefix",
    "unsorted_set_prefix",
    "validate_dataset_record",
    "validate_note_record",
    "write_sorted_media_metadata_report",
    "write_review_action_workflow",
    "write_sorting_approval_workflow",
    "write_unsorted_media_intake_report",
    "write_unsorted_review_table_artifacts",
]
