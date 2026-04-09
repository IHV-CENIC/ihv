#!/usr/bin/env python3
"""Assign unsorted media to IHV blocks using GPS metadata and KML polygons.

Set semantics:
- I360: each video file is its own set.
- M3M and MINI: each immediate subfolder is a set; each image/video in that set is assigned.
- Other sources: each media-containing folder is treated as a set.

Outputs a report named `SORTED <date>.txt` by default.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator
from zoneinfo import ZoneInfo

IMAGE_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".dng",
    ".tif",
    ".tiff",
}

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".insv", ".avi", ".mkv"}
MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS


@dataclass
class FileAssignment:
    file_name: str
    dominant_block: str
    point_count: int
    block_counts: Counter[str]
    point_blocks: list[str]
    inferred_from: str = ""


@dataclass
class MediaSet:
    source: str
    mode: str
    set_path: Path
    media_files: list[Path]


@dataclass
class SetDateInfo:
    created_date: str
    metadata_date: str | None
    metadata_source: str | None
    metadata_file: str | None
    filename_date: str | None
    filename_source: str | None
    filename_file: str | None
    discrepancy_note: str | None


@dataclass
class S3Context:
    bucket: str
    prefix: str
    endpoint_url: str | None
    virtual_root: Path
    temp_root: Path
    keys: list[str]
    key_set: set[str]
    object_map: dict[str, dict[str, Any]]


VID_KEY_RE = re.compile(r"^(VID_\d{8}_\d{6}_\d{2}_\d{3})", re.IGNORECASE)
DJI_DIR_RE = re.compile(r"^DJI_(\d{8})\d{4}_\d+$", re.IGNORECASE)
METADATA_DATE_TAGS = (
    "DateTimeOriginal",
    "CreateDate",
    "MediaCreateDate",
    "TrackCreateDate",
    "ContentCreateDate",
    "CreationDate",
    "FileCreateDate",
)


def canonical_i360_video_key(name: str) -> str:
    """Return canonical capture key like VID_YYYYMMDD_HHMMSS_00_NNN if present."""
    base = Path(name).stem
    match = VID_KEY_RE.match(base)
    if not match:
        return ""
    return match.group(1).upper()


def repo_root_from_script() -> Path:
    return Path(__file__).resolve().parents[1]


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


def aws_cli_json(cmd: list[str]) -> dict:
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
        raise RuntimeError(f"AWS CLI failed ({proc.returncode}): {msg}")
    try:
        return json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError("AWS CLI returned invalid JSON output") from exc


def list_s3_objects(
    bucket: str,
    prefix: str,
    endpoint_url: str | None,
) -> list[dict[str, Any]]:
    objects: list[dict[str, Any]] = []
    continuation: str | None = None
    base_cmd = aws_cli_base_cmd(endpoint_url)

    while True:
        cmd = [
            *base_cmd,
            "s3api",
            "list-objects-v2",
            "--bucket",
            bucket,
            "--prefix",
            prefix,
            "--output",
            "json",
        ]
        if continuation:
            cmd.extend(["--continuation-token", continuation])

        payload = aws_cli_json(cmd)
        for item in payload.get("Contents", []):
            key = str(item.get("Key") or "")
            if key:
                objects.append(dict(item))

        if not payload.get("IsTruncated"):
            break
        continuation = str(payload.get("NextContinuationToken") or "")
        if not continuation:
            break

    return objects


def discover_sets_from_s3(
    s3ctx: S3Context,
    max_sets: int = 0,
    include_sources: set[str] | None = None,
) -> list[MediaSet]:
    sets: list[MediaSet] = []

    rel_keys: list[str] = []
    prefix = s3ctx.prefix
    prefix_with_slash = f"{prefix}/" if prefix else ""
    for key in s3ctx.keys:
        if prefix_with_slash and key.startswith(prefix_with_slash):
            rel = key[len(prefix_with_slash):]
        else:
            rel = key
        rel = rel.strip("/")
        if rel:
            rel_keys.append(rel)

    source_dirs = sorted({rel.split("/", 1)[0] for rel in rel_keys if "/" in rel or rel})
    root_name_lower = s3ctx.virtual_root.name.lower()
    if root_name_lower in {"i360", "m3m", "mini"}:
        source_dirs = [s3ctx.virtual_root.name]

    for source_name in source_dirs:
        src_lower = source_name.lower()
        if include_sources and src_lower not in include_sources:
            continue

        src_prefix = f"{source_name}/"
        src_keys = [
            rel for rel in rel_keys if rel == source_name or rel.startswith(src_prefix)
        ]

        if src_lower == "i360":
            videos = [
                s3ctx.virtual_root / rel
                for rel in src_keys
                if Path(rel).suffix.lower() in VIDEO_EXTS
            ]
            videos.sort(
                key=lambda p: (
                    0 if p.suffix.lower() == ".insv" else 1,
                    0 if p.name.upper().startswith("VID_") else 1,
                    p.name,
                )
            )

            chosen_by_key: dict[str, Path] = {}
            passthrough: list[Path] = []
            for video in videos:
                key = canonical_i360_video_key(video.name)
                if not key:
                    passthrough.append(video)
                    continue
                existing = chosen_by_key.get(key)
                if existing is None:
                    chosen_by_key[key] = video
                    continue
                if existing.suffix.lower() != ".insv" and video.suffix.lower() == ".insv":
                    chosen_by_key[key] = video

            videos = sorted(chosen_by_key.values(), key=lambda p: p.name) + passthrough
            for video in videos:
                sets.append(
                    MediaSet(
                        source=source_name,
                        mode="i360-video-set",
                        set_path=video,
                        media_files=[video],
                    )
                )
                if max_sets > 0 and len(sets) >= max_sets:
                    return sets
            continue

        if src_lower in {"m3m", "mini"}:
            child_dirs = sorted(
                {
                    rel.split("/", 2)[1]
                    for rel in src_keys
                    if rel.count("/") >= 2 and rel.startswith(src_prefix)
                }
            )

            for child in child_dirs:
                child_prefix = f"{source_name}/{child}/"
                child_root_media = [
                    s3ctx.virtual_root / rel
                    for rel in rel_keys
                    if rel.startswith(child_prefix)
                    and rel.count("/") == 2
                    and Path(rel).suffix.lower() in MEDIA_EXTS
                ]
                if not child_root_media:
                    continue
                child_root_media.sort(key=lambda p: p.name)
                videos = [p for p in child_root_media if p.suffix.lower() in VIDEO_EXTS]
                images = [p for p in child_root_media if p.suffix.lower() in IMAGE_EXTS]

                for video in videos:
                    sets.append(
                        MediaSet(
                            source=source_name,
                            mode="i360-video-set",
                            set_path=video,
                            media_files=[video],
                        )
                    )
                    if max_sets > 0 and len(sets) >= max_sets:
                        return sets

                if images:
                    set_path = s3ctx.virtual_root / source_name / child
                    sets.append(
                        MediaSet(
                            source=source_name,
                            mode="folder-set",
                            set_path=set_path,
                            media_files=images,
                        )
                    )
                if max_sets > 0 and len(sets) >= max_sets:
                    return sets

            loose_media = [
                s3ctx.virtual_root / rel
                for rel in rel_keys
                if rel.startswith(src_prefix)
                and rel.count("/") == 1
                and Path(rel).suffix.lower() in MEDIA_EXTS
            ]
            if loose_media:
                loose_media.sort(key=lambda p: p.name)
                sets.append(
                    MediaSet(
                        source=source_name,
                        mode="folder-set",
                        set_path=s3ctx.virtual_root / source_name,
                        media_files=loose_media,
                    )
                )
                if max_sets > 0 and len(sets) >= max_sets:
                    return sets
            continue

        folders: dict[str, list[Path]] = {}
        for rel in src_keys:
            suffix = Path(rel).suffix.lower()
            if suffix not in MEDIA_EXTS:
                continue
            folder_rel = str(Path(rel).parent)
            folders.setdefault(folder_rel, []).append(s3ctx.virtual_root / rel)
        for folder_rel in sorted(folders.keys()):
            media_files = sorted(folders[folder_rel], key=lambda p: p.name)
            set_path = s3ctx.virtual_root / folder_rel
            sets.append(
                MediaSet(
                    source=source_name,
                    mode="folder-set",
                    set_path=set_path,
                    media_files=media_files,
                )
            )
            if max_sets > 0 and len(sets) >= max_sets:
                return sets

    return sets


def inventory_entry_signature(entry: dict[str, Any]) -> str:
    parts = [str(entry.get("type") or "")]
    for key in ("size", "modified", "etag"):
        value = entry.get(key)
        parts.append("" if value is None else str(value))
    return ":".join(parts)


def normalize_inventory_entry(entry: dict[str, Any]) -> dict[str, Any]:
    normalized = {
        "path": str(entry.get("path") or "").strip("/"),
        "type": str(entry.get("type") or ""),
        "size": entry.get("size"),
        "modified": entry.get("modified"),
        "etag": entry.get("etag"),
    }
    normalized["signature"] = inventory_entry_signature(normalized)
    return normalized


def build_local_inventory(unsorted_root: Path) -> dict[str, dict[str, Any]]:
    inventory: dict[str, dict[str, Any]] = {}

    for dirpath, dirnames, filenames in os.walk(unsorted_root):
        current_dir = Path(dirpath)
        if current_dir != unsorted_root:
            rel_dir = current_dir.relative_to(unsorted_root).as_posix()
        else:
            rel_dir = ""
        if rel_dir:
            dir_stat = current_dir.stat()
            inventory[rel_dir] = normalize_inventory_entry(
                {
                    "path": rel_dir,
                    "type": "directory",
                    "size": None,
                    "modified": iso_utc_from_mtime(dir_stat.st_mtime),
                    "etag": None,
                }
            )

        dirnames.sort()
        filenames.sort()
        for file_name in filenames:
            file_path = current_dir / file_name
            file_stat = file_path.stat()
            rel_file = file_path.relative_to(unsorted_root).as_posix()
            inventory[rel_file] = normalize_inventory_entry(
                {
                    "path": rel_file,
                    "type": "file",
                    "size": file_stat.st_size,
                    "modified": iso_utc_from_mtime(file_stat.st_mtime),
                    "etag": None,
                }
            )

    return inventory


def build_s3_inventory(s3ctx: S3Context) -> dict[str, dict[str, Any]]:
    inventory: dict[str, dict[str, Any]] = {}
    directories: set[str] = set()
    prefix = s3ctx.prefix
    prefix_with_slash = f"{prefix}/" if prefix else ""

    for key in s3ctx.keys:
        if prefix_with_slash and key.startswith(prefix_with_slash):
            rel = key[len(prefix_with_slash):]
        else:
            rel = key
        rel = rel.strip("/")
        if not rel:
            continue

        parts = Path(rel).parts
        for depth in range(1, len(parts)):
            directories.add(Path(*parts[:depth]).as_posix())

        obj = s3ctx.object_map.get(key, {})
        etag = str(obj.get("ETag") or "").strip('"') or None
        inventory[rel] = normalize_inventory_entry(
            {
                "path": rel,
                "type": "file",
                "size": int(obj.get("Size") or 0),
                "modified": str(obj.get("LastModified") or "") or None,
                "etag": etag,
            }
        )

    for directory in sorted(directories):
        inventory[directory] = normalize_inventory_entry(
            {
                "path": directory,
                "type": "directory",
                "size": None,
                "modified": None,
                "etag": None,
            }
        )

    return inventory


def inventory_counts(inventory: dict[str, dict[str, Any]]) -> dict[str, int]:
    directories = sum(1 for entry in inventory.values() if entry.get("type") == "directory")
    files = sum(1 for entry in inventory.values() if entry.get("type") == "file")
    return {
        "entries": len(inventory),
        "directories": directories,
        "files": files,
    }


def build_inventory_tree(inventory: dict[str, dict[str, Any]]) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {
        "": {
            "name": ".",
            "path": "",
            "type": "directory",
            "children": [],
        }
    }

    def ensure_directory(rel_path: str) -> dict[str, Any]:
        key = rel_path.strip("/")
        node = nodes.get(key)
        if node is not None:
            return node

        parent_rel = str(Path(key).parent)
        if parent_rel == ".":
            parent_rel = ""
        parent_node = ensure_directory(parent_rel)
        node = {
            "name": Path(key).name,
            "path": key,
            "type": "directory",
            "children": [],
        }
        parent_node["children"].append(node)
        nodes[key] = node
        return node

    for rel_path, entry in sorted(
        inventory.items(),
        key=lambda item: (item[0].count("/"), item[0]),
    ):
        parent_rel = str(Path(rel_path).parent)
        if parent_rel == ".":
            parent_rel = ""
        parent_node = ensure_directory(parent_rel)

        if entry.get("type") == "directory":
            ensure_directory(rel_path)
            continue

        parent_node["children"].append(
            {
                "name": Path(rel_path).name,
                "path": rel_path,
                "type": "file",
                "size": entry.get("size"),
                "modified": entry.get("modified"),
                "etag": entry.get("etag"),
            }
        )

    def sort_children(node: dict[str, Any]) -> None:
        children = node.get("children")
        if not isinstance(children, list):
            return
        children.sort(
            key=lambda child: (
                0 if child.get("type") == "directory" else 1,
                child.get("name") or "",
            )
        )
        for child in children:
            sort_children(child)

    root = nodes[""]
    sort_children(root)
    return root


def load_json_report(report_path: Path | None) -> dict[str, Any] | None:
    if report_path is None or not report_path.exists():
        return None
    with report_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise RuntimeError(f"JSON report must be an object: {report_path}")
    return payload


def diff_inventory(
    previous_inventory: dict[str, Any] | None,
    current_inventory: dict[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    previous_entries_raw = previous_inventory if isinstance(previous_inventory, dict) else {}
    previous_entries = {
        path: normalize_inventory_entry(entry)
        for path, entry in previous_entries_raw.items()
        if isinstance(path, str) and isinstance(entry, dict)
    }

    added: list[dict[str, Any]] = []
    changed: list[dict[str, Any]] = []
    deleted: list[dict[str, Any]] = []

    for path, current in sorted(current_inventory.items()):
        previous = previous_entries.get(path)
        if previous is None:
            added.append({"path": path, "type": current.get("type"), "current": current})
            continue
        if previous.get("signature") != current.get("signature"):
            changed.append(
                {
                    "path": path,
                    "type": current.get("type") or previous.get("type"),
                    "previous": previous,
                    "current": current,
                }
            )

    for path, previous in sorted(previous_entries.items()):
        if path not in current_inventory:
            deleted.append({"path": path, "type": previous.get("type"), "previous": previous})

    return {
        "added": added,
        "changed": changed,
        "deleted": deleted,
    }


def describe_inventory_change(change: dict[str, Any]) -> str:
    current_value = change.get("current")
    previous_value = change.get("previous")
    current = current_value if isinstance(current_value, dict) else {}
    previous = previous_value if isinstance(previous_value, dict) else {}
    details: list[str] = []
    for key in ("size", "modified", "etag"):
        before = previous.get(key)
        after = current.get(key)
        if before != after:
            details.append(f"{key}: {before} -> {after}")
    if not details:
        details.append("metadata changed")
    return "; ".join(details)


def write_json_report(report_path: Path, payload: dict[str, Any]) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def parse_kml_polygons(kml_dir: Path) -> dict[str, list[list[tuple[float, float]]]]:
    blocks: dict[str, list[list[tuple[float, float]]]] = {}
    for kml_file in sorted(kml_dir.glob("*.kml")):
        try:
            tree = ET.parse(kml_file)
        except ET.ParseError:
            continue

        polygons: list[list[tuple[float, float]]] = []
        for elem in tree.iter():
            if not elem.tag.lower().endswith("coordinates"):
                continue
            text = (elem.text or "").strip()
            if not text:
                continue

            points: list[tuple[float, float]] = []
            for chunk in text.replace("\n", " ").split():
                parts = chunk.split(",")
                if len(parts) < 2:
                    continue
                try:
                    lon = float(parts[0])
                    lat = float(parts[1])
                except ValueError:
                    continue
                points.append((lon, lat))

            if len(points) >= 3:
                polygons.append(points)

        if polygons:
            blocks[kml_file.stem] = polygons
    return blocks


def point_in_polygon(lon: float, lat: float, polygon: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        intersects = ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / ((yj - yi) if (yj - yi) else 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def blocks_for_point(
    lon: float,
    lat: float,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
) -> list[str]:
    hits: list[str] = []
    for block_id, polygons in block_polygons.items():
        for polygon in polygons:
            if point_in_polygon(lon, lat, polygon):
                hits.append(block_id)
                break
    return hits


def parse_gpx_points(path: Path) -> list[tuple[float, float]]:
    try:
        tree = ET.parse(path)
    except ET.ParseError:
        return []

    points: list[tuple[float, float]] = []
    for elem in tree.iter():
        tag = elem.tag.lower()
        if not (tag.endswith("trkpt") or tag.endswith("wpt") or tag.endswith("rtept")):
            continue
        lat_raw = elem.attrib.get("lat")
        lon_raw = elem.attrib.get("lon")
        if not lat_raw or not lon_raw:
            continue
        try:
            lat = float(lat_raw)
            lon = float(lon_raw)
        except ValueError:
            continue
        points.append((lon, lat))
    return points


def _norm_key(value: str) -> str:
    return value.strip().lower().replace("_", "")


def parse_csv_points(path: Path) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    try:
        with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                return []
            key_map = {_norm_key(name): name for name in reader.fieldnames if name}
            lat_field = key_map.get("latitude") or key_map.get("lat")
            lon_field = key_map.get("longitude") or key_map.get("lon")
            if not lat_field or not lon_field:
                return []

            for row in reader:
                try:
                    lat = float((row.get(lat_field) or "").strip())
                    lon = float((row.get(lon_field) or "").strip())
                except ValueError:
                    continue
                points.append((lon, lat))
    except OSError:
        return []

    return points


def parse_srt_points(path: Path) -> list[tuple[float, float]]:
    """Parse GPS points from DJI-style subtitle files when available."""
    points: list[tuple[float, float]] = []
    lat_pat = re.compile(r"lat(?:itude)?\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
    lon_pat = re.compile(r"lon(?:gitude)?\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
    pair_pat = re.compile(r"(-?\d{1,3}\.\d+)\s*[,\s]\s*(-?\d{1,3}\.\d+)")
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    for line in text.splitlines():
        lat_m = lat_pat.search(line)
        lon_m = lon_pat.search(line)
        if lat_m and lon_m:
            try:
                lat = float(lat_m.group(1))
                lon = float(lon_m.group(1))
            except ValueError:
                continue
            points.append((lon, lat))
            continue

        pair_m = pair_pat.search(line)
        if not pair_m:
            continue
        try:
            a = float(pair_m.group(1))
            b = float(pair_m.group(2))
        except ValueError:
            continue

        # Heuristic: interpret as lat,lon when ranges fit.
        if abs(a) <= 90 and abs(b) <= 180:
            lat, lon = a, b
            points.append((lon, lat))

    return points


def parse_folder_sidecar_points(folder: Path) -> list[tuple[float, float]]:
    """Find and parse sidecar GPS track files for M3M folders."""
    candidates: list[Path] = []
    for ext in ("*.csv", "*.gpx", "*.srt"):
        candidates.extend(sorted(folder.glob(ext)))

    # Prefer likely geolocation/flight files first.
    candidates.sort(
        key=lambda p: (
            0 if any(k in p.name.lower() for k in ("geo", "gps", "flight", "track")) else 1,
            p.name.lower(),
        )
    )

    for candidate in candidates:
        if candidate.suffix.lower() == ".csv":
            pts = parse_csv_points(candidate)
        elif candidate.suffix.lower() == ".gpx":
            pts = parse_gpx_points(candidate)
        else:
            pts = parse_srt_points(candidate)
        if pts:
            return pts
    return []


def rel_posix_from_virtual(path: Path, virtual_root: Path) -> str:
    return path.relative_to(virtual_root).as_posix()


def s3_key_from_rel(prefix: str, rel_posix: str) -> str:
    rel = rel_posix.strip("/")
    if prefix:
        return f"{prefix.rstrip('/')}/{rel}" if rel else prefix.rstrip("/")
    return rel


def s3_download_rel(s3ctx: S3Context, rel_posix: str) -> Path:
    rel = rel_posix.strip("/")
    local_path = s3ctx.temp_root / rel
    local_path.parent.mkdir(parents=True, exist_ok=True)
    if local_path.exists():
        return local_path

    key = s3_key_from_rel(s3ctx.prefix, rel)
    source = f"s3://{s3ctx.bucket}/{key}"
    cmd = [
        *aws_cli_base_cmd(s3ctx.endpoint_url),
        "s3",
        "cp",
        "--no-progress",
        source,
        str(local_path),
    ]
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
    if proc.returncode != 0:
        msg = proc.stderr.strip() or proc.stdout.strip() or "unknown aws cp failure"
        raise RuntimeError(f"Failed to download {source}: {msg}")
    return local_path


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
        sidecar_key = s3_key_from_rel(s3ctx.prefix, sidecar_rel)
        if sidecar_key in s3ctx.key_set:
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
        suffix = Path(tail).suffix.lower()
        if suffix in {".csv", ".gpx", ".srt"}:
            candidates.append(rel)

    candidates.sort(
        key=lambda rel: (
            0
            if any(k in Path(rel).name.lower() for k in ("geo", "gps", "flight", "track"))
            else 1,
            Path(rel).name.lower(),
        )
    )

    for rel in candidates:
        local_path = s3_download_rel(s3ctx, rel)
        try:
            suffix = local_path.suffix.lower()
            if suffix == ".csv":
                pts = parse_csv_points(local_path)
            elif suffix == ".gpx":
                pts = parse_gpx_points(local_path)
            else:
                pts = parse_srt_points(local_path)
            if pts:
                return pts
        finally:
            cleanup_local_temp_path(s3ctx.temp_root, local_path)
    return []


def extract_sidecar_points(media_file: Path) -> list[tuple[float, float]]:
    stem = media_file.stem
    parent = media_file.parent
    points: list[tuple[float, float]] = []

    for ext, parser in ((".gpx", parse_gpx_points), (".csv", parse_csv_points)):
        sidecar = parent / f"{stem}{ext}"
        if sidecar.is_file():
            points.extend(parser(sidecar))

    return points


def exiftool_points(
    exiftool_cmd: str,
    media_file: Path,
    sample_every: int,
    max_points: int,
) -> list[tuple[float, float]]:
    cmd = [
        exiftool_cmd,
        "-n",
        "-GPSLatitude",
        "-GPSLongitude",
        "-p",
        "$GPSLatitude,$GPSLongitude",
    ]
    if media_file.suffix.lower() in VIDEO_EXTS:
        cmd.insert(1, "-ee")
    cmd.append(str(media_file))

    try:
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return []

    if proc.returncode != 0:
        return []

    points: list[tuple[float, float]] = []
    for idx, raw in enumerate(proc.stdout.splitlines()):
        if sample_every > 1 and (idx % sample_every) != 0:
            continue
        line = raw.strip()
        if not line or "," not in line:
            continue

        latlon = line.split(",", 1)
        try:
            lat = float(latlon[0].strip())
            lon = float(latlon[1].strip())
        except ValueError:
            continue

        if abs(lat) < 1e-9 and abs(lon) < 1e-9:
            continue

        points.append((lon, lat))
        if max_points > 0 and len(points) >= max_points:
            break

    return points


def sample_points_at_percent_intervals(
    points: list[tuple[float, float]],
    interval_percent: int = 10,
) -> list[tuple[float, float]]:
    """Return points sampled at fixed percent checkpoints from start to end.

    With 10% intervals this returns samples near 0%, 10%, ..., 100%.
    """
    if not points:
        return []
    if len(points) == 1:
        return [points[0]]

    checkpoints = list(range(0, 101, max(1, interval_percent)))
    last_idx = len(points) - 1
    indices = {round((pct / 100.0) * last_idx) for pct in checkpoints}
    return [points[idx] for idx in sorted(indices)]


def collect_media_files(root: Path, recursive: bool = True) -> list[Path]:
    files: list[Path] = []
    if recursive:
        iterator = root.rglob("*")
    else:
        iterator = root.glob("*")

    for path in iterator:
        if path.is_file() and path.suffix.lower() in MEDIA_EXTS:
            files.append(path)

    files.sort(key=lambda p: p.name)
    return files


def collect_media_files_via_find(
    root: Path,
    recursive: bool,
) -> list[Path]:
    """Collect media files using `find` with no subprocess timeout."""
    cmd = ["find", str(root)]
    if not recursive:
        cmd.extend(["-maxdepth", "1"])
    cmd.extend(["-type", "f"])
    try:
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return []

    if proc.returncode not in (0, 1):
        return []

    files: list[Path] = []
    for raw in proc.stdout.splitlines():
        p = Path(raw.strip())
        if p.suffix.lower() in MEDIA_EXTS:
            files.append(p)
    files.sort(key=lambda p: p.name)
    return files


def percentile_indices(total: int, step_percent: int = 10) -> list[int]:
    if total <= 0:
        return []
    if total == 1:
        return [0]
    idxs = {round((pct / 100.0) * (total - 1)) for pct in range(0, 101, step_percent)}
    return sorted(idxs)


def evenly_spaced_indices(total: int, sample_count: int) -> list[int]:
    """Return up to `sample_count` evenly-spaced indices across a sequence."""
    if total <= 0:
        return []
    sample_count = max(1, sample_count)
    if total <= sample_count:
        return list(range(total))
    if sample_count == 1:
        return [0]

    raw = [round(i * (total - 1) / (sample_count - 1)) for i in range(sample_count)]
    seen: set[int] = set()
    out: list[int] = []
    for idx in raw:
        if idx not in seen:
            seen.add(idx)
            out.append(idx)
    return out


def expand_sampled_assignments(
    media_files: list[Path],
    sampled: dict[int, FileAssignment],
) -> list[FileAssignment]:
    """Project sparse sampled assignments onto all files by nearest sampled index."""
    sorted_idxs = sorted(sampled.keys())
    if not sorted_idxs:
        return []

    out: list[FileAssignment] = []
    for i, media_file in enumerate(media_files):
        nearest = min(sorted_idxs, key=lambda s: abs(s - i))
        base = sampled[nearest]
        inferred_from = ""
        if i != nearest:
            inferred_from = media_files[nearest].name
        out.append(
            FileAssignment(
                file_name=media_file.name,
                dominant_block=base.dominant_block,
                point_count=base.point_count if i == nearest else 0,
                block_counts=Counter(base.block_counts),
                point_blocks=list(base.point_blocks),
                inferred_from=inferred_from,
            )
        )

    return out


def discover_sets(
    unsorted_root: Path,
    max_sets: int = 0,
    include_sources: set[str] | None = None,
) -> list[MediaSet]:
    sets: list[MediaSet] = []
    source_dirs = [p for p in sorted(unsorted_root.iterdir()) if p.is_dir()]

    # If unsorted_root itself points at a source folder (e.g., .../_unsorted/I360),
    # treat it as a single source directory.
    root_name_lower = unsorted_root.name.lower()
    if root_name_lower in {"i360", "m3m", "mini"}:
        source_dirs = [unsorted_root]

    for source_dir in source_dirs:
        src_lower = source_dir.name.lower()
        if include_sources and src_lower not in include_sources:
            continue

        if src_lower == "i360":
            # Each video file is its own set for I360.
            found = collect_media_files_via_find(source_dir, recursive=True)
            videos = [p for p in found if p.suffix.lower() in VIDEO_EXTS]
            videos.sort(
                key=lambda p: (
                    0 if p.suffix.lower() == ".insv" else 1,
                    0 if p.name.upper().startswith("VID_") else 1,
                    p.name,
                )
            )

            # Dedupe logical captures by canonical VID key.
            chosen_by_key: dict[str, Path] = {}
            passthrough: list[Path] = []
            for video in videos:
                key = canonical_i360_video_key(video.name)
                if not key:
                    passthrough.append(video)
                    continue
                existing = chosen_by_key.get(key)
                if existing is None:
                    chosen_by_key[key] = video
                    continue
                if existing.suffix.lower() != ".insv" and video.suffix.lower() == ".insv":
                    chosen_by_key[key] = video

            videos = sorted(chosen_by_key.values(), key=lambda p: p.name) + passthrough

            for video in videos:
                sets.append(
                    MediaSet(
                        source=source_dir.name,
                        mode="i360-video-set",
                        set_path=video,
                        media_files=[video],
                    )
                )
                if max_sets > 0 and len(sets) >= max_sets:
                    return sets
            continue

        if src_lower in {"m3m", "mini"}:
            # Each immediate child folder is a set for M3M/MINI.
            child_dirs = [p for p in sorted(source_dir.iterdir()) if p.is_dir()]
            for child_dir in child_dirs:
                # DJI sets are expected to keep media at folder root.
                folder_media_files = collect_media_files_via_find(child_dir, recursive=False)
                if not folder_media_files:
                    continue
                videos = [
                    p for p in folder_media_files if p.suffix.lower() in VIDEO_EXTS
                ]
                images = [
                    p for p in folder_media_files if p.suffix.lower() in IMAGE_EXTS
                ]

                # If folder contains videos, process those like I360 (per-video set).
                for video in videos:
                    sets.append(
                        MediaSet(
                            source=source_dir.name,
                            mode="i360-video-set",
                            set_path=video,
                            media_files=[video],
                        )
                    )
                    if max_sets > 0 and len(sets) >= max_sets:
                        return sets

                if images:
                    sets.append(
                        MediaSet(
                            source=source_dir.name,
                            mode="folder-set",
                            set_path=child_dir,
                            media_files=images,
                        )
                    )
                if max_sets > 0 and len(sets) >= max_sets:
                    return sets

            # If there are loose media files directly in source root, keep them as one set.
            loose_media = collect_media_files_via_find(source_dir, recursive=False)
            if loose_media:
                sets.append(
                    MediaSet(
                        source=source_dir.name,
                        mode="folder-set",
                        set_path=source_dir,
                        media_files=loose_media,
                    )
                )
                if max_sets > 0 and len(sets) >= max_sets:
                    return sets
            continue

        # Fallback: each media-containing folder is a set.
        for dirpath, _, filenames in os.walk(source_dir):
            media_files: list[Path] = []
            for name in filenames:
                file_path = Path(dirpath) / name
                if file_path.suffix.lower() in MEDIA_EXTS:
                    media_files.append(file_path)
            if not media_files:
                continue
            media_files.sort(key=lambda p: p.name)
            sets.append(
                MediaSet(
                    source=source_dir.name,
                    mode="folder-set",
                    set_path=Path(dirpath),
                    media_files=media_files,
                )
            )
            if max_sets > 0 and len(sets) >= max_sets:
                return sets

    return sets


def assign_file_to_block(
    media_file: Path,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    use_exiftool: bool,
    exiftool_cmd: str,
    sample_every: int,
    max_points: int,
) -> FileAssignment:
    points = extract_sidecar_points(media_file)
    if use_exiftool:
        points.extend(
            exiftool_points(
                exiftool_cmd,
                media_file,
                sample_every=sample_every,
                max_points=max_points,
            )
        )

    # For video reporting, normalize to 10% timeline checkpoints from start to end.
    if media_file.suffix.lower() in VIDEO_EXTS and points:
        points = sample_points_at_percent_intervals(points, interval_percent=10)

    block_counts: Counter[str] = Counter()
    point_blocks: list[str] = []
    for lon, lat in points:
        hits = blocks_for_point(lon, lat, block_polygons)
        if not hits:
            point_blocks.append("UNKNOWN")
            continue
        hits_sorted = sorted(hits)
        point_blocks.append(hits_sorted[0])
        for block in hits_sorted:
            block_counts[block] += 1

    if not block_counts:
        return FileAssignment(
            file_name=media_file.name,
            dominant_block="UNKNOWN",
            point_count=len(points),
            block_counts=block_counts,
            point_blocks=point_blocks,
        )

    dominant = sorted(block_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    return FileAssignment(
        file_name=media_file.name,
        dominant_block=dominant,
        point_count=len(points),
        block_counts=block_counts,
        point_blocks=point_blocks,
    )


def compress_file_ranges(assignments: list[FileAssignment]) -> list[tuple[str, str, str, int]]:
    ranges: list[tuple[str, str, str, int]] = []
    if not assignments:
        return ranges

    start = assignments[0].file_name
    end = assignments[0].file_name
    block = assignments[0].dominant_block
    count = 1

    for item in assignments[1:]:
        if item.dominant_block == block:
            end = item.file_name
            count += 1
            continue
        ranges.append((start, end, block, count))
        start = item.file_name
        end = item.file_name
        block = item.dominant_block
        count = 1

    ranges.append((start, end, block, count))
    return ranges


def compress_label_ranges(labels: list[str]) -> list[tuple[int, int, str, int]]:
    ranges: list[tuple[int, int, str, int]] = []
    if not labels:
        return ranges

    start_idx = 1
    end_idx = 1
    cur = labels[0]
    count = 1

    for idx, label in enumerate(labels[1:], start=2):
        if label == cur:
            end_idx = idx
            count += 1
            continue
        ranges.append((start_idx, end_idx, cur, count))
        start_idx = idx
        end_idx = idx
        cur = label
        count = 1

    ranges.append((start_idx, end_idx, cur, count))
    return ranges


def summarize_block_mix(
    media_set: MediaSet,
    assignments: list[FileAssignment],
) -> tuple[str, str]:
    """Return (primary_block, formatted_mix) for reporting and destination routing.

    - Folder sets: percentages are based on per-file dominant block assignments.
    - I360 video sets: percentages are based on sampled GPS point block labels.
    """
    if not assignments:
        return "UNKNOWN", "UNKNOWN"

    counts: Counter[str] = Counter()
    total = 0

    if media_set.mode == "i360-video-set":
        labels = assignments[0].point_blocks
        for label in labels:
            counts[label] += 1
            total += 1
    else:
        for assignment in assignments:
            counts[assignment.dominant_block] += 1
            total += 1

    known_counts = Counter({k: v for k, v in counts.items() if k != "UNKNOWN"})
    if known_counts:
        ranked = sorted(known_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        primary_block = ranked[0][0]
        display_items = ranked
        denom = sum(v for _, v in ranked)
    else:
        primary_block = "UNKNOWN"
        display_items = [("UNKNOWN", counts.get("UNKNOWN", total if total else 0))]
        denom = sum(v for _, v in display_items)

    parts: list[str] = []
    for block, value in display_items:
        pct = int(round((value / max(1, denom)) * 100))
        parts.append(f"{block} ({pct}%)")

    return primary_block, ", ".join(parts)


def build_folder_gps_seam_summary(
    assignments: list[FileAssignment],
    block_order: dict[str, int] | None,
) -> dict[str, Any] | None:
    """Return seam metadata when a folder spans non-adjacent GPS blocks."""

    if block_order is None or not assignments:
        return None

    chunks = [chunk for chunk in compress_file_ranges(assignments) if chunk[2] != "UNKNOWN"]
    if len(chunks) < 2:
        return None

    block_sequence: list[str] = []
    for _, _, block, _ in chunks:
        if not block_sequence or block_sequence[-1] != block:
            block_sequence.append(block)

    if len(set(block_sequence)) < 2:
        return None

    for index, (before_block, after_block) in enumerate(
        zip(block_sequence, block_sequence[1:]),
        start=1,
    ):
        before_index = block_order.get(before_block)
        after_index = block_order.get(after_block)
        if before_index is None or after_index is None:
            continue

        block_gap = abs(after_index - before_index)
        if block_gap <= 1:
            continue

        before_start, before_end, _, before_count = chunks[index - 1]
        after_start, after_end, _, after_count = chunks[index]
        return {
            "detected": True,
            "block_sequence": block_sequence,
            "split_ranges": [
                {
                    "start": start,
                    "end": end,
                    "block": block,
                    "count": count,
                }
                for start, end, block, count in chunks
            ],
            "seam_transition": {
                "before_block": before_block,
                "after_block": after_block,
                "before_start": before_start,
                "before_end": before_end,
                "before_count": before_count,
                "after_start": after_start,
                "after_end": after_end,
                "after_count": after_count,
                "block_gap": block_gap,
            },
        }

    return None


def build_set_report_record(
    unsorted_root: Path,
    media_set: MediaSet,
    assignments: list[FileAssignment],
    set_date_info: SetDateInfo,
    block_order: dict[str, int] | None = None,
) -> dict[str, Any]:
    set_rel = media_set.set_path.relative_to(unsorted_root).as_posix()
    primary_block, block_mix = summarize_block_mix(media_set, assignments)
    gps_seam = None
    if media_set.mode == "folder-set":
        gps_seam = build_folder_gps_seam_summary(assignments, block_order)

    record: dict[str, Any] = {
        "set": set_rel,
        "source": media_set.source,
        "mode": media_set.mode,
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "assigned_blocks": block_mix,
        "primary_block": primary_block,
        "files_analyzed": len(assignments),
        "set_date": set_date_info.created_date,
        "set_created": {
            "date": set_date_info.created_date,
            "metadata_date": set_date_info.metadata_date,
            "metadata_source": set_date_info.metadata_source,
            "metadata_file": set_date_info.metadata_file,
            "filename_date": set_date_info.filename_date,
            "filename_source": set_date_info.filename_source,
            "filename_file": set_date_info.filename_file,
            "discrepancy_note": set_date_info.discrepancy_note,
        },
        "destination": destination_for_set(
            media_set,
            primary_block,
            set_date_info.created_date,
        ),
        "gps_seam": gps_seam,
        "filename_chunks": [],
        "inferred_assignments": sum(
            1 for assignment in assignments if assignment.inferred_from
        ),
    }

    for start, end, block, count in compress_file_ranges(assignments):
        record["filename_chunks"].append(
            {
                "start": start,
                "end": end,
                "block": block,
                "count": count,
                "destination": destination_for_chunk(
                    media_set,
                    block,
                    set_date_info.created_date,
                    start,
                ),
            }
        )

    if media_set.mode == "i360-video-set" and assignments:
        point_chunks: list[dict[str, Any]] = []
        for start_idx, end_idx, block, count in compress_label_ranges(
            assignments[0].point_blocks
        ):
            point_chunks.append(
                {
                    "start": start_idx,
                    "end": end_idx,
                    "block": block,
                    "count": count,
                }
            )
        record["video_point_chunks"] = point_chunks

    return record


def write_report_header(
    report_path: Path,
    unsorted_root: Path,
    total_sets: int | None,
) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)

    started_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with report_path.open("w", encoding="utf-8") as handle:
        # Opening with mode="w" clears any pre-existing file contents.
        handle.write(f"SORTED {started_at}\n\n")
        handle.write(f"Unsorted root: {unsorted_root}\n")
        if total_sets is None:
            handle.write("Sets analyzed: pending\n\n")
        else:
            handle.write(f"Sets analyzed: {total_sets}\n\n")
        handle.flush()


def append_report_set(
    report_path: Path,
    set_record: dict[str, Any],
) -> None:
    with report_path.open("a", encoding="utf-8") as handle:
        set_created = set_record.get("set_created")
        set_created_info = set_created if isinstance(set_created, dict) else {}
        handle.write(f"Set: {set_record['set']}\n")
        handle.write(f"Set created: {set_record['set_date']}\n")
        metadata_date = str(set_created_info.get("metadata_date") or "")
        metadata_file = str(set_created_info.get("metadata_file") or "")
        metadata_source = str(set_created_info.get("metadata_source") or "")
        if metadata_date:
            metadata_parts = [metadata_date]
            if metadata_file:
                metadata_parts.append(f"from {metadata_file}")
            if metadata_source:
                metadata_parts.append(f"via {metadata_source}")
            handle.write(f"Set created metadata: {' | '.join(metadata_parts)}\n")

        filename_date = str(set_created_info.get("filename_date") or "")
        filename_file = str(set_created_info.get("filename_file") or "")
        if filename_date:
            filename_parts = [filename_date]
            if filename_file:
                filename_parts.append(f"from {filename_file}")
            handle.write(f"Set created filename hint: {' | '.join(filename_parts)}\n")

        discrepancy_note = str(set_created_info.get("discrepancy_note") or "")
        if discrepancy_note:
            handle.write(f"Date discrepancy: {discrepancy_note}\n")

        handle.write(f"Assigned blocks: {set_record['assigned_blocks']}\n")
        handle.write(f"Primary block: {set_record['primary_block']}\n")
        handle.write(f"Files analyzed: {set_record['files_analyzed']}\n")
        handle.write(f"Destination: {set_record['destination']}\n")
        handle.write("Filename chunks:\n")
        for chunk in set_record.get("filename_chunks", []):
            start = str(chunk.get("start") or "")
            end = str(chunk.get("end") or "")
            block = str(chunk.get("block") or "UNKNOWN")
            count = int(chunk.get("count") or 0)
            chunk_dest = str(chunk.get("destination") or "")
            if start == end:
                handle.write(f"  - {start} -> {block} ({count} file) | {chunk_dest}\n")
            else:
                handle.write(
                    f"  - {start} .. {end} -> {block} ({count} files) | {chunk_dest}\n"
                )

        gps_seam = set_record.get("gps_seam")
        gps_seam_info = gps_seam if isinstance(gps_seam, dict) else {}
        if gps_seam_info.get("detected"):
            seam = gps_seam_info.get("seam_transition") or {}
            before_block = str(seam.get("before_block") or "UNKNOWN")
            after_block = str(seam.get("after_block") or "UNKNOWN")
            before_end = str(seam.get("before_end") or "")
            after_start = str(seam.get("after_start") or "")
            handle.write(
                "GPS seam detected: "
                f"{before_block} -> {after_block}"
            )
            if before_end or after_start:
                handle.write(f" between {before_end} and {after_start}")
            handle.write("\n")

        inferred_count = int(set_record.get("inferred_assignments") or 0)
        if inferred_count:
            handle.write(f"Inferred assignments: {inferred_count}\n")

        point_ranges = set_record.get("video_point_chunks") or []
        if point_ranges:
            handle.write("Video point chunks:\n")
            for point_range in point_ranges:
                start_idx = int(point_range.get("start") or 0)
                end_idx = int(point_range.get("end") or 0)
                block = str(point_range.get("block") or "UNKNOWN")
                count = int(point_range.get("count") or 0)
                if start_idx == end_idx:
                    handle.write(f"  - sample {start_idx} -> {block} ({count} sample)\n")
                else:
                    handle.write(
                        f"  - samples {start_idx}..{end_idx} -> {block} ({count} samples)\n"
                    )

        handle.write("\n")
        handle.flush()


def append_change_summary(
    report_path: Path,
    changes: dict[str, list[dict[str, Any]]],
    previous_generated_at: str | None,
    discrepancies: list[str],
) -> None:
    with report_path.open("a", encoding="utf-8") as handle:
        handle.write("Changes since last scan:\n")
        if not previous_generated_at:
            handle.write(
                "  - No previous JSON report found; baseline created from this run.\n\n"
            )
            handle.flush()
            return

        handle.write(f"Previous JSON report: {previous_generated_at}\n")
        handle.write(f"Added entries: {len(changes['added'])}\n")
        handle.write(f"Changed entries: {len(changes['changed'])}\n")
        handle.write(f"Deleted entries: {len(changes['deleted'])}\n")

        if discrepancies:
            handle.write("Discrepancies from this scan:\n")
            for note in discrepancies:
                handle.write(f"  - {note}\n")

        handle.write("\n")
        handle.flush()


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


def infer_date_from_name(text: str) -> str | None:
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", text)
    if not m:
        return None
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"


def parse_date_text(value: str | None) -> dt.date | None:
    if not value:
        return None
    match = re.search(r"(20\d{2})[:\-](\d{2})[:\-](\d{2})", value)
    if not match:
        return None
    try:
        return dt.date(
            int(match.group(1)),
            int(match.group(2)),
            int(match.group(3)),
        )
    except ValueError:
        return None


def infer_filename_date_for_path(path: Path) -> tuple[dt.date | None, str | None]:
    candidates = [path.name]
    if path.parent != path:
        candidates.append(path.parent.name)
    candidates.append(path.as_posix())
    for candidate in candidates:
        inferred = infer_date_from_name(candidate)
        parsed = parse_date_text(inferred)
        if parsed is not None:
            return parsed, candidate
    return None, None


def extract_metadata_capture_date(
    media_file: Path,
    use_exiftool: bool,
    exiftool_cmd: str,
) -> tuple[dt.date | None, str | None]:
    if not use_exiftool:
        return None, None

    cmd = [
        exiftool_cmd,
        "-json",
        *(f"-{tag}" for tag in METADATA_DATE_TAGS),
        str(media_file),
    ]
    try:
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None, None

    if proc.returncode != 0:
        return None, None

    try:
        payload = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        return None, None

    if not isinstance(payload, list) or not payload or not isinstance(payload[0], dict):
        return None, None

    metadata = payload[0]
    for tag in METADATA_DATE_TAGS:
        parsed = parse_date_text(str(metadata.get(tag) or ""))
        if parsed is not None:
            return parsed, tag
    return None, None


def build_set_date_info(
    media_set: MediaSet,
    fallback_date: str,
    s3ctx: S3Context | None,
    use_exiftool: bool,
    exiftool_cmd: str,
) -> SetDateInfo:
    filename_candidates: list[tuple[dt.date, Path, str]] = []
    for media_file in media_set.media_files:
        parsed, source_text = infer_filename_date_for_path(media_file)
        if parsed is not None:
            filename_candidates.append((parsed, media_file, source_text or media_file.name))

    filename_date: dt.date | None = None
    filename_file: Path | None = None
    filename_source: str | None = None
    if filename_candidates:
        filename_date, filename_file, filename_source = min(
            filename_candidates,
            key=lambda item: (item[0], item[1].name),
        )

    metadata_date: dt.date | None = None
    metadata_file: Path | None = None
    metadata_source: str | None = None

    metadata_targets = (
        [filename_file]
        if filename_file is not None
        else list(media_set.media_files)
    )
    for candidate in metadata_targets:
        if candidate is None:
            continue
        if s3ctx is not None:
            with ensure_s3_media_local(s3ctx, candidate) as local_media:
                parsed, tag = extract_metadata_capture_date(
                    local_media,
                    use_exiftool=use_exiftool,
                    exiftool_cmd=exiftool_cmd,
                )
        else:
            parsed, tag = extract_metadata_capture_date(
                candidate,
                use_exiftool=use_exiftool,
                exiftool_cmd=exiftool_cmd,
            )
        if parsed is None:
            continue
        metadata_date = parsed
        metadata_file = candidate
        metadata_source = tag
        break

    created_date = metadata_date or filename_date or parse_date_text(fallback_date)
    discrepancy_note: str | None = None
    if metadata_date is not None and filename_date is not None:
        delta_days = abs((metadata_date - filename_date).days)
        if delta_days > 1:
            discrepancy_file = (
                metadata_file.name
                if metadata_file is not None
                else media_set.set_path.name
            )
            discrepancy_note = (
                "Filename date "
                f"{filename_date.isoformat()} and metadata date {metadata_date.isoformat()} "
                f"for {discrepancy_file} "
                f"differ by {delta_days} days"
            )

    if created_date is None:
        created_date = dt.date.today()

    return SetDateInfo(
        created_date=created_date.isoformat(),
        metadata_date=metadata_date.isoformat() if metadata_date is not None else None,
        metadata_source=metadata_source,
        metadata_file=metadata_file.name if metadata_file is not None else None,
        filename_date=filename_date.isoformat() if filename_date is not None else None,
        filename_source=filename_source,
        filename_file=filename_file.name if filename_file is not None else None,
        discrepancy_note=discrepancy_note,
    )


def destination_for_set(media_set: MediaSet, block_label: str, set_date: str) -> str:
    source = media_set.source.upper()
    if media_set.mode == "folder-set":
        leaf = media_set.set_path.name
    else:
        leaf = media_set.media_files[0].name
    block = block_label if block_label and block_label != "" else "UNKNOWN"
    return f"IHV_BLOCKS/{block}/{set_date}/{source}/{leaf}"


def destination_for_chunk(
    media_set: MediaSet,
    block: str,
    set_date: str,
    file_name: str,
) -> str:
    source = media_set.source.upper()
    block_name = block if block else "UNKNOWN"
    if media_set.mode == "folder-set":
        leaf = media_set.set_path.name
    else:
        leaf = file_name
    return f"IHV_BLOCKS/{block_name}/{set_date}/{source}/{leaf}"


def main() -> int:
    args = parse_args()

    unsorted_root_raw = args.unsorted_root.strip()
    s3_mode = unsorted_root_raw.lower().startswith("s3://")
    s3ctx: S3Context | None = None
    temp_dir_ctx: tempfile.TemporaryDirectory[str] | None = None

    if s3_mode:
        bucket, prefix = parse_s3_uri(unsorted_root_raw)
        endpoint_url = args.s3_endpoint_url or os.environ.get("S3_ENDPOINT_URL")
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
        unsorted_root = virtual_root
    else:
        unsorted_root = Path(unsorted_root_raw).expanduser().resolve()

    kml_dir = args.kml_dir.resolve()

    if not s3_mode and not unsorted_root.is_dir():
        raise SystemExit(f"Unsorted root not found: {unsorted_root}")
    if not kml_dir.is_dir():
        raise SystemExit(f"KML dir not found: {kml_dir}")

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

    previous_json_path = args.previous_json
    if previous_json_path is None and json_output_path.exists():
        previous_json_path = json_output_path

    try:
        previous_report = load_json_report(previous_json_path)

        # Clear and seed the report immediately so progress is visible from the start.
        write_report_header(output_path, unsorted_root, None)

        block_polygons = parse_kml_polygons(kml_dir)
        if not block_polygons:
            raise SystemExit(f"No usable KML polygons found in: {kml_dir}")

        exiftool_path = args.exiftool or shutil_which("exiftool")
        if exiftool_path is None:
            fallback = Path("/opt/homebrew/bin/exiftool")
            if fallback.is_file() and os.access(fallback, os.X_OK):
                exiftool_path = str(fallback)
        use_exiftool = (not args.no_exiftool) and (exiftool_path is not None)
        if args.no_exiftool:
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

        max_sets = args.max_sets if args.max_sets > 0 else args.max_folders
        include_sources = {src.strip().lower() for src in args.source if src.strip()}
        if not include_sources:
            include_sources = {"i360", "m3m", "mini"}

        if s3ctx is not None:
            inventory = build_s3_inventory(s3ctx)
        else:
            inventory = build_local_inventory(unsorted_root)
        tree = build_inventory_tree(inventory)
        block_order = {block_name: idx for idx, block_name in enumerate(block_polygons)}
        changes = diff_inventory(
            previous_report.get("inventory") if previous_report else None,
            inventory,
        )

        if s3ctx is not None:
            discovered_sets = discover_sets_from_s3(
                s3ctx,
                max_sets=max(0, max_sets),
                include_sources=include_sources,
            )
        else:
            discovered_sets = discover_sets(
                unsorted_root,
                max_sets=max(0, max_sets),
                include_sources=include_sources,
            )

        with output_path.open("a", encoding="utf-8") as handle:
            handle.write(f"Discovered sets: {len(discovered_sets)}\n\n")
            handle.flush()

        processed_sets = 0
        set_reports: list[dict[str, Any]] = []

        for media_set in discovered_sets:
            media_files = media_set.media_files
            if args.max_files_per_set > 0:
                media_files = media_files[: args.max_files_per_set]

            assignments: list[FileAssignment] = []

            if media_set.mode == "folder-set":
                idxs = evenly_spaced_indices(len(media_files), max(1, args.folder_density))
                sampled: dict[int, FileAssignment] = {}

                if s3ctx is not None:
                    sidecar_points = parse_folder_sidecar_points_s3(s3ctx, media_set.set_path)
                else:
                    sidecar_points = parse_folder_sidecar_points(media_set.set_path)
                use_sidecar = len(sidecar_points) > 0

                for rank, idx in enumerate(idxs):
                    media_file = media_files[idx]

                    sidecar_assignment: FileAssignment | None = None
                    if use_sidecar:
                        pidx = round(
                            (rank / max(1, len(idxs) - 1))
                            * max(0, len(sidecar_points) - 1)
                        )
                        lon, lat = sidecar_points[pidx]
                        hits = blocks_for_point(lon, lat, block_polygons)
                        if hits:
                            block = sorted(hits)[0]
                            sidecar_assignment = FileAssignment(
                                file_name=media_file.name,
                                dominant_block=block,
                                point_count=1,
                                block_counts=Counter({block: 1}),
                                point_blocks=[block],
                            )
                        else:
                            sidecar_assignment = FileAssignment(
                                file_name=media_file.name,
                                dominant_block="UNKNOWN",
                                point_count=1,
                                block_counts=Counter(),
                                point_blocks=["UNKNOWN"],
                            )

                    metadata_assignment: FileAssignment | None = None
                    should_extract_metadata = (
                        (not use_sidecar) or args.force_sidecar_and_metadata
                    )
                    if should_extract_metadata:
                        if s3ctx is not None:
                            with ensure_s3_media_local(
                                s3ctx,
                                media_file,
                            ) as analysis_media_file:
                                metadata_assignment = assign_file_to_block(
                                    analysis_media_file,
                                    block_polygons,
                                    use_exiftool=use_exiftool,
                                    exiftool_cmd=exiftool_path or "exiftool",
                                    sample_every=max(1, args.sample_density),
                                    max_points=max(0, args.max_points_per_file),
                                )
                        else:
                            metadata_assignment = assign_file_to_block(
                                media_file,
                                block_polygons,
                                use_exiftool=use_exiftool,
                                exiftool_cmd=exiftool_path or "exiftool",
                                sample_every=max(1, args.sample_density),
                                max_points=max(0, args.max_points_per_file),
                            )

                    if sidecar_assignment and metadata_assignment:
                        # Prefer metadata when it yields a concrete block.
                        if (
                            metadata_assignment.dominant_block != "UNKNOWN"
                            or metadata_assignment.point_count > 0
                        ):
                            sampled[idx] = metadata_assignment
                        else:
                            sampled[idx] = sidecar_assignment
                    elif sidecar_assignment:
                        sampled[idx] = sidecar_assignment
                    elif metadata_assignment:
                        sampled[idx] = metadata_assignment

                assignments = expand_sampled_assignments(media_files, sampled)

            else:
                for media_file in media_files:
                    if s3ctx is not None:
                        with ensure_s3_media_local(s3ctx, media_file) as analysis_media_file:
                            assignment = assign_file_to_block(
                                analysis_media_file,
                                block_polygons,
                                use_exiftool=use_exiftool,
                                exiftool_cmd=exiftool_path or "exiftool",
                                sample_every=max(1, args.sample_density),
                                max_points=max(0, args.max_points_per_file),
                            )
                    else:
                        assignment = assign_file_to_block(
                            media_file,
                            block_polygons,
                            use_exiftool=use_exiftool,
                            exiftool_cmd=exiftool_path or "exiftool",
                            sample_every=max(1, args.sample_density),
                            max_points=max(0, args.max_points_per_file),
                        )
                    assignments.append(assignment)

            set_record = build_set_report_record(
                unsorted_root,
                media_set,
                assignments,
                build_set_date_info(
                    media_set,
                    args.date,
                    s3ctx,
                    use_exiftool=use_exiftool,
                    exiftool_cmd=exiftool_path or "exiftool",
                ),
                block_order=block_order,
            )
            set_reports.append(set_record)
            append_report_set(output_path, set_record)
            processed_sets += 1

        previous_generated_at = None
        if previous_report is not None:
            previous_generated_at = str(previous_report.get("generated_at") or "") or None
        discrepancy_notes = [
            str(set_report.get("set_created", {}).get("discrepancy_note") or "")
            for set_report in set_reports
            if str(set_report.get("set_created", {}).get("discrepancy_note") or "")
        ]
        append_change_summary(
            output_path,
            changes,
            previous_generated_at,
            discrepancy_notes,
        )

        json_payload = {
            "schema_version": 1,
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "unsorted_root": str(unsorted_root),
            "run_date": args.date,
            "report_text_path": str(output_path),
            "inventory_summary": inventory_counts(inventory),
            "inventory": inventory,
            "tree": tree,
            "changes": changes,
            "sets": set_reports,
            "processed_sets": processed_sets,
        }
        if s3ctx is not None:
            json_payload["source"] = {
                "mode": "s3",
                "bucket": s3ctx.bucket,
                "prefix": s3ctx.prefix,
                "endpoint_url": s3ctx.endpoint_url,
            }
        else:
            json_payload["source"] = {
                "mode": "filesystem",
                "path": str(unsorted_root),
            }

        write_json_report(json_output_path, json_payload)

        print(f"WROTE {output_path}")
        print(f"JSON {json_output_path}")
        print(f"SETS {processed_sets}")
        return 0
    finally:
        if temp_dir_ctx is not None:
            temp_dir_ctx.cleanup()


def shutil_which(cmd: str) -> str | None:
    for path_dir in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(path_dir) / cmd
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


if __name__ == "__main__":
    raise SystemExit(main())
