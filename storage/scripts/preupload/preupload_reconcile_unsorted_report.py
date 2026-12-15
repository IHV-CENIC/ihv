"""Plan processed-unsorted reconciliation from a sorting copy report.

This pure owner filters completed sorting operations, validates their source and destination
paths, and groups every retained destination by local source. Local filesystem inspection and
verified duplicate cleanup belong to :mod:`preupload_reconcile_unsorted_candidates`; mutation
belongs to :mod:`preupload_reconcile_unsorted_execution`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

from common.s3.uri import safe_relative_s3_key as _safe_relative_s3_key
from common.io.json_helpers import load_json_object

from storage.scripts.preupload.preupload_reconcile_rclone import (
    relative_key_under_prefix as _relative_key_under_prefix,
)


CANONICAL_SORTED_PREFIX = "IHV/SORTED/BLOCKS/"
# Destinations below the upload prefix that the local upload root mirrors. A completed move
# to one of them moves the local source there too, so the next upload keeps the new path and
# does not restore the old one.
UPLOAD_ROOT_DESTINATIONS = ("_unsorted/NO_GPS/", "_misc/")


@dataclass(frozen=True)
class ProcessedUnsortedSourcePlan:
    """Destinations reported for one processed local unsorted source.

    Attributes:
        source_relative: Safe path below the local upload root.
        destination_relatives: Ordered safe paths below the selected destination root. ``None``
            retains a completed report operation whose destination is absent or unsafe so the
            executor can quarantine the corresponding source.
        destination_root: Use the upload root for NO_GPS and ``_misc/`` moves, the archive root
            for UGCS, OFFICE, and CREEK moves, and the sorted root otherwise.
    """

    source_relative: Path
    destination_relatives: tuple[Path | None, ...]
    destination_root: Literal["sorted", "upload", "archive"] = "sorted"


def load_processed_unsorted_plans(
    copy_report: Path,
    *,
    s3_prefix: str,
) -> tuple[ProcessedUnsortedSourcePlan, ...]:
    """Load safe processed-source plans from a sorting copy report.

    Args:
        copy_report: JSON report containing completed sorting operations.
        s3_prefix: S3 prefix corresponding to the local upload root.

    Returns:
        Source plans in first-seen report order. Failed operations, sources outside the upload
        prefix, non-unsorted sources, and unsafe source paths are omitted.

    Raises:
        ValueError: If ``copy_report`` is invalid or does not contain a JSON object.
    """

    payload = load_json_object(copy_report)
    destinations_by_source: dict[
        tuple[Path, Literal["sorted", "upload", "archive"]], list[Path | None]
    ] = {}
    for operation in payload.get("operations") or []:
        if not isinstance(operation, Mapping):
            continue
        if operation.get("status") not in {"copied", "moved"}:
            continue
        source_key = str(operation.get("source_key") or "").strip("/")
        relative = _relative_key_under_prefix(source_key, s3_prefix)
        if not relative or not relative.startswith("_unsorted/"):
            continue
        source_relative = _safe_relative_path(relative)
        if source_relative is None:
            continue
        destination_key = str(operation.get("destination_key") or "")
        upload_relative = _relative_key_under_prefix(destination_key.strip("/"), s3_prefix)
        destination_root: Literal["sorted", "upload", "archive"] = "sorted"
        if upload_relative and upload_relative.startswith(UPLOAD_ROOT_DESTINATIONS):
            destination_root = "upload"
            destination_relative = _safe_relative_path(upload_relative)
        elif destination_key.startswith(
            ("IHV/SORTED/UGCS/", "IHV/SORTED/OFFICE/", "IHV/SORTED/CREEK/")
        ):
            destination_root = "archive"
            archive_relative = _safe_relative_s3_key(destination_key, "IHV/SORTED")
            destination_relative = Path(archive_relative) if archive_relative else None
        else:
            destination_relative = _sorted_destination_relative_path(destination_key)
        destinations_by_source.setdefault((source_relative, destination_root), []).append(
            destination_relative
        )
    return tuple(
        ProcessedUnsortedSourcePlan(source, tuple(destinations), destination_root)
        for (source, destination_root), destinations in destinations_by_source.items()
    )


def _safe_relative_path(relative: str) -> Path | None:
    """Convert a report-relative POSIX path while rejecting traversal.

    Args:
        relative: Candidate path below a known report prefix.

    Returns:
        A local relative path, or ``None`` for absolute or parent-traversing input.
    """

    path = PurePosixPath(relative)
    if path.is_absolute() or ".." in path.parts:
        return None
    return Path(*path.parts)


def _sorted_destination_relative_path(destination_key: str) -> Path | None:
    """Return a safe relative path below the canonical sorted S3 prefix.

    Args:
        destination_key: Full destination object key from a completed report operation.

    Returns:
        The validated path below ``IHV/SORTED/BLOCKS``, or ``None`` when unsafe or outside it.
    """

    relative = _relative_key_under_prefix(destination_key.strip("/"), CANONICAL_SORTED_PREFIX)
    if not relative:
        return None
    return _safe_relative_path(relative)


__all__ = ["ProcessedUnsortedSourcePlan", "load_processed_unsorted_plans"]
