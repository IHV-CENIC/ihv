"""Define the direct execution context for sorted-media mismatch mutations.

The report coordinator constructs this immutable context once, destination preflight records
backup evidence through it, and the guarded executor consumes the same context for later
copy, verification, marker, and source-delete phases.
"""

from __future__ import annotations

from dataclasses import dataclass as _dataclass
from typing import Any as _Any

from ingestion.sorting.sorted_mismatch_contracts import (
    SortedMismatchS3Root as _SortedMismatchS3Root,
)
from ingestion.sorting.sorted_mismatch_s3_transport import (
    SortedMismatchRuntime as _SortedMismatchRuntime,
)


@_dataclass(frozen=True)
class SortedMismatchExecutionContext:
    """Hold the S3 runtime and mutable evidence for one correction plan.

    Attributes:
        root: Bucket and prefix containing sorted-media objects.
        runtime: AWS CLI executable and endpoint settings.
        backup_prefix: S3 prefix for overwritten destination backups.
        execute: Whether mutations should run or remain a dry run.
        report: Mutable report envelope receiving operation evidence.
    """

    root: _SortedMismatchS3Root
    runtime: _SortedMismatchRuntime
    backup_prefix: str
    execute: bool
    report: dict[str, _Any]


__all__ = ["SortedMismatchExecutionContext"]
