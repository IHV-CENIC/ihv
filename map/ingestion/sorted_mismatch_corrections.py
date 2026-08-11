"""Coordinate approved sorted-media correction planning and report persistence."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from map.ingestion import sorted_mismatch_execution as _execution
from map.ingestion import sorted_mismatch_execution_context as _execution_context
from map.ingestion import sorted_mismatch_s3_transport as _s3_transport
from map.ingestion.sorted_mismatch_plan_builder import (
    build_sorted_mismatch_correction_plan as _build_sorted_mismatch_correction_plan,
)
from scripts.json_helpers import write_json

DEFAULT_SORTED_MISMATCH_CSV_PATH = (
    "/var/lib/map-ingestion/reports/sorted-media-tag-mismatches.csv"
)
DEFAULT_SORTED_MISMATCH_APPLY_REPORT_PATH = (
    "/var/lib/map-ingestion/reports/sorted-media-mismatch-apply-report.json"
)
DEFAULT_SORTED_MISMATCH_ROOT_URI = "s3://ihv-cenic/IHV/SORTED/BLOCKS/"


@dataclass(frozen=True)
class SortedMismatchCorrectionRequest:
    """Input settings for approved sorted-media correction execution.

    Attributes:
        mismatch_csv_path: Approved correction-row CSV artifact.
        output_report_path: Durable JSON execution-report destination.
        root_uri: S3 root containing sorted block media.
        backup_prefix: Optional explicit S3 prefix for conflict backups.
        execute: Whether the plan may mutate S3 instead of remaining a dry run.
        endpoint_url: Optional S3-compatible endpoint override.
    """

    mismatch_csv_path: str | Path = DEFAULT_SORTED_MISMATCH_CSV_PATH
    output_report_path: str | Path = DEFAULT_SORTED_MISMATCH_APPLY_REPORT_PATH
    root_uri: str = DEFAULT_SORTED_MISMATCH_ROOT_URI
    backup_prefix: str = ""
    execute: bool = False
    endpoint_url: str | None = None


def apply_sorted_mismatch_corrections(
    request: SortedMismatchCorrectionRequest,
) -> dict[str, Any]:
    """Plan or apply approved sorted-media mismatch corrections.

    Args:
        request: Correction input paths, S3 root, backup prefix, and execution flag.

    Returns:
        JSON-serializable report payload written to ``request.output_report_path``.
    """

    started_at = _utc_now()
    root = _s3_transport.parse_s3_root(request.root_uri)
    runtime = _s3_transport.runtime_from_request(endpoint_url=request.endpoint_url)
    backup_prefix = _s3_transport.backup_prefix(root, request.backup_prefix, started_at)
    report: dict[str, Any] = {
        "schema_version": 1,
        "started_at": started_at,
        "finished_at": None,
        "status": "running",
        "execute": bool(request.execute),
        "source_csv": str(request.mismatch_csv_path),
        "root_uri": request.root_uri,
        "bucket": root.bucket,
        "root_prefix": root.prefix,
        "backup_prefix": backup_prefix,
        "source_prefixes": [],
        "syncs": [],
        "backups": [],
        "copies": [],
        "generated_objects": [],
        "deletions": [],
        "errors": [],
        "summary": {},
    }
    try:
        rows = _read_rows(Path(request.mismatch_csv_path))
        plan = _build_sorted_mismatch_correction_plan(
            rows,
            root,
            lambda prefix, plan_root: _s3_transport.list_objects(prefix, plan_root, runtime),
        )
        report["source_prefixes"] = plan.source_prefixes
        remaining_sources = _execution.apply_sorted_mismatch_plan(
            _execution_context.SortedMismatchExecutionContext(
                root=root,
                runtime=runtime,
                backup_prefix=backup_prefix,
                execute=request.execute,
                report=report,
            ),
            plan,
        )
        report["status"] = "success"
        report["summary"] = {
            "approved_rows": len(rows),
            "planned_destination_objects": len(plan.planned_by_dest_key),
            "planned_object_copies": len(plan.copy_operations),
            "planned_generated_objects": len(plan.generated_objects),
            "sync_count": len(report["syncs"]),
            "copy_repair_count": len(report["copies"]),
            "backed_up_objects": len(report["backups"]),
            "deleted_source_objects": _deleted_count(report, "delete_source_objects"),
            "deleted_extra_destination_objects": _deleted_count(
                report,
                "delete_extra_destination_objects",
            ),
            "remaining_source_objects": remaining_sources,
        }
    except Exception as exc:
        report["status"] = "failed"
        report["errors"].append(str(exc))
        raise
    finally:
        report["finished_at"] = _utc_now()
        write_json(
            Path(request.output_report_path),
            report,
            create_parents=True,
            sort_keys=True,
        )
    return report


def _read_rows(path: Path) -> list[dict[str, str]]:
    """Read approved correction rows from one CSV artifact.

    Args:
        path: Approved sorted-mismatch CSV path.

    Returns:
        Header-keyed correction rows in source order.
    """

    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _deleted_count(report: dict[str, Any], action: str) -> int:
    """Return the summed deletion count for one report action."""

    return sum(
        int(item.get("count") or 0)
        for item in report.get("deletions", [])
        if item.get("action") == action
    )


def _utc_now() -> str:
    """Return the current UTC timestamp in report-compatible ISO-8601 form."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


__all__ = [
    "DEFAULT_SORTED_MISMATCH_APPLY_REPORT_PATH",
    "DEFAULT_SORTED_MISMATCH_CSV_PATH",
    "DEFAULT_SORTED_MISMATCH_ROOT_URI",
    "SortedMismatchCorrectionRequest",
    "apply_sorted_mismatch_corrections",
]
