"""Environment-backed Kubernetes step-pod settings for media Dagster jobs.

Sorted metadata and unsorted intake runs fan out media extraction work into Kubernetes step
pods. This module owns the complete runtime contract for each job: per-run concurrency,
Kubernetes Job retry limits, pod deadlines, and optional bad-node exclusions. The environment
reader remains a private implementation dependency.
"""

from __future__ import annotations

from dataclasses import dataclass as _dataclass
import os as _os

from map.ingestion.dagster_env import int_env as _int_env

_SORTED_MEDIA_STEP_AVOID_NODES_ENV = "MAP_SORTED_MEDIA_STEP_AVOID_NODES"
_UNSORTED_MEDIA_STEP_AVOID_NODES_ENV = "MAP_UNSORTED_MEDIA_STEP_AVOID_NODES"


@_dataclass(frozen=True)
class MediaStepPodSettings:
    """Kubernetes execution settings shared by one media Dagster job.

    Attributes:
        max_concurrent: Maximum number of set-extraction pods running in one Dagster run.
        backoff_limit: Kubernetes Job retry limit for each failed step pod.
        active_deadline_seconds: Optional pod lifetime cap; non-positive values omit it.
        avoid_nodes: Kubernetes node hostnames excluded from step-pod placement.
    """

    max_concurrent: int
    backoff_limit: int
    active_deadline_seconds: int
    avoid_nodes: tuple[str, ...]


_DEFAULT_MEDIA_STEP_POD_SETTINGS = MediaStepPodSettings(12, 2, 0, ())


def sorted_media_metadata_step_pod_settings() -> MediaStepPodSettings:
    """Return the complete step-pod contract for sorted metadata extraction."""

    return _step_pod_settings(
        env_prefix="MAP_SORTED_MEDIA",
        defaults=_DEFAULT_MEDIA_STEP_POD_SETTINGS,
        avoid_nodes_env_name=_SORTED_MEDIA_STEP_AVOID_NODES_ENV,
    )


def unsorted_media_intake_step_pod_settings() -> MediaStepPodSettings:
    """Return the complete step-pod contract for unsorted intake extraction.

    Unsorted extraction inherits every sorted-media setting unless its matching
    ``MAP_UNSORTED_MEDIA_*`` environment variable is set. An explicitly empty
    ``MAP_UNSORTED_MEDIA_STEP_AVOID_NODES`` value clears inherited exclusions.
    """

    return _step_pod_settings(
        env_prefix="MAP_UNSORTED_MEDIA",
        defaults=sorted_media_metadata_step_pod_settings(),
        avoid_nodes_env_name=_UNSORTED_MEDIA_STEP_AVOID_NODES_ENV,
        fallback_avoid_nodes_env_name=_SORTED_MEDIA_STEP_AVOID_NODES_ENV,
    )


def _step_pod_settings(
    *,
    env_prefix: str,
    defaults: MediaStepPodSettings,
    avoid_nodes_env_name: str,
    fallback_avoid_nodes_env_name: str | None = None,
) -> MediaStepPodSettings:
    """Build one media step-pod contract from an environment-variable family.

    Args:
        env_prefix: Shared prefix for concurrency, retry, and deadline variables.
        defaults: Values used when the matching environment variable is unset.
        avoid_nodes_env_name: Primary comma-separated node-exclusion variable.
        fallback_avoid_nodes_env_name: Node-exclusion variable used only when the primary
            variable is unset.

    Returns:
        Parsed step-pod settings for one Dagster media job.
    """

    return MediaStepPodSettings(
        max_concurrent=_int_env(
            f"{env_prefix}_SET_POD_CONCURRENCY",
            defaults.max_concurrent,
        ),
        backoff_limit=_int_env(
            f"{env_prefix}_STEP_BACKOFF_LIMIT",
            defaults.backoff_limit,
        ),
        active_deadline_seconds=_int_env(
            f"{env_prefix}_STEP_POD_ACTIVE_DEADLINE_SECONDS",
            defaults.active_deadline_seconds,
        ),
        avoid_nodes=_node_avoidance_env_nodes(
            avoid_nodes_env_name,
            fallback_env_name=fallback_avoid_nodes_env_name,
        ),
    )


def _node_avoidance_env_nodes(
    env_name: str, *, fallback_env_name: str | None = None
) -> tuple[str, ...]:
    """Return trimmed node hostnames from a comma-separated environment variable.

    An explicitly empty primary value produces an empty tuple instead of applying a fallback.
    """

    value = _os.environ.get(env_name)
    if value is None and fallback_env_name is not None:
        value = _os.environ.get(fallback_env_name)
    return tuple(node.strip() for node in (value or "").split(",") if node.strip())


__all__ = [
    "MediaStepPodSettings",
    "sorted_media_metadata_step_pod_settings",
    "unsorted_media_intake_step_pod_settings",
]
