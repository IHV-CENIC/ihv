"""Coordinate S3-backed Dagster reports with the backup uploader."""

from __future__ import annotations

from typing import Any

from map.ingestion.review_action_s3_transport import review_action_s3_client
from storage.scripts.s3_operation_lock import (
    OperationLockSettings,
    acquire_operation_lock,
    release_operation_lock,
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
