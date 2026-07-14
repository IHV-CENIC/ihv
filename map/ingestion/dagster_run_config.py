"""Build zero-config Dagster run configs for map ingestion jobs.

These helpers assemble the dictionaries passed to Dagster jobs, combining
static defaults with environment overrides for validation, review, smoke, and
production ingestion workflows. They keep run-config generation testable
without importing Dagster runtime types.
"""

from __future__ import annotations

from typing import Any as _Any

from map.ingestion.dagster_config import (
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS as _SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
)
from map.ingestion.dagster_operational_config import (
    MAP_CLUSTER_SMOKE_DEFAULTS as _MAP_CLUSTER_SMOKE_DEFAULTS,
    MAP_VALIDATION_REPORTS_DEFAULTS as _MAP_VALIDATION_REPORTS_DEFAULTS,
    UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS as _UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
)
import map.ingestion.dagster_step_config as _dagster_step_config
from map.ingestion.dagster_env import bool_env as _bool_env
from map.ingestion.dagster_run_config_helpers import (
    local_sorted_registration_config as _local_sorted_registration_config,
    ops_run_config as _ops_run_config,
    review_unsorted_intake_config as _review_unsorted_intake_config,
)


def _validation_unsorted_intake_config() -> dict[str, _Any]:
    """Return unsorted intake config for full validation/reporting jobs.

    Returns:
        Review-oriented unsorted-intake config targeting the validation report
        output path and environment-controlled embedded GPS parsing.
    """

    return _review_unsorted_intake_config(
        output_path=_MAP_VALIDATION_REPORTS_DEFAULTS["unsorted_intake_output_path"],
        max_sets=0,
        parse_embedded_gps_content=_bool_env(
            "MAP_VALIDATION_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT",
            True,
        ),
    )


def unsorted_media_review_table_run_config() -> dict[str, _Any]:
    """Build run config for the unsorted intake plus review-table job.

    Returns:
        Dagster run config for discovering unsorted sets, extracting each set
        in its own Kubernetes step pod, and writing review-table artifacts.
    """

    op_config = {
        **_validation_unsorted_intake_config(),
        **_UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
    }
    run_config = _ops_run_config(
        {
            "unsorted_intake_set_paths": op_config,
            "unsorted_intake_extract_set": op_config,
            "unsorted_intake_merge_sets": op_config,
        }
    )
    run_config["execution"] = _k8s_step_execution_config(
        max_concurrent=_dagster_step_config.unsorted_media_intake_set_pod_concurrency(),
        backoff_limit=_dagster_step_config.unsorted_media_intake_step_backoff_limit(),
        active_deadline_seconds=(
            _dagster_step_config.unsorted_media_intake_step_active_deadline_seconds()
        ),
        avoid_nodes=_dagster_step_config.unsorted_media_intake_step_avoid_nodes(),
    )
    return run_config


def unsorted_review_intake_defaults() -> dict[str, _Any]:
    """Return zero-config defaults for the operator-facing unsorted review asset.

    Returns:
        The nested op config used by the unsorted review intake asset.
    """

    return _validation_unsorted_intake_config()


def sorted_media_metadata_run_config() -> dict[str, _Any]:
    """Build the Dagster run config for the parallel sorted metadata report job.

    Returns:
        Dagster run config for discovering sorted sets, extracting one set per
        Kubernetes step pod, and merging the partial reports.
    """

    op_config = dict(_SORTED_MEDIA_METADATA_REPORT_DEFAULTS)
    run_config = _ops_run_config(
        {
            "sorted_metadata_set_paths": op_config,
            "sorted_metadata_extract_set": op_config,
            "sorted_metadata_merge_sets": op_config,
        }
    )
    run_config["execution"] = _k8s_step_execution_config(
        max_concurrent=_dagster_step_config.sorted_media_metadata_set_pod_concurrency(),
        backoff_limit=_dagster_step_config.sorted_media_metadata_step_backoff_limit(),
        active_deadline_seconds=(
            _dagster_step_config.sorted_media_metadata_step_active_deadline_seconds()
        ),
        avoid_nodes=_dagster_step_config.sorted_media_metadata_step_avoid_nodes(),
    )
    return run_config


def _k8s_step_execution_config(
    *,
    max_concurrent: int,
    backoff_limit: int,
    active_deadline_seconds: int,
    avoid_nodes: list[str],
) -> dict[str, _Any]:
    """Build shared Kubernetes step-executor run config.

    Args:
        max_concurrent: Maximum number of Dagster step pods running at once.
        backoff_limit: Kubernetes retry count for failed step pods.
        active_deadline_seconds: Optional pod deadline; non-positive values omit it.
        avoid_nodes: Kubernetes hostnames excluded from step-pod placement.

    Returns:
        Dagster Kubernetes executor configuration with optional deadline and affinity settings.
    """

    step_k8s_config: dict[str, _Any] = {
        "job_spec_config": {
            "backoff_limit": backoff_limit,
        },
    }
    pod_spec_config: dict[str, _Any] = {}
    if active_deadline_seconds > 0:
        pod_spec_config["active_deadline_seconds"] = active_deadline_seconds
    if avoid_nodes:
        pod_spec_config["affinity"] = _node_avoidance_affinity(avoid_nodes)
    if pod_spec_config:
        step_k8s_config["pod_spec_config"] = pod_spec_config

    return {
        "config": {
            "max_concurrent": max_concurrent,
            "step_k8s_config": step_k8s_config,
        },
    }


def _node_avoidance_affinity(avoid_nodes: list[str]) -> dict[str, _Any]:
    """Return Kubernetes node-affinity config excluding configured hostnames.

    Args:
        avoid_nodes: Kubernetes node hostnames that should not receive media
            extraction step pods.

    Returns:
        Dagster Kubernetes pod-spec affinity payload with a single hostname
        ``NotIn`` selector expression.
    """

    return {
        "node_affinity": {
            "required_during_scheduling_ignored_during_execution": {
                "node_selector_terms": [
                    {
                        "match_expressions": [
                            {
                                "key": "kubernetes.io/hostname",
                                "operator": "NotIn",
                                "values": avoid_nodes,
                            },
                        ],
                    },
                ],
            },
        },
    }


def map_validation_reports_run_config() -> dict[str, _Any]:
    """Build run config for the operator-facing full validation reports job.

    Returns:
        Dagster run config that refreshes sorted metadata, unsorted intake,
        review-table artifacts, and a report-local sorted-registration catalog
        without copy/tagging or live publish side effects.
    """

    sorted_metadata_config = {
        **_SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
        "output_path": _MAP_VALIDATION_REPORTS_DEFAULTS["sorted_metadata_output_path"],
    }
    return _ops_run_config(
        {
            "standalone_sorted_media_metadata_report": sorted_metadata_config,
            "operator_review_unsorted_intake": _validation_unsorted_intake_config(),
            "operator_review_table": {
                "output_base_path": _MAP_VALIDATION_REPORTS_DEFAULTS[
                    "unsorted_review_table_output_base"
                ],
            },
            "standalone_sorted_media_registration": _local_sorted_registration_config(
                store_root=_MAP_VALIDATION_REPORTS_DEFAULTS["sorted_validation_store_root"],
                max_sets=0,
            ),
        }
    )


def map_cluster_smoke_run_config() -> dict[str, _Any]:
    """Build run config for the bounded in-cluster ingestion smoke job.

    Returns:
        Dagster run config for the cluster-smoke workflow with bounded unsorted
        intake, local sorted registration, and review-table output.
    """

    return _ops_run_config(
        {
            "operator_review_unsorted_intake": _review_unsorted_intake_config(
                output_path=_MAP_CLUSTER_SMOKE_DEFAULTS["unsorted_intake_output_path"],
                max_sets=_MAP_CLUSTER_SMOKE_DEFAULTS["max_unsorted_sets"],
                parse_embedded_gps_content=False,
            ),
            "operator_review_table": {
                "output_base_path": _MAP_CLUSTER_SMOKE_DEFAULTS[
                    "unsorted_review_table_output_base"
                ],
            },
            "standalone_sorted_media_registration": _local_sorted_registration_config(
                store_root=_MAP_CLUSTER_SMOKE_DEFAULTS["sorted_validation_store_root"],
                max_sets=_MAP_CLUSTER_SMOKE_DEFAULTS["max_sorted_registration_sets"],
            ),
        }
    )


__all__ = [
    "map_cluster_smoke_run_config",
    "map_validation_reports_run_config",
    "sorted_media_metadata_run_config",
    "unsorted_media_review_table_run_config",
    "unsorted_review_intake_defaults",
]
