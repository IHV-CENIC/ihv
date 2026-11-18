"""Environment-backed Kubernetes step-pod settings for media Dagster jobs.

Sorted metadata and unsorted intake runs fan out media extraction work into Kubernetes step
pods. This module owns the complete runtime contract for each job: per-run concurrency,
Kubernetes Job retry limits, pod deadlines, and optional bad-node exclusions. The environment
reader remains a private implementation dependency.
"""

from __future__ import annotations

from dataclasses import dataclass as _dataclass
from typing import Literal

from common.config.environment import comma_separated_env as _comma_separated_env
from common.config.environment import int_env as _int_env

MediaStepKind = Literal["sorted", "unsorted"]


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
_MEDIA_STEP_ENV_PREFIXES: dict[MediaStepKind, str] = {
    "sorted": "MAP_SORTED_MEDIA",
    "unsorted": "MAP_UNSORTED_MEDIA",
}


def media_step_pod_settings(kind: MediaStepKind) -> MediaStepPodSettings:
    """Build one media step-pod contract from its typed environment family.

    Args:
        kind: Sorted-metadata or unsorted-intake step-pod family to resolve.

    Returns:
        Parsed step-pod settings for one Dagster media job.

    Raises:
        ValueError: If ``kind`` is not a supported media-step family.
    """

    try:
        env_prefix = _MEDIA_STEP_ENV_PREFIXES[kind]
    except KeyError as error:
        raise ValueError(f"unsupported media step kind: {kind}") from error

    defaults = _DEFAULT_MEDIA_STEP_POD_SETTINGS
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
        avoid_nodes=_comma_separated_env(f"{env_prefix}_STEP_AVOID_NODES"),
    )


__all__ = [
    "MediaStepKind",
    "MediaStepPodSettings",
    "media_step_pod_settings",
]
