"""Environment-backed Kubernetes step-pod settings for media Dagster jobs.

Sorted metadata and unsorted intake runs fan out media extraction work into Kubernetes step
pods. This module owns the runtime knobs for those pods: per-run concurrency, Kubernetes Job
retry limits, pod deadlines, and optional bad-node exclusions. The environment reader remains
a private implementation dependency.
"""

from __future__ import annotations

import os as _os

from map.ingestion.dagster_env import int_env as _int_env

SORTED_MEDIA_STEP_AVOID_NODES_ENV = "MAP_SORTED_MEDIA_STEP_AVOID_NODES"
UNSORTED_MEDIA_STEP_AVOID_NODES_ENV = "MAP_UNSORTED_MEDIA_STEP_AVOID_NODES"


def sorted_media_metadata_set_pod_concurrency() -> int:
    """Return the per-run cap for sorted metadata extraction step pods."""

    return _int_env("MAP_SORTED_MEDIA_SET_POD_CONCURRENCY", 12)


def sorted_media_metadata_step_backoff_limit() -> int:
    """Return Kubernetes Job retry attempts for each sorted metadata step pod."""

    return _int_env("MAP_SORTED_MEDIA_STEP_BACKOFF_LIMIT", 2)


def sorted_media_metadata_step_active_deadline_seconds() -> int:
    """Return the pod lifetime cap for sorted metadata extraction step pods."""

    return _int_env("MAP_SORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS", 0)


def sorted_media_metadata_step_avoid_nodes() -> list[str]:
    """Return Kubernetes node hostnames excluded from sorted metadata step pods."""

    return _node_avoidance_env_list(SORTED_MEDIA_STEP_AVOID_NODES_ENV)


def unsorted_media_intake_set_pod_concurrency() -> int:
    """Return the per-run cap for unsorted intake extraction step pods."""

    return _int_env(
        "MAP_UNSORTED_MEDIA_SET_POD_CONCURRENCY",
        sorted_media_metadata_set_pod_concurrency(),
    )


def unsorted_media_intake_step_backoff_limit() -> int:
    """Return Kubernetes Job retry attempts for each unsorted intake step pod."""

    return _int_env(
        "MAP_UNSORTED_MEDIA_STEP_BACKOFF_LIMIT",
        sorted_media_metadata_step_backoff_limit(),
    )


def unsorted_media_intake_step_active_deadline_seconds() -> int:
    """Return the pod lifetime cap for unsorted intake extraction step pods."""

    return _int_env(
        "MAP_UNSORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS",
        sorted_media_metadata_step_active_deadline_seconds(),
    )


def unsorted_media_intake_step_avoid_nodes() -> list[str]:
    """Return Kubernetes node hostnames excluded from unsorted intake step pods.

    Unsorted set-extraction pods inherit the sorted metadata exclusion list by default because
    both jobs run the same media-heavy step workload. Set
    ``MAP_UNSORTED_MEDIA_STEP_AVOID_NODES`` to override that list, or set it to an empty string
    to clear the inherited sorted exclusions for unsorted runs.
    """

    return _node_avoidance_env_list(
        UNSORTED_MEDIA_STEP_AVOID_NODES_ENV,
        fallback_env_name=SORTED_MEDIA_STEP_AVOID_NODES_ENV,
    )


def _node_avoidance_env_list(
    env_name: str, *, fallback_env_name: str | None = None
) -> list[str]:
    """Return trimmed node hostnames from a comma-separated environment variable.

    Args:
        env_name: Primary environment variable to parse.
        fallback_env_name: Environment variable to use when ``env_name`` is unset. An
            explicitly empty primary variable clears the list instead of falling back.

    Returns:
        Hostnames from the selected environment variable with whitespace and empty entries
        removed while preserving the configured order.
    """

    value = _os.environ.get(env_name)
    if value is None and fallback_env_name is not None:
        value = _os.environ.get(fallback_env_name)
    return [node.strip() for node in (value or "").split(",") if node.strip()]


__all__ = [
    "SORTED_MEDIA_STEP_AVOID_NODES_ENV",
    "UNSORTED_MEDIA_STEP_AVOID_NODES_ENV",
    "sorted_media_metadata_set_pod_concurrency",
    "sorted_media_metadata_step_active_deadline_seconds",
    "sorted_media_metadata_step_avoid_nodes",
    "sorted_media_metadata_step_backoff_limit",
    "unsorted_media_intake_set_pod_concurrency",
    "unsorted_media_intake_step_active_deadline_seconds",
    "unsorted_media_intake_step_avoid_nodes",
    "unsorted_media_intake_step_backoff_limit",
]
