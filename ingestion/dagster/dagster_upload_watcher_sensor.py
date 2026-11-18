"""Compose direct upload-watcher owners in the production Dagster daemon.

This module is the only watcher owner that imports Dagster or creates in-cluster clients. Its
framework-free settings, cursor, and S3 snapshot contracts live in direct watcher modules.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ingestion.dagster.dagster_upload_watcher_settings import UploadWatcherSettings
from ingestion.dagster.dagster_upload_watcher_state import (
    UploadWatcherState,
    next_watcher_state,
)
from ingestion.dagster.dagster_upload_watcher_snapshot import stable_upload_snapshot
from ingestion.dagster.dagster_upload_watcher_scaling import (
    DeploymentScaleClient,
    apply_scale_decision,
    read_media_queue_counts,
)


def build_unified_upload_watcher_sensor(job: Any) -> Any:
    """Build the production-only Dagster sensor from direct watcher owners.

    Args:
        job: Catalog-only production pipeline launched after a settled upload change.

    Returns:
        Dagster sensor that updates its cursor every tick and optionally emits one run request.
    """

    from dagster import DefaultSensorStatus, RunRequest, SkipReason, sensor  # type: ignore[import-not-found]

    from ingestion.dagster.dagster_production_run_config import (
        map_production_ingestion_run_config,
    )
    from ingestion.review.review_action_s3_transport import review_action_s3_client

    @sensor(
        name="map_unified_upload_watcher",
        job=job,
        default_status=DefaultSensorStatus.RUNNING,
        minimum_interval_seconds=UploadWatcherSettings.from_env().poll_seconds,
        description=(
            "Arms on the current settled upload snapshot, launches the catalog-only "
            "production pipeline for new uploads, and reconciles field-capture queue scaling."
        ),
    )
    def map_unified_upload_watcher(context: Any) -> Any:
        """Evaluate both durable sources in one bounded Dagster daemon tick.

        The sensor persists its durable state before returning, so an upload change maps to
        one stable run key even when a daemon process restarts between evaluations.
        """

        settings = UploadWatcherSettings.from_env()
        now_epoch = int(datetime.now(tz=UTC).timestamp())
        snapshot = stable_upload_snapshot(
            review_action_s3_client(None),
            settings,
            now_epoch=now_epoch,
        )
        queue_counts = read_media_queue_counts()
        next_state, decision, uploads_changed = next_watcher_state(
            UploadWatcherState.from_cursor(context.cursor),
            snapshot,
            queue_counts,
            now_epoch=now_epoch,
            cooldown_seconds=settings.cooldown_seconds,
        )
        if decision.worker_replicas is not None or decision.stt_replicas is not None:
            apply_scale_decision(
                _in_cluster_scale_client(),
                decision,
                namespace=settings.namespace,
            )
        context.update_cursor(next_state.to_cursor())
        if uploads_changed:
            return RunRequest(
                run_key=f"settled-upload-snapshot:{snapshot.fingerprint}",
                run_config=map_production_ingestion_run_config(),
                tags={
                    "map/upload-snapshot": snapshot.fingerprint,
                    "map/upload-object-count": str(snapshot.object_count),
                    "map/watcher": "unified-upload-watcher",
                },
            )
        if next_state.upload_fingerprint == snapshot.fingerprint and context.cursor is None:
            return SkipReason(
                "Armed on "
                f"{snapshot.object_count} settled upload object(s); no historical run."
            )
        return SkipReason(
            "No settled upload change; "
            f"queue worker={queue_counts.worker_jobs}, stt={queue_counts.stt_jobs}."
        )

    return map_unified_upload_watcher


def _in_cluster_scale_client() -> DeploymentScaleClient:
    """Create the Kubernetes client only in the daemon's in-cluster runtime.

    Returns:
        AppsV1 client restricted by the daemon ServiceAccount's scale-only Role.
    """

    from kubernetes import client, config

    config.load_incluster_config()
    return client.AppsV1Api()


__all__ = ["build_unified_upload_watcher_sensor"]
