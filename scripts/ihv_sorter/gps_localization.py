"""GPS S3 localization and download helpers for the sorter."""

from __future__ import annotations

import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from ihv_sorter.gps_parsing import parse_csv_points, parse_gpx_points, parse_srt_points
from ihv_sorter.models import S3Context

S3_DOWNLOAD_ATTEMPTS = 3
S3_DOWNLOAD_RETRY_DELAYS_SECONDS = (1.0, 2.0)


def rel_posix_from_virtual(path: Path, virtual_root: Path) -> str:
    return path.relative_to(virtual_root).as_posix()


def s3_key_from_rel(prefix: str, rel_posix: str) -> str:
    rel = rel_posix.strip("/")
    if prefix:
        return f"{prefix.rstrip('/')}/{rel}" if rel else prefix.rstrip("/")
    return rel


def _aws_cli_base_cmd(endpoint_url: str | None) -> list[str]:
    cmd = ["aws"]
    if endpoint_url:
        cmd.extend(["--endpoint-url", endpoint_url])
    return cmd


def s3_download_rel(s3ctx: S3Context, rel_posix: str) -> Path:
    rel = rel_posix.strip("/")
    local_path = s3ctx.temp_root / rel
    if local_path.exists():
        return local_path

    key = s3_key_from_rel(s3ctx.prefix, rel)
    source = f"s3://{s3ctx.bucket}/{key}"
    cmd = [
        *_aws_cli_base_cmd(s3ctx.endpoint_url),
        "s3",
        "cp",
        "--no-progress",
        source,
        str(local_path),
    ]

    for attempt in range(1, S3_DOWNLOAD_ATTEMPTS + 1):
        local_path.parent.mkdir(parents=True, exist_ok=True)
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
            raise RuntimeError(f"Failed to execute AWS CLI copy: {exc}") from exc
        if proc.returncode == 0:
            return local_path

        msg = proc.stderr.strip() or proc.stdout.strip() or "unknown aws cp failure"
        cleanup_local_temp_path(s3ctx.temp_root, local_path)
        if attempt == S3_DOWNLOAD_ATTEMPTS:
            raise RuntimeError(
                f"Failed to download {source} after {S3_DOWNLOAD_ATTEMPTS} attempts: {msg}"
            )
        time.sleep(S3_DOWNLOAD_RETRY_DELAYS_SECONDS[attempt - 1])

    raise RuntimeError(f"Failed to download {source}: retry loop exited unexpectedly")


def cleanup_local_temp_path(temp_root: Path, target_path: Path) -> None:
    if target_path.exists():
        target_path.unlink()

    current = target_path.parent
    while current != temp_root and current.exists():
        try:
            current.rmdir()
        except OSError:
            break
        current = current.parent


@contextmanager
def ensure_s3_media_local(s3ctx: S3Context, virtual_media_file: Path) -> Iterator[Path]:
    rel = rel_posix_from_virtual(virtual_media_file, s3ctx.virtual_root)
    local_media = s3_download_rel(s3ctx, rel)
    downloaded_paths = [local_media]

    stem = virtual_media_file.stem
    parent_rel = str(Path(rel).parent)
    for ext in (".gpx", ".csv"):
        sidecar_rel = (Path(parent_rel) / f"{stem}{ext}").as_posix()
        if s3_key_from_rel(s3ctx.prefix, sidecar_rel) in s3ctx.key_set:
            downloaded_paths.append(s3_download_rel(s3ctx, sidecar_rel))

    try:
        yield local_media
    finally:
        for local_path in sorted(
            set(downloaded_paths),
            key=lambda path: len(path.parts),
            reverse=True,
        ):
            cleanup_local_temp_path(s3ctx.temp_root, local_path)


def parse_folder_sidecar_points_s3(
    s3ctx: S3Context,
    virtual_folder: Path,
) -> list[tuple[float, float]]:
    folder_rel = rel_posix_from_virtual(virtual_folder, s3ctx.virtual_root).strip("/")
    folder_prefix = f"{folder_rel}/" if folder_rel else ""

    candidates: list[str] = []
    for key in s3ctx.keys:
        if s3ctx.prefix and key.startswith(f"{s3ctx.prefix}/"):
            rel = key[len(s3ctx.prefix) + 1:]
        else:
            rel = key
        if folder_prefix and not rel.startswith(folder_prefix):
            continue
        tail = rel[len(folder_prefix):] if folder_prefix else rel
        if "/" in tail:
            continue
        if Path(tail).suffix.lower() in {".csv", ".gpx", ".srt"}:
            candidates.append(rel)

    candidates.sort(
        key=lambda rel: (
            0
            if any(
                keyword in Path(rel).name.lower()
                for keyword in ("geo", "gps", "flight", "track")
            )
            else 1,
            Path(rel).name.lower(),
        )
    )

    for rel in candidates:
        local_path = s3_download_rel(s3ctx, rel)
        try:
            suffix = local_path.suffix.lower()
            if suffix == ".csv":
                points = parse_csv_points(local_path)
            elif suffix == ".gpx":
                points = parse_gpx_points(local_path)
            else:
                points = parse_srt_points(local_path)
            if points:
                return points
        finally:
            cleanup_local_temp_path(s3ctx.temp_root, local_path)
    return []


__all__ = [
    "S3_DOWNLOAD_ATTEMPTS",
    "S3_DOWNLOAD_RETRY_DELAYS_SECONDS",
    "cleanup_local_temp_path",
    "ensure_s3_media_local",
    "parse_folder_sidecar_points_s3",
    "rel_posix_from_virtual",
    "s3_download_rel",
    "s3_key_from_rel",
]
