"""Apply approved sorted-media block correction rows."""

from __future__ import annotations

import csv
import json
import os
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from scripts.json_helpers import write_json

DEFAULT_SORTED_MISMATCH_CSV_PATH = (
    "/var/lib/map-ingestion/reports/sorted-media-tag-mismatches.csv"
)
DEFAULT_SORTED_MISMATCH_APPLY_REPORT_PATH = (
    "/var/lib/map-ingestion/reports/sorted-media-mismatch-apply-report.json"
)
DEFAULT_SORTED_MISMATCH_ROOT_URI = "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"


@dataclass(frozen=True)
class SortedMismatchCorrectionRequest:
    """Input settings for approved sorted-media correction execution."""

    mismatch_csv_path: str | Path = DEFAULT_SORTED_MISMATCH_CSV_PATH
    output_report_path: str | Path = DEFAULT_SORTED_MISMATCH_APPLY_REPORT_PATH
    root_uri: str = DEFAULT_SORTED_MISMATCH_ROOT_URI
    backup_prefix: str = ""
    execute: bool = False
    endpoint_url: str | None = None
    aws_cli: str | None = None


@dataclass(frozen=True)
class _S3Root:
    bucket: str
    prefix: str


@dataclass(frozen=True)
class _Runtime:
    aws: str
    endpoint_url: str | None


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
    root = _parse_s3_root(request.root_uri)
    runtime = _runtime(request)
    backup_prefix = _backup_prefix(root, request.backup_prefix, started_at)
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
        "deletions": [],
        "errors": [],
        "summary": {},
    }
    try:
        rows = _read_rows(Path(request.mismatch_csv_path))
        plan = _build_plan(rows, root, runtime)
        report["source_prefixes"] = plan["source_prefixes"]
        planned_by_dest_key: dict[str, dict[str, Any]] = plan["planned_by_dest_key"]
        destination_objects = _destination_objects(plan["destination_prefixes"], root, runtime)
        copy_repairs = _prepare_destination_conflicts(
            planned_by_dest_key,
            destination_objects,
            root=root,
            runtime=runtime,
            backup_prefix=backup_prefix,
            execute=request.execute,
            report=report,
        )
        for source in plan["source_prefixes"]:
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
                _sync_prefix(source_uri, destination_uri, runtime)
                report["syncs"][-1]["status"] = "synced"

        if request.execute:
            copy_repairs.extend(
                _mismatched_after_sync(
                    planned_by_dest_key,
                    plan["destination_prefixes"],
                    root=root,
                    runtime=runtime,
                )
            )
            for item in copy_repairs:
                _copy_object(
                    item["source_key"],
                    item["destination_key"],
                    root=root,
                    runtime=runtime,
                )
                _verify_key_matches(item["source"], item["destination_key"], root, runtime)
                report["copies"].append(
                    {
                        "source_key": item["source_key"],
                        "destination_key": item["destination_key"],
                    }
                )
            _verify_all_destinations(
                planned_by_dest_key,
                plan["destination_prefixes"],
                root=root,
                runtime=runtime,
            )
            source_delete_keys = _source_delete_keys(plan["source_prefixes"], root, runtime)
            deleted_sources = _delete_keys(source_delete_keys, root=root, runtime=runtime)
            report["deletions"].append(
                {"action": "delete_source_objects", "count": deleted_sources}
            )
            remaining_sources = {
                item["source"]: len(_list_objects(item["source_prefix"], root, runtime))
                for item in plan["source_prefixes"]
            }
            if any(remaining_sources.values()):
                raise RuntimeError(f"source objects remain after delete: {remaining_sources}")
        else:
            remaining_sources = {
                item["source"]: int(item["object_count"])
                for item in plan["source_prefixes"]
            }

        report["status"] = "success"
        report["summary"] = {
            "approved_rows": len(rows),
            "planned_destination_objects": len(planned_by_dest_key),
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


def _build_plan(
    rows: list[dict[str, str]],
    root: _S3Root,
    runtime: _Runtime,
) -> dict[str, Any]:
    source_prefixes: list[dict[str, str]] = []
    destination_prefixes: set[str] = set()
    planned_by_dest_key: dict[str, dict[str, Any]] = {}
    for row in rows:
        relative_path = str(row.get("relative_set_path") or "").strip("/")
        path_block = str(row.get("path_block") or "").strip()
        suggested_block = str(row.get("gps_suggested_block") or "").strip()
        category = str(row.get("finding_category") or "").strip()
        if category != "spatial_discrepancy":
            raise ValueError(f"unsupported finding category for {relative_path}: {category}")
        parts = relative_path.split("/", 1)
        if len(parts) != 2 or not path_block or parts[0] != path_block:
            raise ValueError(f"relative path does not start with path_block: {relative_path}")
        if not suggested_block or suggested_block == path_block:
            raise ValueError(f"invalid suggested block for {relative_path}: {suggested_block}")
        destination_path = f"{suggested_block}/{parts[1]}"
        source_prefix = f"{root.prefix}/{relative_path}/"
        destination_prefix = f"{root.prefix}/{destination_path}/"
        source_objects = _list_objects(source_prefix, root, runtime)
        source_prefixes.append(
            {
                "source": relative_path,
                "destination": destination_path,
                "source_prefix": source_prefix,
                "destination_prefix": destination_prefix,
                "object_count": str(len(source_objects)),
                "total_size": str(sum(int(item.get("Size") or 0) for item in source_objects)),
            }
        )
        if not source_objects:
            continue
        destination_prefixes.add(destination_prefix)
        for source in source_objects:
            source_key = str(source.get("Key") or "")
            suffix = source_key.removeprefix(source_prefix)
            destination_key = f"{destination_prefix}{suffix}"
            existing = planned_by_dest_key.get(destination_key)
            if existing and not _same_object(existing["source"], source):
                raise RuntimeError(f"planned destination collision: {destination_key}")
            planned_by_dest_key[destination_key] = {
                "source": source,
                "source_key": source_key,
                "destination_key": destination_key,
            }
    return {
        "source_prefixes": source_prefixes,
        "destination_prefixes": sorted(destination_prefixes),
        "planned_by_dest_key": planned_by_dest_key,
    }


def _destination_objects(
    destination_prefixes: list[str],
    root: _S3Root,
    runtime: _Runtime,
) -> dict[str, dict[str, Any]]:
    objects: dict[str, dict[str, Any]] = {}
    for prefix in destination_prefixes:
        for item in _list_objects(prefix, root, runtime):
            key = str(item.get("Key") or "")
            if key:
                objects[key] = item
    return objects


def _prepare_destination_conflicts(
    planned_by_dest_key: dict[str, dict[str, Any]],
    destination_objects: dict[str, dict[str, Any]],
    *,
    root: _S3Root,
    runtime: _Runtime,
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
            _copy_object(destination_key, backup_key, root=root, runtime=runtime)
            _verify_key_matches(existing, backup_key, root, runtime)
            report["backups"][-1]["status"] = "backed_up"
        copy_repairs.append(item)
    return copy_repairs


def _mismatched_after_sync(
    planned_by_dest_key: dict[str, dict[str, Any]],
    destination_prefixes: list[str],
    *,
    root: _S3Root,
    runtime: _Runtime,
) -> list[dict[str, Any]]:
    repairs: list[dict[str, Any]] = []
    destination_objects = _destination_objects(destination_prefixes, root, runtime)
    for destination_key, item in planned_by_dest_key.items():
        destination = destination_objects.get(destination_key)
        if destination is None or not _same_size(item["source"], destination):
            repairs.append(item)
    return repairs


def _verify_all_destinations(
    planned_by_dest_key: dict[str, dict[str, Any]],
    destination_prefixes: list[str],
    *,
    root: _S3Root,
    runtime: _Runtime,
) -> None:
    mismatched = _mismatched_after_sync(
        planned_by_dest_key,
        destination_prefixes,
        root=root,
        runtime=runtime,
    )
    if mismatched:
        sample = [item["destination_key"] for item in mismatched[:5]]
        raise RuntimeError(
            f"destination verification failed for {len(mismatched)} keys: {sample}"
        )


def _verify_key_matches(
    source: dict[str, Any],
    destination_key: str,
    root: _S3Root,
    runtime: _Runtime,
) -> None:
    destination = _head_object(destination_key, root, runtime)
    if not _same_object(source, destination):
        raise RuntimeError(f"copy verification failed for {destination_key}")


def _source_delete_keys(
    source_prefixes: list[dict[str, str]],
    root: _S3Root,
    runtime: _Runtime,
) -> list[str]:
    keys: list[str] = []
    for source in source_prefixes:
        keys.extend(
            str(item.get("Key") or "")
            for item in _list_objects(source["source_prefix"], root, runtime)
            if item.get("Key")
        )
    return keys


def _sync_prefix(source_uri: str, destination_uri: str, runtime: _Runtime) -> None:
    _run_aws(
        runtime,
        "s3",
        "sync",
        source_uri,
        destination_uri,
        "--only-show-errors",
    )


def _copy_object(
    source_key: str,
    destination_key: str,
    *,
    root: _S3Root,
    runtime: _Runtime,
) -> None:
    _run_aws_json(
        runtime,
        "s3api",
        "copy-object",
        "--bucket",
        root.bucket,
        "--key",
        destination_key,
        "--copy-source",
        quote(f"{root.bucket}/{source_key}", safe="/"),
    )


def _delete_keys(keys: list[str], *, root: _S3Root, runtime: _Runtime) -> int:
    deleted = 0
    for index in range(0, len(keys), 100):
        batch = keys[index : index + 100]
        payload = {"Objects": [{"Key": key} for key in batch], "Quiet": True}
        result = _run_aws_json(
            runtime,
            "s3api",
            "delete-objects",
            "--bucket",
            root.bucket,
            "--delete",
            json.dumps(payload),
        )
        errors = result.get("Errors") or []
        if errors:
            raise RuntimeError(f"delete-objects reported errors: {errors[:3]}")
        deleted += len(batch)
    return deleted


def _list_objects(prefix: str, root: _S3Root, runtime: _Runtime) -> list[dict[str, Any]]:
    objects: list[dict[str, Any]] = []
    token: str | None = None
    while True:
        args = [
            "s3api",
            "list-objects-v2",
            "--bucket",
            root.bucket,
            "--prefix",
            prefix,
        ]
        if token:
            args.extend(["--continuation-token", token])
        payload = _run_aws_json(runtime, *args)
        objects.extend(item for item in payload.get("Contents", []) if isinstance(item, dict))
        if not payload.get("IsTruncated"):
            return objects
        token = payload.get("NextContinuationToken")
        if not token:
            return objects


def _head_object(key: str, root: _S3Root, runtime: _Runtime) -> dict[str, Any]:
    return _run_aws_json(
        runtime,
        "s3api",
        "head-object",
        "--bucket",
        root.bucket,
        "--key",
        key,
    )


def _run_aws_json(runtime: _Runtime, *args: str) -> dict[str, Any]:
    proc = _run_aws(runtime, *args)
    payload = json.loads(proc.stdout or "{}")
    if not isinstance(payload, dict):
        raise RuntimeError("AWS CLI JSON output was not an object")
    return payload


def _run_aws(runtime: _Runtime, *args: str) -> subprocess.CompletedProcess[str]:
    command = [runtime.aws]
    if runtime.endpoint_url:
        command.extend(["--endpoint-url", runtime.endpoint_url])
    command.extend(["--cli-connect-timeout", "60", "--cli-read-timeout", "300"])
    command.extend(args)
    proc = subprocess.run(command, check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        message = proc.stderr.strip() or proc.stdout.strip() or "unknown aws cli failure"
        raise RuntimeError(f"aws {' '.join(args[:2])} failed: {message}")
    return proc


def _same_object(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return _same_size(left, right) and _clean_etag(left.get("ETag")) == _clean_etag(
        right.get("ETag")
    )


def _same_size(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return int(left.get("Size") or left.get("ContentLength") or 0) == int(
        right.get("Size") or right.get("ContentLength") or 0
    )


def _clean_etag(value: Any) -> str:
    return str(value or "").strip('"')


def _parse_s3_root(uri: str) -> _S3Root:
    if not uri.startswith("s3://"):
        raise ValueError(f"root_uri must be an S3 URI: {uri}")
    bucket_and_prefix = uri.removeprefix("s3://")
    bucket, _, prefix = bucket_and_prefix.partition("/")
    if not bucket:
        raise ValueError(f"root_uri is missing bucket: {uri}")
    return _S3Root(bucket=bucket, prefix=prefix.strip("/"))


def _backup_prefix(root: _S3Root, configured: str, timestamp: str) -> str:
    if configured:
        return configured.strip("/")
    stamp = timestamp.replace("-", "").replace(":", "").replace("+00:00", "Z")
    return (
        f"{root.prefix.rsplit('/', 1)[0]}/_correction_backups/"
        f"sorted-media-tag-mismatches-{stamp}"
    )


def _runtime(request: SortedMismatchCorrectionRequest) -> _Runtime:
    return _Runtime(
        aws=request.aws_cli or os.environ.get("MAP_AWS_CLI") or "aws",
        endpoint_url=request.endpoint_url or os.environ.get("S3_ENDPOINT_URL") or None,
    )


def _deleted_count(report: dict[str, Any], action: str) -> int:
    return sum(
        int(item.get("count") or 0)
        for item in report.get("deletions", [])
        if item.get("action") == action
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


__all__ = [
    "DEFAULT_SORTED_MISMATCH_APPLY_REPORT_PATH",
    "DEFAULT_SORTED_MISMATCH_CSV_PATH",
    "DEFAULT_SORTED_MISMATCH_ROOT_URI",
    "SortedMismatchCorrectionRequest",
    "apply_sorted_mismatch_corrections",
]
