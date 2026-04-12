"""Runtime and bootstrap helpers for the unsorted-media sorter."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ihv_sorter import reporting as REPORTING
from ihv_sorter.models import ExiftoolRuntime, S3Context, SorterInputContext, SorterOutputPaths


def repo_root_from_script() -> Path:
    return Path(__file__).resolve().parents[2]


def default_unsorted_root(repo_root: Path) -> Path:
    candidates = [
        Path.home() / "mnt" / "ihv-cenic" / "IHV_UPLOAD" / "_unsorted",
        repo_root / "splat" / "s3-mount" / "ihv-cenic" / "IHV_UPLOAD" / "_unsorted",
        repo_root / "splat" / "s3-mount" / "ordingj-bucket" / "IHV_UPLOAD" / "_unsorted",
        repo_root / "splat" / "s3-mount" / "bucket" / "IHV_UPLOAD" / "_unsorted",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


def current_report_date() -> str:
    pacific = ZoneInfo("America/Los_Angeles")
    return dt.datetime.now(pacific).date().isoformat()


def disambiguate_output_path(output_path: Path) -> Path:
    if not output_path.exists():
        return output_path

    suffix = output_path.suffix
    stem = output_path.stem
    parent = output_path.parent
    counter = 2
    while True:
        candidate = parent / f"{stem} {counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def iso_utc_from_mtime(mtime_seconds: float) -> str:
    return dt.datetime.fromtimestamp(mtime_seconds, tz=dt.timezone.utc).isoformat()


def parse_s3_uri(uri: str) -> tuple[str, str]:
    value = uri.strip()
    if not value.lower().startswith("s3://"):
        raise ValueError(f"Not an s3:// URI: {uri}")
    body = value[5:]
    if "/" in body:
        bucket, prefix = body.split("/", 1)
    else:
        bucket, prefix = body, ""
    bucket = bucket.strip()
    prefix = prefix.strip("/")
    if not bucket:
        raise ValueError(f"Missing bucket in S3 URI: {uri}")
    return bucket, prefix


def aws_cli_base_cmd(endpoint_url: str | None) -> list[str]:
    cmd = ["aws"]
    if endpoint_url:
        cmd.extend(["--endpoint-url", endpoint_url])
    return cmd


def aws_cli_json(cmd: list[str]) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        raise RuntimeError(f"Failed to execute AWS CLI: {exc}") from exc
    if proc.returncode != 0:
        msg = proc.stderr.strip() or proc.stdout.strip() or "unknown aws cli failure"
        raise RuntimeError(msg)

    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Failed to decode AWS CLI JSON output: {exc}") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("AWS CLI JSON output was not an object")
    return payload


def list_s3_objects(
    bucket: str,
    prefix: str,
    endpoint_url: str | None,
) -> list[dict[str, Any]]:
    objects: list[dict[str, Any]] = []
    continuation_token: str | None = None

    while True:
        cmd = [
            *aws_cli_base_cmd(endpoint_url),
            "s3api",
            "list-objects-v2",
            "--bucket",
            bucket,
        ]
        if prefix:
            cmd.extend(["--prefix", prefix])
        if continuation_token:
            cmd.extend(["--continuation-token", continuation_token])

        payload = aws_cli_json(cmd)
        contents = payload.get("Contents")
        if isinstance(contents, list):
            for item in contents:
                if isinstance(item, dict):
                    objects.append(item)

        if not payload.get("IsTruncated"):
            break
        continuation_token = payload.get("NextContinuationToken")
        if not continuation_token:
            break

    return objects


def write_progress_update(
    progress_path: Path,
    *,
    status: str,
    phase: str,
    unsorted_root: Path,
    run_date: str,
    processed_sets: int,
    total_sets: int | None,
    source: dict[str, Any],
    report_text_path: Path,
    json_report_path: Path,
    current_set: str | None = None,
    current_file: str | None = None,
    message: str | None = None,
) -> None:
    payload: dict[str, Any] = {
        "status": status,
        "phase": phase,
        "heartbeat_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "run_date": run_date,
        "unsorted_root": str(unsorted_root),
        "processed_sets": processed_sets,
        "total_sets": total_sets,
        "report_text_path": str(report_text_path),
        "json_report_path": str(json_report_path),
        "source": source,
    }
    if current_set is not None:
        payload["current_set"] = current_set
    if current_file is not None:
        payload["current_file"] = current_file
    if message is not None:
        payload["message"] = message

    REPORTING.write_json_report(progress_path, payload)

    total_sets_text = str(total_sets) if total_sets is not None else "?"
    parts = [
        "HEARTBEAT",
        f"status={status}",
        f"phase={phase}",
        f"processed={processed_sets}/{total_sets_text}",
    ]
    if current_set:
        parts.append(f"set={current_set}")
    if current_file:
        parts.append(f"file={current_file}")
    if message:
        parts.append(f"message={message}")
    print(" ".join(parts), flush=True)


def parse_args() -> argparse.Namespace:
    repo_root = repo_root_from_script()
    default_root = default_unsorted_root(repo_root)
    today = current_report_date()

    parser = argparse.ArgumentParser(description="Sort unsorted IHV media sets by GIS block")
    default_root_text = str(default_root)
    parser.add_argument(
        "--unsorted-root",
        type=str,
        default=default_root_text,
        help="Path to IHV_UPLOAD/_unsorted root, or s3://<bucket>/<prefix>",
    )
    parser.add_argument(
        "--kml-dir",
        type=Path,
        default=repo_root / "GIS" / "BLOCKS",
        help="Directory containing block KML files",
    )
    parser.add_argument(
        "--date",
        default=today,
        help="Date string for report filename (default: today)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output report path (default: <IHV_UPLOAD>/SORTED <date>.txt)",
    )
    parser.add_argument(
        "--json-output",
        type=Path,
        default=None,
        help=(
            "Output JSON report path "
            "(default: unsorted_media_report.json beside the text report)"
        ),
    )
    parser.add_argument(
        "--progress-json-output",
        type=Path,
        default=None,
        help=(
            "Output progress JSON path "
            "(default: unsorted_media_progress.json beside the text report)"
        ),
    )
    parser.add_argument(
        "--previous-json",
        type=Path,
        default=None,
        help=(
            "Previous JSON report to diff against "
            "(default: reuse --json-output when it already exists)"
        ),
    )
    parser.add_argument(
        "--max-files-per-set",
        type=int,
        default=0,
        help="If >0, analyze at most this many files per set",
    )
    parser.add_argument(
        "--max-sets",
        type=int,
        default=0,
        help="If >0, analyze at most this many discovered sets",
    )
    parser.add_argument(
        "--max-folders",
        type=int,
        default=0,
        help="Backward-compatible alias for --max-sets",
    )
    parser.add_argument(
        "--sample-density",
        type=int,
        default=10,
        help="For ExifTool streams, keep every Nth GPS point (default: 10)",
    )
    parser.add_argument(
        "--max-points-per-file",
        type=int,
        default=500,
        help="Maximum sampled GPS points per file (default: 500)",
    )
    parser.add_argument(
        "--folder-density",
        type=int,
        default=10,
        help="Number of evenly spaced files to sample per folder-set (default: 10)",
    )
    parser.add_argument(
        "--force-sidecar-and-metadata",
        action="store_true",
        help=(
            "When folder sidecar GPS exists, also run per-file metadata extraction "
            "for sampled files"
        ),
    )
    parser.add_argument(
        "--source",
        action="append",
        default=[],
        help="Source(s) to include (repeatable): i360, m3m, mini",
    )
    parser.add_argument(
        "--no-exiftool",
        action="store_true",
        help="Disable embedded metadata extraction from media files",
    )
    parser.add_argument(
        "--exiftool",
        default=None,
        help=(
            "Path to exiftool binary "
            "(default: resolve from PATH, then /opt/homebrew/bin/exiftool)"
        ),
    )
    parser.add_argument(
        "--s3-endpoint-url",
        default=None,
        help="Optional S3 endpoint URL override for s3:// mode (default: S3_ENDPOINT_URL env)",
    )
    return parser.parse_args()


def resolve_sorter_input_context(
    unsorted_root_raw: str,
    *,
    s3_endpoint_url: str | None,
) -> SorterInputContext:
    raw_value = unsorted_root_raw.strip()
    s3_mode = raw_value.lower().startswith("s3://")
    if not s3_mode:
        return SorterInputContext(
            unsorted_root=Path(raw_value).expanduser().resolve(),
            s3_mode=False,
            s3ctx=None,
            temp_dir_ctx=None,
        )

    bucket, prefix = parse_s3_uri(raw_value)
    endpoint_url = s3_endpoint_url or os.environ.get("S3_ENDPOINT_URL")
    objects = list_s3_objects(bucket, prefix, endpoint_url)
    keys = [str(obj.get("Key") or "") for obj in objects if str(obj.get("Key") or "")]
    temp_dir_ctx = tempfile.TemporaryDirectory(prefix="ihv-sort-s3-")
    virtual_root = Path("/__s3__") / bucket / (prefix or "")
    s3ctx = S3Context(
        bucket=bucket,
        prefix=prefix,
        endpoint_url=endpoint_url,
        virtual_root=virtual_root,
        temp_root=Path(temp_dir_ctx.name),
        keys=keys,
        key_set=set(keys),
        object_map={key: dict(obj) for key, obj in zip(keys, objects, strict=False)},
    )
    return SorterInputContext(
        unsorted_root=virtual_root,
        s3_mode=True,
        s3ctx=s3ctx,
        temp_dir_ctx=temp_dir_ctx,
    )


def validate_sorter_paths(
    *,
    unsorted_root: Path,
    kml_dir: Path,
    s3_mode: bool,
) -> None:
    if not s3_mode and not unsorted_root.is_dir():
        raise SystemExit(f"Unsorted root not found: {unsorted_root}")
    if not kml_dir.is_dir():
        raise SystemExit(f"KML dir not found: {kml_dir}")


def shutil_which(cmd: str) -> str | None:
    for path_dir in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(path_dir) / cmd
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def resolve_exiftool_runtime(
    exiftool_arg: str | None,
    *,
    disable_exiftool: bool,
) -> ExiftoolRuntime:
    exiftool_path = exiftool_arg or shutil_which("exiftool")
    if exiftool_path is None:
        fallback = Path("/opt/homebrew/bin/exiftool")
        if fallback.is_file() and os.access(fallback, os.X_OK):
            exiftool_path = str(fallback)

    use_exiftool = (not disable_exiftool) and (exiftool_path is not None)
    if disable_exiftool:
        print(
            (
                "INFO: embedded metadata disabled via --no-exiftool; "
                "using sidecar metadata only"
            ),
            file=sys.stderr,
        )
    elif exiftool_path is None:
        print(
            "WARN: exiftool not available in PATH; using sidecar metadata only",
            file=sys.stderr,
        )

    return ExiftoolRuntime(path=exiftool_path, enabled=use_exiftool)


def resolve_output_paths(
    args: argparse.Namespace,
    *,
    unsorted_root: Path,
    s3_mode: bool,
) -> SorterOutputPaths:
    if args.output is not None:
        output_path = args.output
    elif s3_mode:
        output_path = Path.cwd() / f"SORTED_{args.date}.txt"
    else:
        output_path = unsorted_root / f"SORTED_{args.date}.txt"

    if args.output is None:
        output_path = disambiguate_output_path(output_path)

    if args.json_output is not None:
        json_output_path = args.json_output
    elif s3_mode:
        json_output_path = Path.cwd() / "unsorted_media_report.json"
    else:
        json_output_path = unsorted_root / "unsorted_media_report.json"

    if args.progress_json_output is not None:
        progress_output_path = args.progress_json_output
    elif s3_mode:
        progress_output_path = Path.cwd() / "unsorted_media_progress.json"
    else:
        progress_output_path = output_path.parent / "unsorted_media_progress.json"

    previous_json_path = args.previous_json
    if previous_json_path is None and json_output_path.exists():
        previous_json_path = json_output_path

    return SorterOutputPaths(
        report_text_path=output_path,
        json_report_path=json_output_path,
        progress_report_path=progress_output_path,
        previous_json_path=previous_json_path,
    )


def build_source_payload(
    unsorted_root: Path,
    s3ctx: S3Context | None,
) -> dict[str, Any]:
    if s3ctx is not None:
        return {
            "mode": "s3",
            "bucket": s3ctx.bucket,
            "prefix": s3ctx.prefix,
            "endpoint_url": s3ctx.endpoint_url,
        }
    return {
        "mode": "filesystem",
        "path": str(unsorted_root),
    }


def resolve_sorter_sources(source_args: list[str]) -> set[str]:
    include_sources = {source.strip().lower() for source in source_args if source.strip()}
    return include_sources or {"i360", "m3m", "mini"}


__all__ = [
    "aws_cli_base_cmd",
    "aws_cli_json",
    "build_source_payload",
    "current_report_date",
    "default_unsorted_root",
    "disambiguate_output_path",
    "iso_utc_from_mtime",
    "list_s3_objects",
    "parse_args",
    "parse_s3_uri",
    "repo_root_from_script",
    "resolve_exiftool_runtime",
    "resolve_output_paths",
    "resolve_sorter_input_context",
    "resolve_sorter_sources",
    "shutil_which",
    "validate_sorter_paths",
    "write_progress_update",
]
