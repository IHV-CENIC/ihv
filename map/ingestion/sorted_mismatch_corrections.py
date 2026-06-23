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
        planned_copy_operations: list[dict[str, Any]] = plan["copy_operations"]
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
            copy_items = _unique_copy_items([*copy_repairs, *planned_copy_operations])
            for item in copy_items:
                if item["source_key"] != item["destination_key"]:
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
            source_delete_keys = list(plan["source_delete_keys"])
            deleted_sources = _delete_keys(source_delete_keys, root=root, runtime=runtime)
            report["deletions"].append(
                {"action": "delete_source_objects", "count": deleted_sources}
            )
            kept_source_keys = set(plan["kept_source_keys"])
            remaining_sources = {
                item["source"]: len(_list_objects(item["source_prefix"], root, runtime))
                for item in plan["source_prefixes"]
            }
            unexpected_remaining = {
                item["source"]: [
                    str(source.get("Key") or "")
                    for source in _list_objects(item["source_prefix"], root, runtime)
                    if str(source.get("Key") or "") not in kept_source_keys
                ]
                for item in plan["source_prefixes"]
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
                item["source"]: int(item["object_count"])
                for item in plan["source_prefixes"]
            }

        report["status"] = "success"
        report["summary"] = {
            "approved_rows": len(rows),
            "planned_destination_objects": len(planned_by_dest_key),
            "planned_object_copies": len(planned_copy_operations),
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
    copy_operations: list[dict[str, Any]] = []
    source_delete_keys: set[str] = set()
    kept_source_keys: set[str] = set()
    for row in rows:
        relative_path = str(row.get("relative_set_path") or "").strip("/")
        path_block = str(row.get("path_block") or "").strip()
        suggested_block = str(row.get("gps_suggested_block") or "").strip()
        category = str(row.get("finding_category") or "").strip()
        if category == "split_candidate":
            _add_split_candidate_plan(
                row,
                root=root,
                runtime=runtime,
                source_prefixes=source_prefixes,
                destination_prefixes=destination_prefixes,
                planned_by_dest_key=planned_by_dest_key,
                copy_operations=copy_operations,
                source_delete_keys=source_delete_keys,
                kept_source_keys=kept_source_keys,
            )
            continue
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
                "operation": "prefix_sync",
                "object_count": str(len(source_objects)),
                "total_size": str(sum(int(item.get("Size") or 0) for item in source_objects)),
            }
        )
        source_delete_keys.update(str(item.get("Key") or "") for item in source_objects)
        if not source_objects:
            continue
        destination_prefixes.add(destination_prefix)
        for source in source_objects:
            source_key = str(source.get("Key") or "")
            suffix = source_key.removeprefix(source_prefix)
            destination_key = f"{destination_prefix}{suffix}"
            _add_planned_destination(
                planned_by_dest_key,
                source=source,
                source_key=source_key,
                destination_key=destination_key,
            )
    return {
        "copy_operations": copy_operations,
        "source_prefixes": source_prefixes,
        "destination_prefixes": sorted(destination_prefixes),
        "kept_source_keys": sorted(key for key in kept_source_keys if key),
        "planned_by_dest_key": planned_by_dest_key,
        "source_delete_keys": sorted(key for key in source_delete_keys if key),
    }


def _add_split_candidate_plan(
    row: dict[str, str],
    *,
    root: _S3Root,
    runtime: _Runtime,
    source_prefixes: list[dict[str, str]],
    destination_prefixes: set[str],
    planned_by_dest_key: dict[str, dict[str, Any]],
    copy_operations: list[dict[str, Any]],
    source_delete_keys: set[str],
    kept_source_keys: set[str],
) -> None:
    relative_path = str(row.get("relative_set_path") or "").strip("/")
    path_block = str(row.get("path_block") or "").strip()
    parts = relative_path.split("/", 1)
    if len(parts) != 2 or not path_block or parts[0] != path_block:
        raise ValueError(f"relative path does not start with path_block: {relative_path}")
    split_plan = _split_plan_from_row(row)
    if split_plan.get("relative_set_path") != relative_path:
        raise ValueError(f"split plan path mismatch for {relative_path}")
    source_prefix = f"{root.prefix}/{relative_path}/"
    source_objects = _list_objects(source_prefix, root, runtime)
    source_by_key = {
        str(item.get("Key") or ""): item
        for item in source_objects
        if str(item.get("Key") or "")
    }
    keep_for_source: set[str] = set()
    planned_source_keys: set[str] = set()
    planned_destinations = 0
    for block_plan in _split_block_plans(split_plan):
        block_id = str(block_plan.get("block_id") or "").strip()
        if not block_id:
            raise ValueError(f"split plan block is missing for {relative_path}")
        destination_path = f"{block_id}/{parts[1]}"
        destination_prefix = f"{root.prefix}/{destination_path}/"
        destination_prefixes.add(destination_prefix)
        for source_relative_path in _split_source_paths(block_plan):
            source_key = _source_key_for_relative_path(
                source_relative_path,
                relative_path=relative_path,
                root=root,
            )
            source = source_by_key.get(source_key)
            if source is None:
                raise ValueError(f"split source object is missing: {source_relative_path}")
            suffix = source_relative_path.removeprefix(f"{relative_path}/")
            destination_key = f"{destination_prefix}{suffix}"
            item = _add_planned_destination(
                planned_by_dest_key,
                source=source,
                source_key=source_key,
                destination_key=destination_key,
            )
            planned_destinations += 1
            planned_source_keys.add(source_key)
            if destination_key == source_key:
                keep_for_source.add(source_key)
            else:
                copy_operations.append(item)
    if not planned_source_keys:
        raise ValueError(f"split plan has no source objects: {relative_path}")
    planned_delete_keys = planned_source_keys - keep_for_source
    source_delete_keys.update(planned_delete_keys)
    kept_source_keys.update(keep_for_source)
    source_prefixes.append(
        {
            "source": relative_path,
            "destination": ",".join(
                str(plan.get("block_id") or "").strip()
                for plan in _split_block_plans(split_plan)
                if str(plan.get("block_id") or "").strip()
            ),
            "source_prefix": source_prefix,
            "destination_prefix": "",
            "operation": "object_split",
            "object_count": str(len(source_objects)),
            "planned_destination_count": str(planned_destinations),
            "planned_delete_count": str(len(planned_delete_keys)),
            "total_size": str(sum(int(item.get("Size") or 0) for item in source_objects)),
        }
    )


def _split_plan_from_row(row: dict[str, str]) -> dict[str, Any]:
    try:
        payload = json.loads(str(row.get("split_candidate_plan_json") or "{}"))
    except json.JSONDecodeError as exc:
        raise ValueError("split_candidate_plan_json is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("split_candidate_plan_json must be a JSON object")
    if payload.get("action") != "split_block":
        raise ValueError("split_candidate_plan_json is not a split_block plan")
    if payload.get("status") != "ready":
        raise ValueError(
            "split_candidate_plan_json is not ready: "
            f"{payload.get('status') or 'unknown'}"
        )
    return payload


def _split_block_plans(split_plan: dict[str, Any]) -> list[dict[str, Any]]:
    blocks = split_plan.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise ValueError("split_candidate_plan_json has no block plans")
    return [block for block in blocks if isinstance(block, dict)]


def _split_source_paths(block_plan: dict[str, Any]) -> list[str]:
    paths: set[str] = set()
    for key in ("media_relative_paths", "sidecar_relative_paths"):
        values = block_plan.get(key)
        if isinstance(values, list):
            paths.update(str(value).strip("/") for value in values if str(value).strip())
    return sorted(paths)


def _source_key_for_relative_path(
    source_relative_path: str,
    *,
    relative_path: str,
    root: _S3Root,
) -> str:
    source_relative_path = source_relative_path.strip("/")
    if not source_relative_path.startswith(f"{relative_path}/"):
        raise ValueError(
            "split source object is outside the reviewed set: "
            f"{source_relative_path}"
        )
    return f"{root.prefix}/{source_relative_path}"


def _add_planned_destination(
    planned_by_dest_key: dict[str, dict[str, Any]],
    *,
    source: dict[str, Any],
    source_key: str,
    destination_key: str,
) -> dict[str, Any]:
    existing = planned_by_dest_key.get(destination_key)
    if existing and not _same_object(existing["source"], source):
        raise RuntimeError(f"planned destination collision: {destination_key}")
    item = {
        "source": source,
        "source_key": source_key,
        "destination_key": destination_key,
    }
    planned_by_dest_key[destination_key] = item
    return item


def _unique_copy_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    for item in items:
        key = str(item.get("destination_key") or "")
        if key:
            unique[key] = item
    return list(unique.values())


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
