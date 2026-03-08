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
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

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


VID_KEY_RE = re.compile(r"^(VID_\d{8}_\d{6}_\d{2}_\d{3})", re.IGNORECASE)
DJI_DIR_RE = re.compile(r"^DJI_(\d{8})\d{4}_\d+$", re.IGNORECASE)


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
    cmd = [exiftool_cmd, "-n", "-GPSLatitude", "-GPSLongitude", "-p", "$GPSLatitude,$GPSLongitude"]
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

            # Dedupe logical captures by canonical VID key, preferring INSV over export MP4 copies.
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
                # DJI sets are expected to keep media at folder root; avoid deep traversal of huge trees.
                media_files = collect_media_files_via_find(child_dir, recursive=False)
                if not media_files:
                    continue
                videos = [p for p in media_files if p.suffix.lower() in VIDEO_EXTS]
                images = [p for p in media_files if p.suffix.lower() in IMAGE_EXTS]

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
    run_date: str,
    unsorted_root: Path,
    media_set: MediaSet,
    assignments: list[FileAssignment],
) -> None:
    with report_path.open("a", encoding="utf-8") as handle:
        set_rel = media_set.set_path.relative_to(unsorted_root)
        set_blocks = sorted(
            {a.dominant_block for a in assignments if a.dominant_block != "UNKNOWN"}
        )
        block_label = ", ".join(set_blocks) if set_blocks else "UNKNOWN"

        handle.write(f"Set: {set_rel}\n")
        handle.write(
            f"Timestamp: {dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        )
        handle.write(f"Assigned blocks: {block_label}\n")
        handle.write(f"Files analyzed: {len(assignments)}\n")

        set_date = infer_set_date(media_set, run_date)
        destination = destination_for_set(media_set, block_label, set_date)
        handle.write(f"Destination: {destination}\n")

        ranges = compress_file_ranges(assignments)
        handle.write("Filename chunks:\n")
        for start, end, block, count in ranges:
            chunk_dest = destination_for_chunk(media_set, block, set_date, start)
            if start == end:
                handle.write(f"  - {start} -> {block} ({count} file) | {chunk_dest}\n")
            else:
                handle.write(
                    f"  - {start} .. {end} -> {block} ({count} files) | {chunk_dest}\n"
                )

        inferred_count = sum(1 for a in assignments if a.inferred_from)
        if inferred_count:
            handle.write(f"Inferred assignments: {inferred_count}\n")
            for assignment in assignments:
                if assignment.inferred_from:
                    handle.write(
                        f"  - {assignment.file_name}: inherited from {assignment.inferred_from}\n"
                    )

        # For I360 video-file sets, include point-index chunks inside the single video.
        if media_set.mode == "i360-video-set" and assignments:
            point_ranges = compress_label_ranges(assignments[0].point_blocks)
            handle.write("Video point chunks:\n")
            if not point_ranges:
                handle.write("  - unavailable: no geotag telemetry found in this file\n")
            else:
                for start_idx, end_idx, block, count in point_ranges:
                    if start_idx == end_idx:
                        handle.write(f"  - sample {start_idx} -> {block} ({count} sample)\n")
                    else:
                        handle.write(
                            f"  - samples {start_idx}..{end_idx} -> {block} ({count} samples)\n"
                        )

        handle.write("\n")
        handle.flush()


def parse_args() -> argparse.Namespace:
    repo_root = repo_root_from_script()
    default_root = default_unsorted_root(repo_root)
    today = dt.date.today().isoformat()

    parser = argparse.ArgumentParser(description="Sort unsorted IHV media sets by GIS block")
    parser.add_argument(
        "--unsorted-root",
        type=Path,
        default=default_root,
        help="Path to IHV_UPLOAD/_unsorted root",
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
        help="When folder sidecar GPS exists, also run per-file metadata extraction for sampled files",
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
        help="Path to exiftool binary (default: resolve from PATH, then /opt/homebrew/bin/exiftool)",
    )
    return parser.parse_args()


def infer_date_from_name(text: str) -> str | None:
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", text)
    if not m:
        return None
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"


def infer_set_date(media_set: MediaSet, fallback_date: str) -> str:
    dji_match = DJI_DIR_RE.match(media_set.set_path.parent.name)
    if dji_match:
        ymd = dji_match.group(1)
        return f"{ymd[0:4]}-{ymd[4:6]}-{ymd[6:8]}"

    candidates = [media_set.set_path.name]
    candidates.extend([p.name for p in media_set.media_files[:3]])
    for cand in candidates:
        inferred = infer_date_from_name(cand)
        if inferred:
            return inferred
    return fallback_date


def destination_for_set(media_set: MediaSet, block_label: str, set_date: str) -> str:
    source = media_set.source.upper()
    leaf = media_set.set_path.name if media_set.mode == "folder-set" else media_set.media_files[0].name
    block = block_label if block_label and block_label != "" else "UNKNOWN"
    return f"IHV_BLOCKS/{block}/{set_date}/{source}/{leaf}"


def destination_for_chunk(media_set: MediaSet, block: str, set_date: str, file_name: str) -> str:
    source = media_set.source.upper()
    block_name = block if block else "UNKNOWN"
    if media_set.mode == "folder-set":
        leaf = media_set.set_path.name
    else:
        leaf = file_name
    return f"IHV_BLOCKS/{block_name}/{set_date}/{source}/{leaf}"


def main() -> int:
    args = parse_args()

    unsorted_root = args.unsorted_root.resolve()
    kml_dir = args.kml_dir.resolve()

    if not unsorted_root.is_dir():
        raise SystemExit(f"Unsorted root not found: {unsorted_root}")
    if not kml_dir.is_dir():
        raise SystemExit(f"KML dir not found: {kml_dir}")

    output_path = args.output or (unsorted_root.parent / f"SORTED {args.date}.txt")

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
            "INFO: embedded metadata disabled via --no-exiftool; using sidecar metadata only",
            file=sys.stderr,
        )
    elif exiftool_path is None:
        print("WARN: exiftool not available in PATH; using sidecar metadata only", file=sys.stderr)

    max_sets = args.max_sets if args.max_sets > 0 else args.max_folders
    include_sources = {src.strip().lower() for src in args.source if src.strip()}
    if not include_sources:
        include_sources = {"i360", "m3m", "mini"}
    discovered_sets = discover_sets(
        unsorted_root,
        max_sets=max(0, max_sets),
        include_sources=include_sources,
    )

    with output_path.open("a", encoding="utf-8") as handle:
        handle.write(f"Discovered sets: {len(discovered_sets)}\n\n")
        handle.flush()
    processed_sets = 0

    for media_set in discovered_sets:
        media_files = media_set.media_files
        if args.max_files_per_set > 0:
            media_files = media_files[: args.max_files_per_set]

        assignments: list[FileAssignment] = []

        if media_set.mode == "folder-set":
            idxs = evenly_spaced_indices(len(media_files), max(1, args.folder_density))
            sampled: dict[int, FileAssignment] = {}

            sidecar_points = parse_folder_sidecar_points(media_set.set_path)
            use_sidecar = len(sidecar_points) > 0

            for rank, idx in enumerate(idxs):
                media_file = media_files[idx]

                sidecar_assignment: FileAssignment | None = None
                if use_sidecar:
                    pidx = round((rank / max(1, len(idxs) - 1)) * max(0, len(sidecar_points) - 1))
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
                should_extract_metadata = (not use_sidecar) or args.force_sidecar_and_metadata
                if should_extract_metadata:
                    metadata_assignment = assign_file_to_block(
                        media_file,
                        block_polygons,
                        use_exiftool=use_exiftool,
                        exiftool_cmd=exiftool_path or "exiftool",
                        sample_every=max(1, args.sample_density),
                        max_points=max(0, args.max_points_per_file),
                    )

                if sidecar_assignment and metadata_assignment:
                    # Prefer metadata when it yields a concrete block; otherwise keep sidecar result.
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
                assignment = assign_file_to_block(
                    media_file,
                    block_polygons,
                    use_exiftool=use_exiftool,
                    exiftool_cmd=exiftool_path or "exiftool",
                    sample_every=max(1, args.sample_density),
                    max_points=max(0, args.max_points_per_file),
                )
                assignments.append(assignment)

        append_report_set(output_path, args.date, unsorted_root, media_set, assignments)
        processed_sets += 1

    print(f"WROTE {output_path}")
    print(f"SETS {processed_sets}")
    return 0


def shutil_which(cmd: str) -> str | None:
    for path_dir in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(path_dir) / cmd
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


if __name__ == "__main__":
    raise SystemExit(main())
