"""Build zero-config Dagster run configs for map ingestion jobs.

These helpers assemble the dictionaries passed to Dagster jobs, combining
static defaults with environment overrides for validation, review, smoke, and
production ingestion workflows. They keep run-config generation testable
without importing Dagster runtime types.
"""

from __future__ import annotations

from typing import Any

from map.ingestion.dagster_config import (
    MAP_CLUSTER_SMOKE_DEFAULTS,
    MAP_VALIDATION_REPORTS_DEFAULTS,
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
    UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
)
from map.ingestion.dagster_env import bool_env
from map.ingestion.dagster_run_config_helpers import (
    local_sorted_registration_config,
    op_config,
    review_unsorted_intake_config,
)


def _validation_unsorted_intake_config() -> dict[str, Any]:
    """Return unsorted intake config for full validation/reporting jobs.

    Returns:
        Review-oriented unsorted-intake config targeting the validation report
        output path and environment-controlled embedded GPS parsing.
    """

    return review_unsorted_intake_config(
        output_path=MAP_VALIDATION_REPORTS_DEFAULTS["unsorted_intake_output_path"],
        max_sets=0,
        parse_embedded_gps_content=bool_env(
            "MAP_VALIDATION_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT",
            True,
        ),
    )


def unsorted_media_review_table_run_config() -> dict[str, Any]:
    """Build run config for the unsorted intake plus review-table job.

    Returns:
        Dagster run config for materializing the operator review intake report
        and review-table artifacts together.
    """

    return {
        "ops": {
            "operator_review_unsorted_intake": op_config(
                _validation_unsorted_intake_config()
            ),
            "operator_review_table": op_config(dict(UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS)),
        }
    }


def unsorted_review_intake_defaults() -> dict[str, Any]:
    """Return zero-config defaults for the operator-facing unsorted review asset.

    Returns:
        The nested op config used by the unsorted review intake asset.
    """

    return dict(
        unsorted_media_review_table_run_config()["ops"]["operator_review_unsorted_intake"][
            "config"
        ]
    )


def sorted_media_metadata_run_config() -> dict[str, Any]:
    """Build the Dagster run config for the sorted metadata report asset.

    Returns:
        Dagster run config for the standalone sorted-media metadata report job.
    """

    return {
        "ops": {
            "standalone_sorted_media_metadata_report": op_config(
                dict(SORTED_MEDIA_METADATA_REPORT_DEFAULTS)
            )
        }
    }


def map_validation_reports_run_config() -> dict[str, Any]:
    """Build run config for the operator-facing full validation reports job.

    Returns:
        Dagster run config that refreshes sorted metadata, unsorted intake,
        review-table artifacts, and a report-local sorted-registration catalog
        without copy/tagging or live publish side effects.
    """

    sorted_metadata_config = {
        **SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
        "output_path": MAP_VALIDATION_REPORTS_DEFAULTS["sorted_metadata_output_path"],
        "parse_sidecar_content": False,
    }
    return {
        "ops": {
            "standalone_sorted_media_metadata_report": op_config(sorted_metadata_config),
            "operator_review_unsorted_intake": op_config(
                _validation_unsorted_intake_config()
            ),
            "operator_review_table": op_config(
                {
                    "output_base_path": MAP_VALIDATION_REPORTS_DEFAULTS[
                        "unsorted_review_table_output_base"
                    ],
                }
            ),
            "standalone_sorted_media_registration": op_config(
                local_sorted_registration_config(
                    store_root=MAP_VALIDATION_REPORTS_DEFAULTS["sorted_validation_store_root"],
                    max_sets=0,
                )
            ),
        }
    }


def map_cluster_smoke_run_config() -> dict[str, Any]:
    """Build run config for the bounded in-cluster ingestion smoke job.

    Returns:
        Dagster run config for the cluster-smoke workflow with bounded unsorted
        intake, local sorted registration, and review-table output.
    """

    return {
        "ops": {
            "operator_review_unsorted_intake": op_config(
                review_unsorted_intake_config(
                    output_path=MAP_CLUSTER_SMOKE_DEFAULTS["unsorted_intake_output_path"],
                    max_sets=MAP_CLUSTER_SMOKE_DEFAULTS["max_unsorted_sets"],
                    parse_embedded_gps_content=False,
                )
            ),
            "operator_review_table": op_config(
                {
                    "output_base_path": MAP_CLUSTER_SMOKE_DEFAULTS[
                        "unsorted_review_table_output_base"
                    ],
                }
            ),
            "standalone_sorted_media_registration": op_config(
                local_sorted_registration_config(
                    store_root=MAP_CLUSTER_SMOKE_DEFAULTS["sorted_validation_store_root"],
                    max_sets=MAP_CLUSTER_SMOKE_DEFAULTS["max_sorted_registration_sets"],
                )
            ),
        }
    }
