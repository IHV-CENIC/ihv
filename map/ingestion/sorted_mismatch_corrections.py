"""Apply approved sorted-media block correction rows."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import map.ingestion.sorted_mismatch_s3 as mismatch_s3
from map.ingestion.sorted_mismatch_contracts import (
    SortedMismatchS3Root as _SortedMismatchS3Root,
    same_size as _same_size,
)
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
    """Input settings for approved sorted-media correction execution."""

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
    root = mismatch_s3.parse_s3_root(request.root_uri)
    runtime = mismatch_s3.runtime_from_request(endpoint_url=request.endpoint_url)
    backup_prefix = mismatch_s3.backup_prefix(root, request.backup_prefix, started_at)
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
            lambda prefix, plan_root: mismatch_s3.list_objects(prefix, plan_root, runtime),
        )
        report["source_prefixes"] = plan.source_prefixes
        planned_by_dest_key = plan.planned_by_dest_key
        planned_copy_operations = plan.copy_operations
        planned_generated_objects = plan.generated_objects
        destination_objects = mismatch_s3.destination_objects(
            plan.destination_prefixes,
            root,
            runtime,
        )
        copy_repairs = _prepare_destination_conflicts(
            planned_by_dest_key,
            destination_objects,
            root=root,
            runtime=runtime,
            backup_prefix=backup_prefix,
            execute=request.execute,
            report=report,
        )
        _prepare_generated_object_conflicts(
            planned_generated_objects,
            destination_objects,
            root=root,
            runtime=runtime,
            backup_prefix=backup_prefix,
            execute=request.execute,
            report=report,
        )
        for source in plan.source_prefixes:
            if source.get("operation") != "prefix_sync":
                continue
            source_uri = f"s3://{root.bucket}/{source['source_prefix']}"
            destination_uri = f"s3://{root.bucket}/{source['destination_prefix']}"
            report["syncs"].append(
                {
                    "source_uri": source_uri,
                    "destination_uri": destination_uri,
                    "status": "dry_run",
                }
            )
            if request.execute:
                mismatch_s3.sync_prefix(source_uri, destination_uri, runtime)
                report["syncs"][-1]["status"] = "synced"

        if request.execute:
            copy_repairs.extend(
                mismatch_s3.mismatched_after_sync(
                    planned_by_dest_key,
                    plan.destination_prefixes,
                    root=root,
                    runtime=runtime,
                )
            )
            copy_items = _unique_copy_items([*copy_repairs, *planned_copy_operations])
            for item in copy_items:
                if item["source_key"] != item["destination_key"]:
                    mismatch_s3.copy_object(
                        item["source_key"],
                        item["destination_key"],
                        root=root,
                        runtime=runtime,
                    )
                mismatch_s3.verify_key_matches(
                    item["source"],
                    item["destination_key"],
                    root,
                    runtime,
                )
                report["copies"].append(
                    {
                        "source_key": item["source_key"],
                        "destination_key": item["destination_key"],
                    }
                )
            mismatch_s3.verify_all_destinations(
                planned_by_dest_key,
                plan.destination_prefixes,
                root=root,
                runtime=runtime,
            )
            for item in planned_generated_objects:
                mismatch_s3.put_text_object(
                    item["destination_key"],
                    item["content"],
                    content_type=item["content_type"],
                    root=root,
                    runtime=runtime,
                )
                mismatch_s3.verify_text_object(
                    item["destination_key"],
                    item["content"],
                    root=root,
                    runtime=runtime,
                )
                report["generated_objects"].append(
                    {
                        "destination_key": item["destination_key"],
                        "relation_type": item["relation_type"],
                        "status": "written",
                    }
                )
            source_delete_keys = list(plan.source_delete_keys)
            deleted_sources = mismatch_s3.delete_keys(
                source_delete_keys,
                root=root,
                runtime=runtime,
            )
            report["deletions"].append(
                {"action": "delete_source_objects", "count": deleted_sources}
            )
            kept_source_keys = set(plan.kept_source_keys)
            remaining_sources = {
                item["source"]: len(
                    mismatch_s3.list_objects(item["source_prefix"], root, runtime)
                )
                for item in plan.source_prefixes
            }
            unexpected_remaining = {
                item["source"]: [
                    str(source.get("Key") or "")
                    for source in mismatch_s3.list_objects(
                        item["source_prefix"],
                        root,
                        runtime,
                    )
                    if str(source.get("Key") or "") not in kept_source_keys
                ]
                for item in plan.source_prefixes
            }
            unexpected_remaining = {
                source: keys for source, keys in unexpected_remaining.items() if keys
            }
            if unexpected_remaining:
                raise RuntimeError(
                    "source objects remain after delete: "
                    f"{ {k: len(v) for k, v in unexpected_remaining.items()} }"
                )
        else:
            remaining_sources = {
                item["source"]: int(item["object_count"]) for item in plan.source_prefixes
            }

        report["status"] = "success"
        report["summary"] = {
            "approved_rows": len(rows),
            "planned_destination_objects": len(planned_by_dest_key),
            "planned_object_copies": len(planned_copy_operations),
            "planned_generated_objects": len(planned_generated_objects),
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
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _unique_copy_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    for item in items:
        key = str(item.get("destination_key") or "")
        if key:
            unique[key] = item
    return list(unique.values())


def _prepare_destination_conflicts(
    planned_by_dest_key: dict[str, dict[str, Any]],
    destination_objects: dict[str, dict[str, Any]],
    *,
    root: _SortedMismatchS3Root,
    runtime: mismatch_s3.SortedMismatchRuntime,
    backup_prefix: str,
    execute: bool,
    report: dict[str, Any],
) -> list[dict[str, Any]]:
    copy_repairs: list[dict[str, Any]] = []
    for destination_key, item in planned_by_dest_key.items():
        existing = destination_objects.get(destination_key)
        if existing is None or _same_size(item["source"], existing):
            continue
        backup_key = f"{backup_prefix}/size-conflict/{destination_key}"
        report["backups"].append(
            {
                "action": "backup_size_conflict_destination",
                "key": destination_key,
                "backup_key": backup_key,
                "status": "dry_run",
            }
        )
        if execute:
            mismatch_s3.copy_object(destination_key, backup_key, root=root, runtime=runtime)
            mismatch_s3.verify_key_matches(existing, backup_key, root, runtime)
            report["backups"][-1]["status"] = "backed_up"
        copy_repairs.append(item)
    return copy_repairs


def _deleted_count(report: dict[str, Any], action: str) -> int:
    return sum(
        int(item.get("count") or 0)
        for item in report.get("deletions", [])
        if item.get("action") == action
    )


def _prepare_generated_object_conflicts(
    generated_objects: list[dict[str, str]],
    destination_objects: dict[str, dict[str, Any]],
    *,
    root: _SortedMismatchS3Root,
    runtime: mismatch_s3.SortedMismatchRuntime,
    backup_prefix: str,
    execute: bool,
    report: dict[str, Any],
) -> None:
    """Back up any pre-existing key before writing a reserved lineage marker."""

    for item in generated_objects:
        destination_key = item["destination_key"]
        existing = destination_objects.get(destination_key)
        if existing is None:
            continue
        backup_key = f"{backup_prefix}/generated-marker-conflict/{destination_key}"
        report["backups"].append(
            {
                "action": "backup_generated_marker_destination",
                "key": destination_key,
                "backup_key": backup_key,
                "status": "dry_run",
            }
        )
        if execute:
            mismatch_s3.copy_object(destination_key, backup_key, root=root, runtime=runtime)
            mismatch_s3.verify_key_matches(existing, backup_key, root, runtime)
            report["backups"][-1]["status"] = "backed_up"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


__all__ = [
    "DEFAULT_SORTED_MISMATCH_APPLY_REPORT_PATH",
    "DEFAULT_SORTED_MISMATCH_CSV_PATH",
    "DEFAULT_SORTED_MISMATCH_ROOT_URI",
    "SortedMismatchCorrectionRequest",
    "apply_sorted_mismatch_corrections",
]
