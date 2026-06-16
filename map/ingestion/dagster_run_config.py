"""Dagster run-config builders for map ingestion jobs."""

from __future__ import annotations

import os
from typing import Any

from map.ingestion.dagster_config import (
    DEFAULT_CLUSTER_BOUNDARY_SOURCE,
    DEFAULT_UNSORTED_REVIEW_MAX_EMBEDDED_GPS_MEDIA_BYTES,
    DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES,
    MAP_CLUSTER_SMOKE_DEFAULTS,
    MAP_PRODUCTION_INGESTION_DEFAULTS,
    MAP_VALIDATION_REPORTS_DEFAULTS,
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
    SORTED_MEDIA_REGISTRATION_DEFAULTS,
    UNSORTED_MEDIA_INTAKE_DEFAULTS,
    UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
    bool_env,
    int_env,
)


def _op_config(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Wrap an op config for Dagster run-config mappings."""

    return {"config": config}


def _review_unsorted_intake_config(
    *,
    output_path: str,
    max_sets: int,
    parse_embedded_gps_content: bool,
) -> dict[str, Any]:
    """Return the review-oriented unsorted intake config shared by cluster jobs."""

    embedded_gps_limits = (
        {
            "max_embedded_gps_files_per_set": int_env(
                "MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_FILES_PER_SET",
                1,
            ),
            "max_embedded_gps_sets": int_env(
                "MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_SETS",
                12,
            ),
            "max_embedded_gps_media_bytes": int_env(
                "MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_MEDIA_BYTES",
                DEFAULT_UNSORTED_REVIEW_MAX_EMBEDDED_GPS_MEDIA_BYTES,
            ),
        }
        if parse_embedded_gps_content
        else {
            "max_embedded_gps_files_per_set": 0,
            "max_embedded_gps_sets": 0,
            "max_embedded_gps_media_bytes": 0,
        }
    )
    return {
        **UNSORTED_MEDIA_INTAKE_DEFAULTS,
        "output_path": output_path,
        "max_sets": max_sets,
        "max_sidecar_bytes": int_env(
            "MAP_VALIDATION_UNSORTED_MAX_SIDECAR_BYTES",
            DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES,
        ),
        "parse_sidecar_content": True,
        "block_kml_dir": os.environ.get(
            "MAP_BLOCK_KML_DIR", DEFAULT_CLUSTER_BOUNDARY_SOURCE
        ),
        "parse_embedded_gps_content": parse_embedded_gps_content,
        **embedded_gps_limits,
    }


def _validation_unsorted_intake_config() -> dict[str, Any]:
    """Return unsorted intake config for full validation/reporting jobs."""

    return _review_unsorted_intake_config(
        output_path=MAP_VALIDATION_REPORTS_DEFAULTS["unsorted_intake_output_path"],
        max_sets=0,
        parse_embedded_gps_content=bool_env(
            "MAP_VALIDATION_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT",
            True,
        ),
    )


def _local_sorted_registration_config(*, store_root: str, max_sets: int) -> dict[str, Any]:
    """Return a local-only sorted registration config for validation jobs."""

    return {
        **SORTED_MEDIA_REGISTRATION_DEFAULTS,
        "store_root": store_root,
        "max_sets": max_sets,
        "store_kind": "local",
    }


def unsorted_media_review_table_run_config() -> dict[str, Any]:
    """Build run config for the unsorted intake plus review-table job."""

    return {
        "ops": {
            "operator_review_unsorted_intake": _op_config(
                _validation_unsorted_intake_config()
            ),
            "operator_review_table": _op_config(
                dict(UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS)
            ),
        }
    }


def unsorted_review_intake_defaults() -> dict[str, Any]:
    """Return zero-config defaults for the operator-facing unsorted review asset."""

    return dict(
        unsorted_media_review_table_run_config()["ops"]["operator_review_unsorted_intake"][
            "config"
        ]
    )


def sorted_media_metadata_run_config() -> dict[str, Any]:
    """Build the Dagster run config for the sorted metadata report asset."""

    return {
        "ops": {
            "standalone_sorted_media_metadata_report": _op_config(
                dict(SORTED_MEDIA_METADATA_REPORT_DEFAULTS)
            )
        }
    }


def map_validation_reports_run_config() -> dict[str, Any]:
    """Build run config for the operator-facing full validation reports job."""

    sorted_metadata_config = {
        **SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
        "output_path": MAP_VALIDATION_REPORTS_DEFAULTS["sorted_metadata_output_path"],
        "parse_sidecar_content": False,
    }
    return {
        "ops": {
            "standalone_sorted_media_metadata_report": _op_config(sorted_metadata_config),
            "operator_review_unsorted_intake": _op_config(
                _validation_unsorted_intake_config()
            ),
            "operator_review_table": _op_config(
                {
                    "output_base_path": MAP_VALIDATION_REPORTS_DEFAULTS[
                        "unsorted_review_table_output_base"
                    ],
                }
            ),
            "standalone_sorted_media_registration": _op_config(
                _local_sorted_registration_config(
                    store_root=MAP_VALIDATION_REPORTS_DEFAULTS[
                        "sorted_validation_store_root"
                    ],
                    max_sets=0,
                )
            ),
        }
    }


def map_cluster_smoke_run_config() -> dict[str, Any]:
    """Build run config for the bounded in-cluster ingestion smoke job."""

    return {
        "ops": {
            "operator_review_unsorted_intake": _op_config(
                _review_unsorted_intake_config(
                    output_path=MAP_CLUSTER_SMOKE_DEFAULTS[
                        "unsorted_intake_output_path"
                    ],
                    max_sets=MAP_CLUSTER_SMOKE_DEFAULTS["max_unsorted_sets"],
                    parse_embedded_gps_content=False,
                )
            ),
            "operator_review_table": _op_config(
                {
                    "output_base_path": MAP_CLUSTER_SMOKE_DEFAULTS[
                        "unsorted_review_table_output_base"
                    ],
                }
            ),
            "standalone_sorted_media_registration": _op_config(
                _local_sorted_registration_config(
                    store_root=MAP_CLUSTER_SMOKE_DEFAULTS[
                        "sorted_validation_store_root"
                    ],
                    max_sets=MAP_CLUSTER_SMOKE_DEFAULTS[
                        "max_sorted_registration_sets"
                    ],
                )
            ),
        }
    }


def map_production_ingestion_run_config() -> dict[str, Any]:
    """Build run config for the report-driven production ingestion job."""

    intake_config = _review_unsorted_intake_config(
        output_path=os.environ.get(
            "MAP_PRODUCTION_UNSORTED_INTAKE_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/production-unsorted-intake.json",
        ),
        max_sets=int_env("MAP_PRODUCTION_UNSORTED_MAX_SETS", 0),
        parse_embedded_gps_content=bool_env(
            "MAP_PRODUCTION_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT",
            True,
        ),
    )
    return {
        "ops": {
            "map_ingestion_01_unsorted_intake": _op_config(intake_config),
            "map_ingestion_02_spatial_classification": _op_config(
                {
                    "spatial_report_output_path": MAP_PRODUCTION_INGESTION_DEFAULTS[
                        "spatial_report_output_path"
                    ],
                    "block_kml_dir": MAP_PRODUCTION_INGESTION_DEFAULTS[
                        "block_kml_dir"
                    ],
                    "sorted_prefix": MAP_PRODUCTION_INGESTION_DEFAULTS[
                        "sorted_prefix"
                    ],
                }
            ),
            "map_ingestion_03_asset_organization": _op_config(
                {
                    "asset_organization_output_path": MAP_PRODUCTION_INGESTION_DEFAULTS[
                        "asset_organization_output_path"
                    ],
                    "asset_root": MAP_PRODUCTION_INGESTION_DEFAULTS["asset_root"],
                }
            ),
            "map_ingestion_04_derivative_planning": _op_config(
                {
                    "derivative_report_output_path": MAP_PRODUCTION_INGESTION_DEFAULTS[
                        "derivative_report_output_path"
                    ],
                }
            ),
            "map_ingestion_05_storage_locations": _op_config(
                {
                    "storage_location_report_output_path": MAP_PRODUCTION_INGESTION_DEFAULTS[
                        "storage_location_report_output_path"
                    ],
                }
            ),
            "map_ingestion_06_stac_registration": _op_config(
                {
                    "stac_registration_report_output_path": (
                        MAP_PRODUCTION_INGESTION_DEFAULTS[
                            "stac_registration_report_output_path"
                        ]
                    ),
                    "store_root": MAP_PRODUCTION_INGESTION_DEFAULTS["store_root"],
                    "store_kind": MAP_PRODUCTION_INGESTION_DEFAULTS["store_kind"],
                    "max_register_sets": MAP_PRODUCTION_INGESTION_DEFAULTS[
                        "max_register_sets"
                    ],
                }
            ),
            "map_ingestion_07_publish_decision": _op_config(
                {
                    "publish_report_output_path": MAP_PRODUCTION_INGESTION_DEFAULTS[
                        "publish_report_output_path"
                    ],
                    "catalog_only": MAP_PRODUCTION_INGESTION_DEFAULTS["catalog_only"],
                }
            ),
        }
    }
