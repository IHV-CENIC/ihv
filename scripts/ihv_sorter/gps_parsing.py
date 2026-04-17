"""GPS parsing, spatial lookup, and sampling helpers for the sorter.

The helpers in this module load KML polygons, parse GPS sidecars and exiftool output, and map
media points to block polygons for routing.
"""

from __future__ import annotations

import csv
import re
import subprocess
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import SupportsFloat, TypeVar

from ihv_sorter.runtime import run_quiet_command

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".insv", ".avi", ".mkv"}
SIDECAR_RANKING_KEYWORDS = ("geo", "gps", "flight", "track")
SIDECAR_POINT_EXTS = (".csv", ".gpx", ".srt")

T = TypeVar("T", Path, str)


def polygon_bounds(
    polygon: list[tuple[float, float]],
) -> tuple[float, float, float, float]:
    """Compute a bounding box for one polygon.

    Args:
        polygon: A polygon expressed as ``(lon, lat)`` tuples.

    Returns:
        ``(min_lon, max_lon, min_lat, max_lat)`` for the polygon.
    """
    lons = [lon for lon, _ in polygon]
    lats = [lat for _, lat in polygon]
    return (min(lons), max(lons), min(lats), max(lats))


def build_block_bounds(
    block_polygons: dict[str, list[list[tuple[float, float]]]],
) -> dict[str, list[tuple[float, float, float, float]]]:
    """Pre-compute bounds for each polygon in each block.

    Args:
        block_polygons: Block polygons keyed by block name.

    Returns:
        Bounds for each polygon grouped by block name.
    """
    return {
        block_id: [polygon_bounds(polygon) for polygon in polygons]
        for block_id, polygons in block_polygons.items()
    }


def parse_kml_polygons(kml_dir: Path) -> dict[str, list[list[tuple[float, float]]]]:
    """Parse block polygons from KML files in a directory.

    Args:
        kml_dir: Directory that contains block KML files.

    Returns:
        Block polygons keyed by KML stem.
    """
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
    """Test whether a point lies inside a polygon.

    Args:
        lon: Point longitude.
        lat: Point latitude.
        polygon: Polygon expressed as ``(lon, lat)`` tuples.

    Returns:
        ``True`` when the point is inside the polygon.
    """
    inside = False
    j = len(polygon) - 1
    for i, (xi, yi) in enumerate(polygon):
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
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None = None,
) -> list[str]:
    """Return every block that contains a point.

    Args:
        lon: Point longitude.
        lat: Point latitude.
        block_polygons: Block polygons keyed by block name.
        block_bounds: Optional pre-computed polygon bounds.

    Returns:
        Block names that contain the point.
    """
    hits: list[str] = []
    for block_id, polygons in block_polygons.items():
        bounds_list = block_bounds.get(block_id, []) if block_bounds is not None else []
        for index, polygon in enumerate(polygons):
            if block_bounds is not None and index < len(bounds_list):
                min_lon, max_lon, min_lat, max_lat = bounds_list[index]
                if lon < min_lon or lon > max_lon or lat < min_lat or lat > max_lat:
                    continue
            if point_in_polygon(lon, lat, polygon):
                hits.append(block_id)
                break
    return hits


def append_point(
    points: list[tuple[float, float]],
    *,
    lat_raw: str | SupportsFloat,
    lon_raw: str | SupportsFloat,
) -> None:
    """Append one point when the raw coordinate values are parseable.

    Args:
        points: Mutable point list to extend.
        lat_raw: Raw latitude value.
        lon_raw: Raw longitude value.
    """
    try:
        lat = float(lat_raw)
        lon = float(lon_raw)
    except (TypeError, ValueError):
        return
    points.append((lon, lat))


def sidecar_candidate_sort_key(path: Path | str) -> tuple[int, str]:
    """Rank sidecar filenames so keyword-bearing names sort first.

    Args:
        path: Candidate sidecar path.

    Returns:
        A sort key that prioritizes keyword-bearing names.
    """
    name = Path(path).name.lower()
    return (
        0 if any(keyword in name for keyword in SIDECAR_RANKING_KEYWORDS) else 1,
        name,
    )


def first_parsed_sidecar_points(
    candidates: Iterable[T],
    *,
    parse_candidate: Callable[[T], list[tuple[float, float]]],
) -> list[tuple[float, float]]:
    """Return the first ranked sidecar candidate that yields GPS points.

    Args:
        candidates: Candidate sidecar identifiers or paths.
        parse_candidate: Callback that parses one candidate into points.

    Returns:
        The first non-empty parsed point list.
    """
    for candidate in sorted(candidates, key=sidecar_candidate_sort_key):
        points = parse_candidate(candidate)
        if points:
            return points
    return []


def folder_sidecar_candidates(folder: Path) -> list[Path]:
    """Collect supported sidecar files for a media folder.

    Args:
        folder: Folder to scan for sidecars.

    Returns:
        Candidate sidecar paths for the folder.
    """
    candidates: list[Path] = []
    for suffix in SIDECAR_POINT_EXTS:
        candidates.extend(folder.glob(f"*{suffix}"))
    return candidates


def parse_gpx_points(path: Path) -> list[tuple[float, float]]:
    """Parse GPS points from a GPX file.

    Args:
        path: GPX file path.

    Returns:
        Parsed ``(lon, lat)`` points, or an empty list when parsing fails.
    """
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
        append_point(points, lat_raw=lat_raw, lon_raw=lon_raw)
    return points


def _norm_key(value: str) -> str:
    """Normalize a CSV field name for coordinate lookup.

    Args:
        value: Raw CSV field name.

    Returns:
        The normalized lookup key.
    """
    return value.strip().lower().replace("_", "")


def parse_csv_points(path: Path) -> list[tuple[float, float]]:
    """Parse GPS points from a CSV file.

    Args:
        path: CSV file path.

    Returns:
        Parsed ``(lon, lat)`` points, or an empty list when parsing fails.
    """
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
                append_point(
                    points,
                    lat_raw=(row.get(lat_field) or "").strip(),
                    lon_raw=(row.get(lon_field) or "").strip(),
                )
    except OSError:
        return []

    return points


def parse_srt_points(path: Path) -> list[tuple[float, float]]:
    """Parse GPS points from DJI-style subtitle files when available.

    Args:
        path: SRT file path.

    Returns:
        Parsed ``(lon, lat)`` points, or an empty list when parsing fails.
    """

    points: list[tuple[float, float]] = []
    lat_pat = re.compile(r"lat(?:itude)?\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
    lon_pat = re.compile(r"lon(?:gitude)?\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
    pair_pat = re.compile(r"(-?\d{1,3}\.\d+)\s*[,\s]\s*(-?\d{1,3}\.\d+)")
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    for line in text.splitlines():
        lat_match = lat_pat.search(line)
        lon_match = lon_pat.search(line)
        if lat_match and lon_match:
            append_point(
                points,
                lat_raw=lat_match.group(1),
                lon_raw=lon_match.group(1),
            )
            continue

        pair_match = pair_pat.search(line)
        if not pair_match:
            continue
        try:
            first = float(pair_match.group(1))
            second = float(pair_match.group(2))
        except ValueError:
            continue

        if abs(first) <= 90 and abs(second) <= 180:
            append_point(points, lat_raw=first, lon_raw=second)

    return points


GPS_POINT_PARSERS = {
    ".csv": parse_csv_points,
    ".gpx": parse_gpx_points,
    ".srt": parse_srt_points,
}


def parse_points_file(path: Path) -> list[tuple[float, float]]:
    """Parse a supported GPS sidecar file based on its suffix.

    Args:
        path: Sidecar file path.

    Returns:
        Parsed points for the file type, or an empty list when unsupported.
    """
    parser = GPS_POINT_PARSERS.get(path.suffix.lower())
    if parser is None:
        return []
    return parser(path)


def parse_folder_sidecar_points(
    folder: Path,
    *,
    candidates: Iterable[T] | None = None,
    parse_candidate: Callable[[T], list[tuple[float, float]]] | None = None,
) -> list[tuple[float, float]]:
    """Find and parse ranked sidecar GPS track files for one media folder.

    Args:
        folder: Folder to scan when explicit candidates are not supplied.
        candidates: Optional sidecar candidates to rank and parse.
        parse_candidate: Optional parser to use with explicit candidates.

    Returns:
        The first non-empty set of parsed sidecar points.
    """
    if candidates is None:
        return first_parsed_sidecar_points(
            folder_sidecar_candidates(folder),
            parse_candidate=parse_points_file,
        )

    if parse_candidate is None:
        raise ValueError("parse_candidate is required when candidates are provided")

    return first_parsed_sidecar_points(
        candidates,
        parse_candidate=parse_candidate,
    )


def extract_sidecar_points(media_file: Path) -> list[tuple[float, float]]:
    """Collect sidecar points that sit beside a media file.

    Args:
        media_file: Media file whose sibling sidecars should be parsed.

    Returns:
        All points found in sibling GPX and CSV sidecars.
    """
    stem = media_file.stem
    parent = media_file.parent
    points: list[tuple[float, float]] = []

    for ext in (".gpx", ".csv"):
        sidecar = parent / f"{stem}{ext}"
        if sidecar.is_file():
            points.extend(parse_points_file(sidecar))

    return points


def exiftool_points(
    exiftool_cmd: str,
    media_file: Path,
    sample_every: int,
    max_points: int,
) -> list[tuple[float, float]]:
    """Extract GPS points from exiftool output.

    Args:
        exiftool_cmd: Exiftool executable to run.
        media_file: Media file to inspect.
        sample_every: Keep every Nth point from the stream.
        max_points: Maximum points to collect, or ``0`` for no limit.

    Returns:
        Parsed ``(lon, lat)`` points from exiftool output.
    """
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
        proc = run_quiet_command(cmd)
    except (OSError, subprocess.SubprocessError):
        return []

    if proc.returncode not in (0, 1):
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

    Args:
        points: Input point sequence.
        interval_percent: Percent spacing between checkpoints.

    Returns:
        Sampled points at regular percent intervals.
    """

    if not points:
        return []
    if len(points) == 1:
        return [points[0]]

    checkpoints = list(range(0, 101, max(1, interval_percent)))
    last_idx = len(points) - 1
    indices = {round((pct / 100.0) * last_idx) for pct in checkpoints}
    return [points[idx] for idx in sorted(indices)]


def evenly_spaced_indices(total: int, sample_count: int) -> list[int]:
    """Return up to ``sample_count`` evenly spaced indices across a sequence.

    Args:
        total: Total number of items in the sequence.
        sample_count: Desired number of samples.

    Returns:
        Evenly spaced indices into the sequence.
    """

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


def aligned_point_indices(point_count: int, file_count: int) -> list[int]:
    """Align a point sequence to a file sequence.

    Args:
        point_count: Number of points available.
        file_count: Number of files to align.

    Returns:
        Point indices aligned across the file sequence.
    """
    if point_count <= 0 or file_count <= 0:
        return []
    if file_count == 1:
        return [0]

    last_point_index = point_count - 1
    return [round(index * last_point_index / (file_count - 1)) for index in range(file_count)]


__all__ = [
    "VIDEO_EXTS",
    "aligned_point_indices",
    "blocks_for_point",
    "build_block_bounds",
    "evenly_spaced_indices",
    "exiftool_points",
    "extract_sidecar_points",
    "parse_csv_points",
    "parse_folder_sidecar_points",
    "parse_gpx_points",
    "parse_kml_polygons",
    "parse_srt_points",
    "point_in_polygon",
    "polygon_bounds",
    "sample_points_at_percent_intervals",
]
