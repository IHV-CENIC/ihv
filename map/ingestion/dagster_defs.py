"""Optional Dagster definitions for map ingestion."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from map.ingestion.dagster_config import (
    MAP_VALIDATION_REPORTS_DEFAULTS,
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
    SORTED_MEDIA_REGISTRATION_DEFAULTS,
    UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
    map_validation_reports_run_config as _map_validation_reports_run_config,
    sorted_media_metadata_run_config as _sorted_media_metadata_run_config,
    store_root_default as _store_root_default,
    unsorted_media_review_table_run_config as _unsorted_media_review_table_run_config,
    unsorted_review_intake_defaults as _unsorted_review_intake_defaults,
)
from map.ingestion.dagster_outputs import (
    json_report_output as _json_report_output,
    review_table_output as _review_table_output,
    sorted_registration_output as _sorted_registration_output,
)
from map.ingestion.dagster_previews import (
    map_validation_reports_preview as _map_validation_reports_preview,
    sorted_media_metadata_preview as _sorted_media_metadata_preview,
    sorted_media_registration_preview as _sorted_media_registration_preview,
    unsorted_media_intake_preview as _unsorted_media_intake_preview,
)
from map.ingestion.dagster_review_actions import map_unsorted_media_review_actions
from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report,
)
from map.ingestion.pipeline import (
    register_sorted_media_scan,
)
from map.ingestion.review_table import write_unsorted_review_table_artifacts
from map.ingestion.store import CatalogStore
from map.ingestion.unsorted_intake import (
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

    store_kind = str(config.get("store_kind") or "local").strip().lower()
    if store_kind == "live":
        from map.ingestion.live_catalog import LiveCatalogStore

        store = LiveCatalogStore.from_env()
        store.initialize()
        return store
    return CatalogStore.from_path(Path(config.get("store_root", _store_root_default())))


def _field(kind: Any, defaults: dict[str, Any], name: str) -> Any:
    """Build a Dagster config field from a defaults mapping."""

    return Field(kind, default_value=defaults[name])


if asset is not None:

    @asset(
        group_name="sorted_registration",
        config_schema={
            "s3_uri": _field(String, SORTED_MEDIA_REGISTRATION_DEFAULTS, "s3_uri"),
            "endpoint_url": _field(
                String,
                SORTED_MEDIA_REGISTRATION_DEFAULTS,
                "endpoint_url",
            ),
            "max_sets": _field(Int, SORTED_MEDIA_REGISTRATION_DEFAULTS, "max_sets"),
            "sample_limit": _field(Int, SORTED_MEDIA_REGISTRATION_DEFAULTS, "sample_limit"),
            "store_root": _field(String, SORTED_MEDIA_REGISTRATION_DEFAULTS, "store_root"),
            "store_kind": _field(String, SORTED_MEDIA_REGISTRATION_DEFAULTS, "store_kind"),
        }
    )
    def map_register_sorted_media_scan(context) -> Any:
        """Batch-register discovered sorted S3 media sets."""

        config = {**SORTED_MEDIA_REGISTRATION_DEFAULTS, **dict(context.op_config)}
        max_sets = int(config.get("max_sets") or 0)
        summary = register_sorted_media_scan(
            _store(config),
            uri=config["s3_uri"],
            endpoint_url=config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL"),
            max_sets=max_sets if max_sets > 0 else None,
            sample_limit=config.get("sample_limit", 25),
        )
        summary = {
            **summary,
            "store_root": config["store_root"],
            "store_kind": config.get("store_kind", "local"),
        }
        yield Output(
            summary,
            metadata={
                "summary": MetadataValue.json({
                    "selected_set_count": summary["selected_set_count"],
                    "registered_count": summary["registered_count"],
                    "review_needed_count": summary["review_needed_count"],
                    "store_root": summary["store_root"],
                    "store_kind": summary["store_kind"],
                }),
                "preview": MetadataValue.md(_sorted_media_registration_preview(summary)),
            },
        )

    @asset(
        group_name="sorted_metadata",
        config_schema={
            "s3_uri": _field(String, SORTED_MEDIA_METADATA_REPORT_DEFAULTS, "s3_uri"),
            "endpoint_url": _field(
                String,
                SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
                "endpoint_url",
            ),
            "output_path": _field(
                String,
                SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
                "output_path",
            ),
            "max_sidecar_bytes": _field(
                Int,
                SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
                "max_sidecar_bytes",
            ),
            "parse_sidecar_content": _field(
                Bool,
                SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
                "parse_sidecar_content",
            ),
        }
    )
    def map_sorted_media_metadata_report(context) -> Any:
        """Write a fresh all-file sorted-media metadata report."""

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
        group_name="unsorted_review",
        config_schema={
            "s3_uri": _field(String, _unsorted_review_intake_defaults(), "s3_uri"),
            "endpoint_url": _field(
                String,
                _unsorted_review_intake_defaults(),
                "endpoint_url",
            ),
            "output_path": _field(
                String,
                _unsorted_review_intake_defaults(),
                "output_path",
            ),
            "sorted_prefix": _field(
                String,
                _unsorted_review_intake_defaults(),
                "sorted_prefix",
            ),
            "sample_limit": _field(
                Int,
                _unsorted_review_intake_defaults(),
                "sample_limit",
            ),
            "max_sets": _field(Int, _unsorted_review_intake_defaults(), "max_sets"),
            "max_sidecar_bytes": _field(
                Int,
                _unsorted_review_intake_defaults(),
                "max_sidecar_bytes",
            ),
            "parse_sidecar_content": _field(
                Bool,
                _unsorted_review_intake_defaults(),
                "parse_sidecar_content",
            ),
            "block_kml_dir": _field(
                String,
                _unsorted_review_intake_defaults(),
                "block_kml_dir",
            ),
            "parse_embedded_gps_content": _field(
                Bool,
                _unsorted_review_intake_defaults(),
                "parse_embedded_gps_content",
            ),
            "max_embedded_gps_files_per_set": _field(
                Int,
                _unsorted_review_intake_defaults(),
                "max_embedded_gps_files_per_set",
            ),
            "max_embedded_gps_sets": _field(
                Int,
                _unsorted_review_intake_defaults(),
                "max_embedded_gps_sets",
            ),
            "max_embedded_gps_media_bytes": _field(
                Int,
                _unsorted_review_intake_defaults(),
                "max_embedded_gps_media_bytes",
            ),
            "embedded_gps_max_points": _field(
                Int,
                _unsorted_review_intake_defaults(),
                "embedded_gps_max_points",
            ),
        }
    )
    def map_unsorted_media_intake(context) -> Any:
        """Scan unsorted uploads and write sorting candidates."""

        config = {**_unsorted_review_intake_defaults(), **dict(context.op_config)}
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
                max_embedded_gps_sets=config.get("max_embedded_gps_sets", 0),
                max_embedded_gps_media_bytes=config.get(
                    "max_embedded_gps_media_bytes",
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

    @asset(
        group_name="unsorted_review",
        config_schema={
            "output_base_path": _field(
                String,
                UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
                "output_base_path",
            ),
        }
    )
    def map_unsorted_media_review_table(
        context,
        map_unsorted_media_intake: dict[str, Any],
    ) -> Any:
        """Write compact operator-review artifacts for the unsorted intake report."""

        output_base_path = str(context.op_config["output_base_path"])
        artifacts = write_unsorted_review_table_artifacts(
            map_unsorted_media_intake["output_path"],
            output_base_path,
        )
        yield Output(
            artifacts,
            metadata={
                "markdown_path": MetadataValue.path(artifacts["markdown_path"]),
                "csv_path": MetadataValue.path(artifacts["csv_path"]),
                "review_csv_path": MetadataValue.path(artifacts["review_csv_path"]),
                "json_path": MetadataValue.path(artifacts["json_path"]),
                "summary": MetadataValue.json(artifacts["summary"]),
                "preview": MetadataValue.md(artifacts["preview"]),
                "review_table": MetadataValue.md(artifacts["preview"]),
            },
        )

    @asset(
        group_name="validation_reports",
        deps=[
            map_unsorted_media_intake,
            map_unsorted_media_review_table,
            map_sorted_media_metadata_report,
            map_register_sorted_media_scan,
        ],
    )
    def map_validation_reports_summary() -> Any:
        """Summarize the full operator-facing validation reports from report files."""

        summary = {
            "unsorted_intake": _json_report_output(
                MAP_VALIDATION_REPORTS_DEFAULTS["unsorted_intake_output_path"]
            ),
            "unsorted_review_table": _review_table_output(
                MAP_VALIDATION_REPORTS_DEFAULTS["unsorted_review_table_output_base"]
            ),
            "sorted_metadata": _json_report_output(
                MAP_VALIDATION_REPORTS_DEFAULTS["sorted_metadata_output_path"]
            ),
            "sorted_registration": _sorted_registration_output(
                MAP_VALIDATION_REPORTS_DEFAULTS["sorted_validation_store_root"]
            ),
        }
        review_table = summary["unsorted_review_table"]
        sorted_metadata = summary["sorted_metadata"]
        sorted_registration = summary["sorted_registration"]
        yield Output(
            summary,
            metadata={
                "summary": MetadataValue.json({
                    "unsorted": summary["unsorted_intake"].get("summary", {}),
                    "sorted_metadata": sorted_metadata.get("summary", {}),
                    "sorted_registration": {
                        "store_root": sorted_registration.get("store_root"),
                        "registered_count": sorted_registration.get("registered_count", 0),
                        "review_needed_count": sorted_registration.get(
                            "review_needed_count", 0
                        ),
                    },
                    "review_table": review_table.get("summary", {}),
                }),
                "preview": MetadataValue.md(_map_validation_reports_preview(summary)),
                "review_table_preview": MetadataValue.md(
                    str(review_table.get("preview") or "")
                ),
                "review_table_markdown_path": MetadataValue.path(
                    str(review_table.get("markdown_path") or "")
                ),
            },
        )

    map_unsorted_media_review_table_job = define_asset_job(
        name="map_unsorted_media_review_table_job",
        selection=AssetSelection.assets(
            map_unsorted_media_intake,
            map_unsorted_media_review_table,
        ),
        config=_unsorted_media_review_table_run_config(),
    )

    map_sorted_media_metadata_report_job = define_asset_job(
        name="map_sorted_media_metadata_report_job",
        selection=AssetSelection.assets(map_sorted_media_metadata_report),
    )

    map_validation_reports_job = define_asset_job(
        name="map_validation_reports_job",
        selection=AssetSelection.assets(
            map_unsorted_media_intake,
            map_sorted_media_metadata_report,
            map_register_sorted_media_scan,
            map_unsorted_media_review_table,
            map_validation_reports_summary,
        ),
        config=_map_validation_reports_run_config(),
    )
    map_unsorted_media_review_actions_job = define_asset_job(
        name="map_unsorted_media_review_actions_job",
        selection=AssetSelection.assets(map_unsorted_media_review_actions),
    )

    @schedule(
        cron_schedule="0 4 * * *",
        job=map_unsorted_media_review_table_job,
        execution_timezone="UTC",
        default_status=DefaultScheduleStatus.RUNNING,
    )
    def map_unsorted_media_review_table_schedule(_context) -> RunRequest:
        """Refresh the full unsorted intake report and review table nightly."""

        return RunRequest(run_config=_unsorted_media_review_table_run_config())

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
            map_register_sorted_media_scan,
            map_sorted_media_metadata_report,
            map_unsorted_media_intake,
            map_unsorted_media_review_table,
            map_validation_reports_summary,
            map_unsorted_media_review_actions,
        ],
        jobs=[
            map_unsorted_media_review_table_job,
            map_unsorted_media_review_actions_job,
            map_sorted_media_metadata_report_job,
            map_validation_reports_job,
        ],
        schedules=[
            map_unsorted_media_review_table_schedule,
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
