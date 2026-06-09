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

    default_root = os.environ.get("MAP_INGESTION_STORE_ROOT", "map/.local-ingestion")
    return CatalogStore.from_path(Path(config.get("store_root", default_root)))


def _bool_env(name: str, default: bool = False) -> bool:
    """Return an environment flag as a boolean."""

    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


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
        "max_sidecar_bytes": int(os.environ.get("MAP_UNSORTED_MAX_SIDECAR_BYTES", "64000")),
        "parse_sidecar_content": _bool_env(
            "MAP_UNSORTED_PARSE_SIDECAR_CONTENT",
            False,
        ),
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
            "s3_uri": str,
            "endpoint_url": str,
            "max_sets": int,
            "sample_limit": int,
            "store_root": str,
        }
    )
    def map_register_sorted_media_scan(context) -> dict[str, Any]:
        """Batch-register discovered sorted S3 media sets.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Summary payload describing the registered sorted-media sets.
        """

        config = dict(context.op_config)
        return register_sorted_media_scan(
            _store(config),
            uri=config["s3_uri"],
            endpoint_url=config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL"),
            max_sets=config.get("max_sets"),
            sample_limit=config.get("sample_limit", 25),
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
            "max_sidecar_bytes": Field(
                Int,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS["max_sidecar_bytes"],
            ),
            "parse_sidecar_content": Field(
                Bool,
                default_value=UNSORTED_MEDIA_INTAKE_DEFAULTS["parse_sidecar_content"],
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
        report = build_unsorted_media_intake_report(
            UnsortedIntakeOptions(
                uri=config["s3_uri"],
                endpoint_url=config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL"),
                sorted_prefix=config.get("sorted_prefix", "IHV_UPLOAD/_sorted_data/BLOCKS"),
                sample_limit=config.get("sample_limit", 25),
                max_sidecar_bytes=config.get("max_sidecar_bytes", 64_000),
                parse_sidecar_content=config.get("parse_sidecar_content", False),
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

    map_unsorted_media_intake_job = define_asset_job(
        name="map_unsorted_media_intake_job",
        selection=AssetSelection.assets(map_unsorted_media_intake),
    )

    map_sorted_media_metadata_report_job = define_asset_job(
        name="map_sorted_media_metadata_report_job",
        selection=AssetSelection.assets(map_sorted_media_metadata_report),
    )

    @schedule(
        cron_schedule="*/15 * * * *",
        job=map_unsorted_media_intake_job,
        execution_timezone="UTC",
    )
    def map_unsorted_media_intake_schedule(_context) -> RunRequest:
        """Keep the unsorted intake report fresh in the cluster."""

        return RunRequest(run_config=_unsorted_media_intake_run_config())

    @schedule(
        cron_schedule="0 3 * * *",
        job=map_sorted_media_metadata_report_job,
        execution_timezone="UTC",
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
        ],
        jobs=[
            map_unsorted_media_intake_job,
            map_sorted_media_metadata_report_job,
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
