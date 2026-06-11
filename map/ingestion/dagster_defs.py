"""Optional Dagster definitions for map ingestion."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report,
)
from map.ingestion.pipeline import (
    load_metadata,
    process_dataset,
    publish_dataset,
    register_dataset,
    register_sorted_media_scan,
)
from map.ingestion.s3_scanner import DEFAULT_SORTED_MEDIA_URI as DEFAULT_S3_SORTED_MEDIA_URI
from map.ingestion.store import CatalogStore
from map.ingestion.unsorted_intake import (
    DEFAULT_SORTED_PREFIX,
    DEFAULT_UNSORTED_MEDIA_URI,
    UnsortedIntakeOptions,
    build_unsorted_media_intake_report,
)

try:
    from dagster import (  # type: ignore[import-not-found]
        AssetSelection,
        Bool,
        DefaultScheduleStatus,
        Definitions,
        Field,
        Int,
        MetadataValue,
        Output,
        RunRequest,
        String,
        asset,
        define_asset_job,
        schedule,
    )
except ImportError:  # pragma: no cover - exercised by callers when Dagster is absent.
    Definitions = None
    AssetSelection = None
    Bool = None
    DefaultScheduleStatus = None
    Field = None
    Int = None
    MetadataValue = None
    Output = None
    RunRequest = None
    String = None
    asset = None
    define_asset_job = None
    schedule = None


def _store(config: dict[str, Any]) -> CatalogStore:
    """Build a catalog store from Dagster asset config.

    Args:
        config: Dagster asset config that may override the default store root.

    Returns:
        Catalog store rooted at the configured or environment-default path.
    """

    return CatalogStore.from_path(Path(config.get("store_root", _store_root_default())))


def _store_root_default() -> str:
    """Return the default map-ingestion catalog root."""

    return os.environ.get("MAP_INGESTION_STORE_ROOT", "map/.local-ingestion")


def _bool_env(name: str, default: bool = False) -> bool:
    """Return an environment flag as a boolean."""

    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int) -> int:
    """Return an integer environment setting."""

    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return int(value)


def _unsorted_media_intake_run_config() -> dict[str, Any]:
    """Build the Dagster run config for the unsorted intake asset."""

    return {
        "ops": {
            "map_unsorted_media_intake": {
                "config": dict(_unsorted_media_intake_defaults()),
            }
        }
    }


def _unsorted_media_intake_defaults() -> dict[str, Any]:
    """Return the default config used by the unsorted intake asset and schedule."""

    return {
        "s3_uri": os.environ.get(
            "MAP_UNSORTED_MEDIA_URI",
            DEFAULT_UNSORTED_MEDIA_URI,
        ),
        "endpoint_url": os.environ.get("S3_ENDPOINT_URL", ""),
        "output_path": os.environ.get(
            "MAP_UNSORTED_MEDIA_INTAKE_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/unsorted-media-intake-report.json",
        ),
        "sorted_prefix": os.environ.get(
            "MAP_SORTED_PREFIX",
            DEFAULT_SORTED_PREFIX,
        ),
        "sample_limit": int(os.environ.get("MAP_UNSORTED_SAMPLE_LIMIT", "25")),
        "max_sets": _int_env("MAP_UNSORTED_MAX_SETS", 0),
        "max_sidecar_bytes": int(os.environ.get("MAP_UNSORTED_MAX_SIDECAR_BYTES", "64000")),
        "parse_sidecar_content": _bool_env(
            "MAP_UNSORTED_PARSE_SIDECAR_CONTENT",
            False,
        ),
        "block_kml_dir": os.environ.get("MAP_BLOCK_KML_DIR", ""),
        "parse_embedded_gps_content": _bool_env(
            "MAP_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT",
            False,
        ),
        "max_embedded_gps_files_per_set": _int_env(
            "MAP_UNSORTED_MAX_EMBEDDED_GPS_FILES_PER_SET",
            0,
        ),
        "embedded_gps_max_points": _int_env("MAP_UNSORTED_EMBEDDED_GPS_MAX_POINTS", 500),
    }


UNSORTED_MEDIA_INTAKE_DEFAULTS = _unsorted_media_intake_defaults()


def _human_readable_bytes(value: int) -> str:
    """Format a byte count into a compact human-readable string."""

    size = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if size < 1024.0 or unit == "PiB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024.0


def _unsorted_media_intake_preview(report: dict[str, Any], sample_limit: int = 5) -> str:
    """Render a compact preview for Dagster metadata and logs."""

    summary = dict(report.get("summary") or {})
    source = dict(report.get("source") or {})
    lines = [
        "Unsorted media intake report",
        f"Source: {source.get('uri', 'unknown')}",
        f"Objects: {int(summary.get('object_count', 0)):,}",
        f"Sets: {int(summary.get('set_count', 0)):,}",
        f"Total size: {_human_readable_bytes(int(summary.get('total_size', 0)))}",
        "",
        "By asset class:",
    ]
    by_asset_class = dict(summary.get("by_asset_class") or {})
    if by_asset_class:
        for asset_class, count in sorted(by_asset_class.items()):
            lines.append(f"- {asset_class}: {int(count):,}")
    else:
        lines.append("- none")
    lines.extend(["", "By sorting status:"])
    by_sorting_status = dict(summary.get("by_sorting_status") or {})
    if by_sorting_status:
        for status, count in sorted(by_sorting_status.items()):
            lines.append(f"- {status}: {int(count):,}")
    else:
        lines.append("- none")
    review_summary = dict(summary.get("review_queue") or {})
    review_categories = dict(review_summary.get("by_category") or {})
    lines.extend(["", f"Review queue: {int(review_summary.get('review_item_count', 0)):,}"])
    if review_categories:
        for category, count in sorted(review_categories.items()):
            lines.append(f"- {category}: {int(count):,}")
    sample_sets = list(report.get("sets") or [])[:sample_limit]
    if sample_sets:
        lines.extend(["", f"Sample sets (first {len(sample_sets)}):"])
        for item in sample_sets:
            classification = dict(item.get("classification") or {})
            sorting_candidate = dict(item.get("sorting_candidate") or {})
            reasons = [str(reason) for reason in sorting_candidate.get("reasons") or []]
            lines.append(
                f"- {item.get('relative_set_path', 'unknown')} | "
                f"{classification.get('asset_class', 'unknown')} | "
                f"{sorting_candidate.get('status', 'unknown')}"
            )
            lines.append(
                f"  Destination: {sorting_candidate.get('destination_prefix', 'unknown')}"
            )
            if reasons:
                lines.append(f"  Reasons: {', '.join(reasons)}")
    return "\n".join(lines)


def _sorted_media_metadata_defaults() -> dict[str, Any]:
    """Return the default config used by the sorted metadata asset and schedule."""

    return {
        "s3_uri": os.environ.get(
            "MAP_SORTED_MEDIA_URI",
            DEFAULT_S3_SORTED_MEDIA_URI,
        ),
        "endpoint_url": os.environ.get("S3_ENDPOINT_URL", ""),
        "output_path": os.environ.get(
            "MAP_SORTED_MEDIA_METADATA_REPORT_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/sorted-media-metadata-report.json",
        ),
        "max_sidecar_bytes": int(
            os.environ.get("MAP_SORTED_MEDIA_MAX_SIDECAR_BYTES", "64000")
        ),
        "parse_sidecar_content": _bool_env(
            "MAP_SORTED_MEDIA_PARSE_SIDECAR_CONTENT",
            False,
        ),
    }


SORTED_MEDIA_METADATA_REPORT_DEFAULTS = _sorted_media_metadata_defaults()


def _sorted_media_registration_defaults() -> dict[str, Any]:
    """Return default config for sorted-media registration in Dagster."""

    return {
        "s3_uri": os.environ.get(
            "MAP_REGISTER_SORTED_MEDIA_URI",
            os.environ.get("MAP_SORTED_MEDIA_URI", DEFAULT_S3_SORTED_MEDIA_URI),
        ),
        "endpoint_url": os.environ.get("S3_ENDPOINT_URL", ""),
        "max_sets": _int_env("MAP_REGISTER_SORTED_MEDIA_MAX_SETS", 0),
        "sample_limit": _int_env("MAP_REGISTER_SORTED_MEDIA_SAMPLE_LIMIT", 25),
        "store_root": _store_root_default(),
    }


SORTED_MEDIA_REGISTRATION_DEFAULTS = _sorted_media_registration_defaults()


def _map_validation_reports_defaults() -> dict[str, Any]:
    """Return defaults for the operator-facing validation reports job."""

    return {
        "sorted_metadata_output_path": os.environ.get(
            "MAP_VALIDATION_SORTED_METADATA_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/sorted-media-metadata-report-full.json",
        ),
        "unsorted_intake_output_path": os.environ.get(
            "MAP_VALIDATION_UNSORTED_INTAKE_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/unsorted-media-intake-full.json",
        ),
        "sorted_validation_store_root": os.environ.get(
            "MAP_VALIDATION_SORTED_STORE_ROOT",
            "/var/lib/map-ingestion/reports/sorted-validation-catalog",
        ),
    }


MAP_VALIDATION_REPORTS_DEFAULTS = _map_validation_reports_defaults()


def _sorted_media_registration_run_config() -> dict[str, Any]:
    """Build the Dagster run config for the sorted registration asset."""

    return {
        "ops": {
            "map_register_sorted_media_scan": {
                "config": dict(SORTED_MEDIA_REGISTRATION_DEFAULTS),
            }
        }
    }


def _map_ingestion_pipeline_run_config() -> dict[str, Any]:
    """Build run config for the full cluster ingestion pipeline job."""

    return {
        "ops": {
            **_unsorted_media_intake_run_config()["ops"],
            **_sorted_media_metadata_run_config()["ops"],
            **_sorted_media_registration_run_config()["ops"],
        }
    }


def _map_validation_reports_run_config() -> dict[str, Any]:
    """Build run config for the operator-facing full validation reports job."""

    sorted_metadata_config = {
        **SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
        "output_path": MAP_VALIDATION_REPORTS_DEFAULTS["sorted_metadata_output_path"],
        "parse_sidecar_content": False,
    }
    unsorted_config = {
        **UNSORTED_MEDIA_INTAKE_DEFAULTS,
        "output_path": MAP_VALIDATION_REPORTS_DEFAULTS["unsorted_intake_output_path"],
        "max_sets": 0,
        "parse_sidecar_content": False,
    }
    sorted_registration_config = {
        **SORTED_MEDIA_REGISTRATION_DEFAULTS,
        "store_root": MAP_VALIDATION_REPORTS_DEFAULTS["sorted_validation_store_root"],
        "max_sets": 0,
    }
    return {
        "ops": {
            "map_sorted_media_metadata_report": {"config": sorted_metadata_config},
            "map_unsorted_media_intake": {"config": unsorted_config},
            "map_register_sorted_media_scan": {"config": sorted_registration_config},
        }
    }


def _source_uri(source: dict[str, Any]) -> str:
    """Render an S3 source summary as a URI."""

    bucket = str(source.get("bucket") or "").strip("/")
    prefix = str(source.get("prefix") or "").strip("/")
    if bucket and prefix:
        return f"s3://{bucket}/{prefix}/"
    if bucket:
        return f"s3://{bucket}/"
    return "unknown"


def _sorted_media_registration_preview(summary: dict[str, Any]) -> str:
    """Render a compact Dagster preview for sorted-media registration."""

    source = dict(summary.get("source") or {})
    registered = [str(item) for item in summary.get("registered_dataset_ids") or []]
    review = [str(item) for item in summary.get("review_needed_dataset_ids") or []]
    lines = [
        "Sorted media registration",
        f"Source: {_source_uri(source)}",
        f"Catalog root: {summary.get('store_root', _store_root_default())}",
        f"Objects scanned: {int(source.get('object_count', 0)):,}",
        f"Sets discovered: {int(source.get('set_count', 0)):,}",
        f"Sets selected: {int(summary.get('selected_set_count', 0)):,}",
        f"Registered: {int(summary.get('registered_count', 0)):,}",
        f"Needs review: {int(summary.get('review_needed_count', 0)):,}",
    ]
    if registered:
        lines.extend(["", f"Registered datasets (first {min(len(registered), 5)}):"])
        lines.extend(f"- {item}" for item in registered[:5])
    if review:
        lines.extend(["", f"Review datasets (first {min(len(review), 5)}):"])
        lines.extend(f"- {item}" for item in review[:5])
    return "\n".join(lines)


def _map_ingestion_pipeline_preview(summary: dict[str, Any]) -> str:
    """Render a compact preview for the full map-ingestion pipeline summary."""

    unsorted = dict(summary.get("unsorted_intake") or {}).get("summary") or {}
    metadata = dict(summary.get("sorted_metadata") or {}).get("summary") or {}
    registration = dict(summary.get("sorted_registration") or {})
    return "\n".join(
        [
            "Map ingestion pipeline",
            f"Unsorted objects: {int(unsorted.get('object_count', 0)):,}",
            f"Unsorted sets: {int(unsorted.get('set_count', 0)):,}",
            f"Sorted files: {int(metadata.get('file_count', 0)):,}",
            f"Registered datasets: {int(registration.get('registered_count', 0)):,}",
            f"Review datasets: {int(registration.get('review_needed_count', 0)):,}",
        ]
    )


def _map_validation_reports_preview(summary: dict[str, Any]) -> str:
    """Render a Dagster run-page preview for the full validation reports job."""

    unsorted = dict(summary.get("unsorted_intake") or {})
    unsorted_summary = dict(unsorted.get("summary") or {})
    metadata = dict(summary.get("sorted_metadata") or {})
    metadata_summary = dict(metadata.get("summary") or {})
    registration = dict(summary.get("sorted_registration") or {})
    review_summary = dict(unsorted_summary.get("review_queue") or {})
    return "\n".join(
        [
            "Map validation reports",
            "No S3 copy/tagging is performed by this job.",
            "",
            f"Sorted metadata report: {metadata.get('output_path', 'unknown')}",
            f"Sorted files: {int(metadata_summary.get('file_count', 0)):,}",
            "",
            f"Unsorted dry-run report: {unsorted.get('output_path', 'unknown')}",
            f"Unsorted objects: {int(unsorted_summary.get('object_count', 0)):,}",
            f"Unsorted sets: {int(unsorted_summary.get('set_count', 0)):,}",
            f"Review items: {int(review_summary.get('review_item_count', 0)):,}",
            "",
            f"Sorted validation catalog: {registration.get('store_root', 'unknown')}",
            f"Registered sorted sets: {int(registration.get('registered_count', 0)):,}",
            f"Sorted sets needing review: {int(registration.get('review_needed_count', 0)):,}",
        ]
    )


def _sorted_media_metadata_preview(report: dict[str, Any], sample_limit: int = 5) -> str:
    """Render a compact preview for the sorted metadata Dagster run page."""

    summary = dict(report.get("summary") or {})
    source = dict(report.get("source") or {})
    lines = [
        "Sorted media metadata report",
        f"Source: {source.get('uri', 'unknown')}",
        f"Files: {int(summary.get('file_count', 0)):,}",
        f"Total size: {_human_readable_bytes(int(summary.get('total_size', 0)))}",
        "",
        "By role:",
    ]
    by_role = dict(summary.get("by_role") or {})
    if by_role:
        for role, count in sorted(by_role.items()):
            lines.append(f"- {role}: {int(count):,}")
    else:
        lines.append("- none")
    lines.extend(["", "By media kind:"])
    by_media_kind = dict(summary.get("by_media_kind") or {})
    if by_media_kind:
        for media_kind, count in sorted(by_media_kind.items()):
            lines.append(f"- {media_kind}: {int(count):,}")
    else:
        lines.append("- none")
    sample_files = list(report.get("files") or [])[:sample_limit]
    if sample_files:
        lines.extend(["", f"Sample files (first {len(sample_files)}):"])
        for item in sample_files:
            lines.append(
                f"- {item.get('relative_path', 'unknown')} | "
                f"{item.get('role', 'unknown')} | {item.get('media_kind', 'unknown')}"
            )
            sidecar_keys = [str(key) for key in item.get("sidecar_keys") or []]
            paired_media_keys = [str(key) for key in item.get("paired_media_keys") or []]
            if sidecar_keys:
                lines.append(f"  Sidecars: {', '.join(sidecar_keys[:3])}")
            if paired_media_keys:
                lines.append(f"  Paired media: {', '.join(paired_media_keys[:3])}")
    return "\n".join(lines)


def _sorted_media_metadata_run_config() -> dict[str, Any]:
    """Build the Dagster run config for the sorted metadata report asset."""

    return {
        "ops": {
            "map_sorted_media_metadata_report": {
                "config": dict(SORTED_MEDIA_METADATA_REPORT_DEFAULTS),
            }
        }
    }


if asset is not None:

    @asset(config_schema={"metadata_json": str, "store_root": str})
    def map_register_dataset(context) -> dict[str, Any]:
        """Validate and register one dataset metadata JSON file.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Serialized dataset record written to the local catalog store.
        """

        config = dict(context.op_config)
        record = register_dataset(load_metadata(config["metadata_json"]), _store(config))
        return record.to_dict()

    @asset(config_schema={"dataset_id": str, "product_name": str, "store_root": str})
    def map_process_dataset(context) -> dict[str, Any]:
        """Record a processed product for one registered dataset.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Serialized processed-product record stored for the dataset.
        """

        config = dict(context.op_config)
        return process_dataset(
            _store(config),
            config["dataset_id"],
            product_name=config["product_name"],
        )

    @asset(config_schema={"dataset_id": str, "store_root": str})
    def map_publish_dataset(context) -> dict[str, Any]:
        """Publish one registered dataset.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Serialized published dataset record.
        """

        config = dict(context.op_config)
        return publish_dataset(_store(config), config["dataset_id"]).to_dict()

    @asset(
        config_schema={
            "s3_uri": Field(
                String,
                default_value=SORTED_MEDIA_REGISTRATION_DEFAULTS["s3_uri"],
            ),
            "endpoint_url": Field(
                String,
                default_value=SORTED_MEDIA_REGISTRATION_DEFAULTS["endpoint_url"],
            ),
            "max_sets": Field(
                Int,
                default_value=SORTED_MEDIA_REGISTRATION_DEFAULTS["max_sets"],
            ),
            "sample_limit": Field(
                Int,
                default_value=SORTED_MEDIA_REGISTRATION_DEFAULTS["sample_limit"],
            ),
            "store_root": Field(
                String,
                default_value=SORTED_MEDIA_REGISTRATION_DEFAULTS["store_root"],
            ),
        }
    )
    def map_register_sorted_media_scan(context) -> Any:
        """Batch-register discovered sorted S3 media sets.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Summary payload describing the registered sorted-media sets.
        """

        config = {**SORTED_MEDIA_REGISTRATION_DEFAULTS, **dict(context.op_config)}
        max_sets = int(config.get("max_sets") or 0)
        summary = register_sorted_media_scan(
            _store(config),
            uri=config["s3_uri"],
            endpoint_url=config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL"),
            max_sets=max_sets if max_sets > 0 else None,
            sample_limit=config.get("sample_limit", 25),
        )
        summary = {**summary, "store_root": config["store_root"]}
        yield Output(
            summary,
            metadata={
                "summary": MetadataValue.json({
                    "selected_set_count": summary["selected_set_count"],
                    "registered_count": summary["registered_count"],
                    "review_needed_count": summary["review_needed_count"],
                    "store_root": summary["store_root"],
                }),
                "preview": MetadataValue.md(_sorted_media_registration_preview(summary)),
            },
        )

    @asset(
        config_schema={
            "s3_uri": Field(
                String, default_value=SORTED_MEDIA_METADATA_REPORT_DEFAULTS["s3_uri"]
            ),
            "endpoint_url": Field(
                String,
                default_value=SORTED_MEDIA_METADATA_REPORT_DEFAULTS["endpoint_url"],
            ),
            "output_path": Field(
                String,
                default_value=SORTED_MEDIA_METADATA_REPORT_DEFAULTS["output_path"],
            ),
            "max_sidecar_bytes": Field(
                Int,
                default_value=SORTED_MEDIA_METADATA_REPORT_DEFAULTS["max_sidecar_bytes"],
            ),
            "parse_sidecar_content": Field(
                Bool,
                default_value=SORTED_MEDIA_METADATA_REPORT_DEFAULTS["parse_sidecar_content"],
            ),
        }
    )
    def map_sorted_media_metadata_report(context) -> Any:
        """Write a fresh all-file sorted-media metadata report.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Output-path and summary payload for the generated report.
        """

        config = {**SORTED_MEDIA_METADATA_REPORT_DEFAULTS, **dict(context.op_config)}
        report = build_sorted_media_metadata_report(
            MetadataReportOptions(
                uri=config["s3_uri"],
                endpoint_url=config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL"),
                max_sidecar_bytes=config.get("max_sidecar_bytes", 64_000),
                parse_sidecar_content=config.get("parse_sidecar_content", True),
            )
        )
        path = Path(config["output_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        yield Output(
            {"output_path": str(path), "summary": report["summary"]},
            metadata={
                "output_path": MetadataValue.path(str(path)),
                "summary": MetadataValue.json(report["summary"]),
                "preview": MetadataValue.md(_sorted_media_metadata_preview(report)),
            },
        )

    @asset(
        config_schema={
            "s3_uri": Field(String, default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS["s3_uri"]),
            "endpoint_url": Field(
                String,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS["endpoint_url"],
            ),
            "output_path": Field(
                String,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS["output_path"],
            ),
            "sorted_prefix": Field(
                String,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS["sorted_prefix"],
            ),
            "sample_limit": Field(
                Int,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS["sample_limit"],
            ),
            "max_sets": Field(
                Int,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS["max_sets"],
            ),
            "max_sidecar_bytes": Field(
                Int,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS["max_sidecar_bytes"],
            ),
            "parse_sidecar_content": Field(
                Bool,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS["parse_sidecar_content"],
            ),
            "block_kml_dir": Field(
                String,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS["block_kml_dir"],
            ),
            "parse_embedded_gps_content": Field(
                Bool,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS[
                    "parse_embedded_gps_content"
                ],
            ),
            "max_embedded_gps_files_per_set": Field(
                Int,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS[
                    "max_embedded_gps_files_per_set"
                ],
            ),
            "embedded_gps_max_points": Field(
                Int,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS["embedded_gps_max_points"],
            ),
        }
    )
    def map_unsorted_media_intake(context) -> Any:
        """Scan unsorted uploads and write sorting candidates.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Output-path and summary payload for the generated intake report.
        """

        config = {**UNSORTED_MEDIA_INTAKE_DEFAULTS, **dict(context.op_config)}
        max_sets = int(config.get("max_sets") or 0)
        report = build_unsorted_media_intake_report(
            UnsortedIntakeOptions(
                uri=config["s3_uri"],
                endpoint_url=config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL"),
                sorted_prefix=config.get("sorted_prefix", "IHV_UPLOAD/_sorted_data/BLOCKS"),
                sample_limit=config.get("sample_limit", 25),
                max_sets=max_sets if max_sets > 0 else None,
                max_sidecar_bytes=config.get("max_sidecar_bytes", 64_000),
                parse_sidecar_content=config.get("parse_sidecar_content", False),
                block_kml_dir=config.get("block_kml_dir") or None,
                parse_embedded_gps_content=config.get(
                    "parse_embedded_gps_content",
                    False,
                ),
                max_embedded_gps_files_per_set=config.get(
                    "max_embedded_gps_files_per_set",
                    0,
                ),
                embedded_gps_max_points=config.get("embedded_gps_max_points", 500),
            )
        )
        path = Path(config["output_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        yield Output(
            {"output_path": str(path), "summary": report["summary"]},
            metadata={
                "output_path": MetadataValue.path(str(path)),
                "summary": MetadataValue.json(report["summary"]),
                "preview": MetadataValue.md(_unsorted_media_intake_preview(report)),
            },
        )

    @asset
    def map_ingestion_pipeline_summary(
        map_unsorted_media_intake: dict[str, Any],
        map_sorted_media_metadata_report: dict[str, Any],
        map_register_sorted_media_scan: dict[str, Any],
    ) -> Any:
        """Summarize one full cluster ingestion materialization.

        Args:
            map_unsorted_media_intake: Output from the unsorted-upload intake asset.
            map_sorted_media_metadata_report: Output from the sorted-media metadata asset.
            map_register_sorted_media_scan: Output from sorted-media registration.

        Returns:
            Combined summary payload for the end-to-end Dagster run.
        """

        summary = {
            "unsorted_intake": map_unsorted_media_intake,
            "sorted_metadata": map_sorted_media_metadata_report,
            "sorted_registration": map_register_sorted_media_scan,
        }
        yield Output(
            summary,
            metadata={
                "summary": MetadataValue.json({
                    "unsorted": map_unsorted_media_intake.get("summary", {}),
                    "sorted_metadata": map_sorted_media_metadata_report.get("summary", {}),
                    "sorted_registration": {
                        "registered_count": map_register_sorted_media_scan.get(
                            "registered_count",
                            0,
                        ),
                        "review_needed_count": map_register_sorted_media_scan.get(
                            "review_needed_count",
                            0,
                        ),
                    },
                }),
                "preview": MetadataValue.md(_map_ingestion_pipeline_preview(summary)),
            },
        )

    @asset
    def map_validation_reports_summary(
        map_unsorted_media_intake: dict[str, Any],
        map_sorted_media_metadata_report: dict[str, Any],
        map_register_sorted_media_scan: dict[str, Any],
    ) -> Any:
        """Summarize the full operator-facing validation reports job.

        Args:
            map_unsorted_media_intake: Output from the full unsorted dry-run asset.
            map_sorted_media_metadata_report: Output from the full sorted file report.
            map_register_sorted_media_scan: Output from sorted validation registration.

        Returns:
            Combined summary payload for the validation report run.
        """

        summary = {
            "unsorted_intake": map_unsorted_media_intake,
            "sorted_metadata": map_sorted_media_metadata_report,
            "sorted_registration": map_register_sorted_media_scan,
        }
        yield Output(
            summary,
            metadata={
                "summary": MetadataValue.json({
                    "unsorted": map_unsorted_media_intake.get("summary", {}),
                    "sorted_metadata": map_sorted_media_metadata_report.get("summary", {}),
                    "sorted_registration": {
                        "store_root": map_register_sorted_media_scan.get("store_root"),
                        "registered_count": map_register_sorted_media_scan.get(
                            "registered_count",
                            0,
                        ),
                        "review_needed_count": map_register_sorted_media_scan.get(
                            "review_needed_count",
                            0,
                        ),
                    },
                }),
                "preview": MetadataValue.md(_map_validation_reports_preview(summary)),
            },
        )

    map_unsorted_media_intake_job = define_asset_job(
        name="map_unsorted_media_intake_job",
        selection=AssetSelection.assets(map_unsorted_media_intake),
    )

    map_sorted_media_metadata_report_job = define_asset_job(
        name="map_sorted_media_metadata_report_job",
        selection=AssetSelection.assets(map_sorted_media_metadata_report),
    )

    map_register_sorted_media_scan_job = define_asset_job(
        name="map_register_sorted_media_scan_job",
        selection=AssetSelection.assets(map_register_sorted_media_scan),
    )

    map_ingestion_pipeline_job = define_asset_job(
        name="map_ingestion_pipeline_job",
        selection=AssetSelection.assets(
            map_unsorted_media_intake,
            map_sorted_media_metadata_report,
            map_register_sorted_media_scan,
            map_ingestion_pipeline_summary,
        ),
    )

    map_validation_reports_job = define_asset_job(
        name="map_validation_reports_job",
        selection=AssetSelection.assets(
            map_unsorted_media_intake,
            map_sorted_media_metadata_report,
            map_register_sorted_media_scan,
            map_validation_reports_summary,
        ),
        config=_map_validation_reports_run_config(),
    )

    @schedule(
        cron_schedule="0 4 * * *",
        job=map_unsorted_media_intake_job,
        execution_timezone="UTC",
        default_status=DefaultScheduleStatus.RUNNING,
    )
    def map_unsorted_media_intake_schedule(_context) -> RunRequest:
        """Refresh the full unsorted intake report nightly in the cluster."""

        return RunRequest(run_config=_unsorted_media_intake_run_config())

    @schedule(
        cron_schedule="0 3 * * *",
        job=map_sorted_media_metadata_report_job,
        execution_timezone="UTC",
        default_status=DefaultScheduleStatus.RUNNING,
    )
    def map_sorted_media_metadata_report_schedule(_context) -> RunRequest:
        """Refresh the full sorted-media metadata report nightly in the cluster."""

        return RunRequest(run_config=_sorted_media_metadata_run_config())

    defs = Definitions(
        assets=[
            map_register_dataset,
            map_process_dataset,
            map_publish_dataset,
            map_register_sorted_media_scan,
            map_sorted_media_metadata_report,
            map_unsorted_media_intake,
            map_ingestion_pipeline_summary,
            map_validation_reports_summary,
        ],
        jobs=[
            map_unsorted_media_intake_job,
            map_sorted_media_metadata_report_job,
            map_register_sorted_media_scan_job,
            map_ingestion_pipeline_job,
            map_validation_reports_job,
        ],
        schedules=[
            map_unsorted_media_intake_schedule,
            map_sorted_media_metadata_report_schedule,
        ],
    )
else:
    defs = None


def load_definitions() -> Any:
    """Return Dagster definitions or raise a clear install error.

    Returns:
        Dagster definitions bundle for the map ingestion assets.

    Raises:
        RuntimeError: If Dagster is not installed in the current environment.
    """

    if defs is None:
        raise RuntimeError(
            "Dagster is not installed. Install requirements.txt to load definitions."
        )
    return defs
