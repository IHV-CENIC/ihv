"""Coordinate S3-backed Dagster reports with the backup uploader."""

from __future__ import annotations

from typing import Any
from datetime import datetime, timezone
import os

from common.values.time_helpers import parse_aware_rfc3339_utc
from ingestion.dagster.dagster_report_queue import (
    TOKEN_TAG,
    START_DEADLINE_TAG,
    PROCESSING_SECONDS,
)

from ingestion.review.review_action_s3_transport import review_action_s3_client
from storage.scripts.s3_operation_lock import (
    OperationLockSettings,
    acquire_operation_lock,
    release_operation_lock,
    operation_lock_is_ready,
)
from storage.scripts.s3_operation_lock_stores import Boto3OperationLockStore


def acquire_report_operation_lock(context: Any, operation: str) -> str:
    """Wait for and acquire the shared media-inventory lock for one Dagster run."""

    settings = OperationLockSettings.from_environment()
    store = Boto3OperationLockStore(
        review_action_s3_client(None),
        bucket=settings.bucket,
        key=settings.key,
    )
    token = context.dagster_run.tags.get(TOKEN_TAG)
    if token:
        candidate = store.read(token)
        now = datetime.now(timezone.utc)
        deadline_text = context.dagster_run.tags.get(START_DEADLINE_TAG)
        if deadline_text and now >= parse_aware_rfc3339_utc(deadline_text):
            raise RuntimeError("Report run-slot queue deadline passed before processing.")
        if (
            not candidate
            or candidate.get("owner") != f"dagster:{context.run_id}"
            or not operation_lock_is_ready(store, token, now)
            or (parse_aware_rfc3339_utc(str(candidate["expires_at"])) - now).total_seconds()
            < PROCESSING_SECONDS
        ):
            raise RuntimeError("Report admission lease is missing or cannot cover processing.")
        context.log.info("Using the inventory lock acquired before report launch.")
        return str(token)
    if os.environ.get("KUBERNETES_SERVICE_HOST"):
        raise RuntimeError("A Kubernetes report requires inventory admission before launch.")
    lease = acquire_operation_lock(
        store,
        operation=operation,
        owner=f"dagster:{context.run_id}",
        wait_seconds=settings.wait_seconds,
        lease_seconds=settings.lease_seconds,
        poll_seconds=settings.poll_seconds,
    )
    context.log.info(
        "Acquired shared media-inventory lock %s until %s",
        settings.key,
        lease.expires_at,
    )
    return lease.token


def release_report_operation_lock(context: Any, token: str) -> None:
    """Release the shared media-inventory lock when still owned by this run."""

    settings = OperationLockSettings.from_environment()
    store = Boto3OperationLockStore(
        review_action_s3_client(None),
        bucket=settings.bucket,
        key=settings.key,
    )
    released = release_operation_lock(store, token)
    context.log.info(
        "%s shared media-inventory lock %s",
        "Released" if released else "Did not own",
        settings.key,
    )


__all__ = ["acquire_report_operation_lock", "release_report_operation_lock"]
