"""Unsorted S3 intake scanning and sorting-candidate planning."""

from __future__ import annotations

import csv
import io
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

from map.ingestion.metadata_report import (
    CAMERA_SUFFIX_RE,
    FILENAME_DATETIME_RE,
    MEDIA_EXTENSIONS,
    MS_BAND_RE,
    POINT_RE,
    SIDECAR_EXTENSIONS,
    TEXT_SIDECAR_EXTENSIONS,
    SidecarLoader,
    load_s3_text_object,
)
from map.ingestion.s3_scanner import (
    ObjectLister,
    SortedMediaObject,
    list_s3_objects,
    parse_s3_uri,
)

DEFAULT_UNSORTED_MEDIA_URI = "s3://ihv-cenic/IHV_UPLOAD/_unsorted/"
DEFAULT_SORTED_PREFIX = "IHV_UPLOAD/_sorted_data/BLOCKS"
REVIEW_BLOCK = "_review"
UNKNOWN_DATE = "_unknown_date"
IGNORED_OBJECT_NAMES = {".DS_Store", ".gitkeep"}
DATE_FOLDER_RE = re.compile(r"^20\d{2}[-_]\d{1,2}[-_]\d{1,2}$")
DJI_SET_RE = re.compile(r"^DJI_20\d{10}_\d{3}")
I360_CAPTURE_RE = re.compile(
    r"^(?:VID|LRV)_(?P<date>20\d{6})_(?P<time>\d{6})_\d{2}_(?P<seq>\d{3})"
)
LAT_RE = re.compile(r"\b(?:lat|latitude)\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
LON_RE = re.compile(r"\b(?:lon|lng|longitude)\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
DECIMAL_PAIR_RE = re.compile(r"(-?\d{1,3}\.\d+)[,\s]+(-?\d{1,3}\.\d+)")
GPS_SIDECAR_EXTENSIONS = {".csv", ".gpx", ".mrk", ".nav", ".obs", ".srt"}


@dataclass(frozen=True)
class UnsortedIntakeOptions:
    """Options for unsorted upload intake scanning."""

    uri: str = DEFAULT_UNSORTED_MEDIA_URI
    endpoint_url: str | None = None
    sorted_prefix: str = DEFAULT_SORTED_PREFIX
    sample_limit: int = 25
    max_sidecar_bytes: int = 64_000
    parse_sidecar_content: bool = False


def build_unsorted_media_intake_report(
    options: UnsortedIntakeOptions | None = None,
    *,
    object_lister: ObjectLister | None = None,
    sidecar_loader: SidecarLoader | None = None,
) -> dict[str, Any]:
    """Build an unsorted-media intake manifest from S3 object inventory."""

    config = options or UnsortedIntakeOptions()
    bucket, prefix = parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    lister = object_lister or list_s3_objects
    objects = [
        SortedMediaObject.from_s3_object(
            bucket=bucket,
            sorted_prefix=unsorted_prefix,
            payload=payload,
        )
        for payload in lister(bucket, unsorted_prefix, config.endpoint_url)
        if _is_intake_object(payload)
    ]
    sets = _set_records(
        bucket,
        unsorted_prefix,
        objects,
        sorted_prefix=config.sorted_prefix,
        sample_limit=config.sample_limit,
        endpoint_url=config.endpoint_url,
        max_sidecar_bytes=config.max_sidecar_bytes,
        parse_sidecar_content=config.parse_sidecar_content,
        sidecar_loader=sidecar_loader or load_s3_text_object,
    )
    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": unsorted_prefix,
            "uri": config.uri,
        },
        "summary": _summary(objects, sets),
        "sets": sets,
    }


def write_unsorted_media_intake_report(
    output_path: str | Path,
    options: UnsortedIntakeOptions | None = None,
) -> Path:
    """Generate and write an unsorted-media intake report."""

    path = Path(output_path)
    report = build_unsorted_media_intake_report(options)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _set_records(
    bucket: str,
    unsorted_prefix: str,
    objects: list[SortedMediaObject],
    *,
    sorted_prefix: str,
    sample_limit: int,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
) -> list[dict[str, Any]]:
    return [
        _set_record(
            bucket,
            unsorted_prefix,
            relative_set_path,
            members,
            sorted_prefix=sorted_prefix,
            sample_limit=sample_limit,
            endpoint_url=endpoint_url,
            max_sidecar_bytes=max_sidecar_bytes,
            parse_sidecar_content=parse_sidecar_content,
            sidecar_loader=sidecar_loader,
        )
        for relative_set_path, members in _group_objects(objects)
    ]


def _set_record(
    bucket: str,
    unsorted_prefix: str,
    relative_set_path: str,
    members: list[SortedMediaObject],
    *,
    sorted_prefix: str,
    sample_limit: int,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
) -> dict[str, Any]:
    members = sorted(members, key=lambda item: item.key)
    files = [
        _file_record(
            bucket,
            member,
            endpoint_url=endpoint_url,
            max_sidecar_bytes=max_sidecar_bytes,
            parse_sidecar_content=parse_sidecar_content,
            sidecar_loader=sidecar_loader,
        )
        for member in members
    ]
    source = _source_from_path(relative_set_path)
    set_name = _set_name(relative_set_path)
    capture = _capture_date(files, relative_set_path, members)
    classification = _classification(source, files)
    sorting_candidate = _sorting_candidate(
        bucket,
        sorted_prefix,
        block_id=None,
        capture_date=capture["capture_date"],
        source=source,
        set_name=set_name,
        classification=classification,
    )
    set_prefix = "/".join(
        part for part in (unsorted_prefix, relative_set_path.strip("/")) if part
    )
    return {
        "set_id": _set_id(source, capture["capture_date"], set_name, relative_set_path),
        "bucket": bucket,
        "set_prefix": set_prefix,
        "relative_set_path": relative_set_path,
        "object_count": len(members),
        "total_size": sum(member.size for member in members),
        "latest_modified": _latest_modified(members),
        "sample_keys": [member.key for member in members[:sample_limit]],
        "classification": classification,
        "extracted_metadata": {
            "capture_date": capture["capture_date"],
            "capture_date_source": capture["source"],
            "source": source,
            "set_name": set_name,
            "extensions": sorted({str(item["extension"]) for item in files}),
            "media_kind_counts": dict(
                sorted(Counter(str(item["media_kind"]) for item in files).items())
            ),
            "sidecar_count": sum(1 for item in files if item["role"] == "sidecar"),
            "required_tools": _required_tools(files),
            "required_extractor_packages": _required_extractor_packages(files),
            "sidecar_gps_summary": _sidecar_gps_summary(files),
            "filename_datetime_tokens": sorted(
                {
                    str(item["filename_metadata"]["date_token"])
                    for item in files
                    if item["filename_metadata"].get("date_token")
                }
            ),
            "multispectral_bands": sorted(
                {
                    str(item["filename_metadata"]["multispectral_band"])
                    for item in files
                    if item["filename_metadata"].get("multispectral_band")
                }
            ),
        },
        "sorting_candidate": sorting_candidate,
        "files": files,
    }


def _group_objects(
    objects: Iterable[SortedMediaObject],
) -> list[tuple[str, list[SortedMediaObject]]]:
    groups: dict[str, list[SortedMediaObject]] = {}
    for item in objects:
        group = _group_path(item.relative_path)
        groups.setdefault(group, []).append(item)
    return sorted(groups.items(), key=lambda item: item[0])


def _group_path(relative_path: str) -> str:
    parts = [part for part in Path(relative_path).parts if part not in {"", "."}]
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    source = parts[0].lower()
    if source == "i360" and Path(relative_path).suffix.lower() in {".insv", ".lrv"}:
        match = I360_CAPTURE_RE.match(Path(relative_path).name)
        if match:
            capture_key = (
                f"{match.group('date')}_{match.group('time')}_{match.group('seq')}"
            )
            return "/".join([*parts[:-1], capture_key])
        return relative_path
    if source in {"m3m", "mini"}:
        for index, part in enumerate(parts[1:], start=1):
            if DJI_SET_RE.match(part):
                return "/".join(parts[: index + 1])
        if "DCIM" in parts:
            dcim_index = parts.index("DCIM")
            return "/".join(parts[: min(len(parts), dcim_index + 3)])
    parent = str(Path(relative_path).parent)
    return "" if parent == "." else parent


def _file_record(
    bucket: str,
    item: SortedMediaObject,
    *,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
) -> dict[str, Any]:
    extension = Path(item.relative_path).suffix.lower()
    role = _file_role(extension)
    record = {
        "key": item.key,
        "uri": f"s3://{bucket}/{item.key}",
        "relative_path": item.relative_path,
        "file_name": Path(item.relative_path).name,
        "extension": extension,
        "role": role,
        "media_kind": _media_kind(extension),
        "size": item.size,
        "last_modified": item.last_modified,
        "etag": item.etag,
        "filename_metadata": _filename_metadata(Path(item.relative_path).name),
        "extraction_requirements": _extraction_requirements(extension, role),
    }
    if role == "sidecar" and extension in GPS_SIDECAR_EXTENSIONS:
        record["sidecar_gps_metadata"] = _sidecar_gps_metadata(
            bucket,
            item.key,
            extension,
            endpoint_url,
            max_sidecar_bytes,
            parse_sidecar_content,
            sidecar_loader,
        )
    return record


def _extraction_requirements(extension: str, role: str) -> list[dict[str, str]]:
    requirements: list[dict[str, str]] = []
    if extension in {".dng", ".jpeg", ".jpg"}:
        requirements.append(
            _extraction_requirement(
                "exiftool",
                "exiftool",
                "image EXIF/XMP metadata, capture time, GPS, camera model",
            )
        )
    if extension in {".insv", ".lrv", ".lrf", ".mov", ".mp4"}:
        requirements.extend(
            [
                _extraction_requirement(
                    "exiftool",
                    "exiftool",
                    "video container tags, capture time, GPS, camera model",
                ),
                _extraction_requirement(
                    "ffprobe",
                    "ffmpeg",
                    "video streams, duration, frame rate, codec, dimensions",
                ),
            ]
        )
    if extension in {".tif", ".tiff"}:
        requirements.extend(
            [
                _extraction_requirement(
                    "exiftool",
                    "exiftool",
                    "TIFF tags, camera metadata, capture time",
                ),
                _extraction_requirement(
                    "gdalinfo",
                    "gdal",
                    "raster CRS, transform, bounds, band count, nodata",
                ),
                _extraction_requirement(
                    "rasterio",
                    "rasterio",
                    "raster profile, bounds, band metadata, masks",
                ),
            ]
        )
    if role == "sidecar" and extension in GPS_SIDECAR_EXTENSIONS:
        requirements.append(
            _extraction_requirement(
                "sidecar_parser",
                "python",
                "GPS/timing hints from SRT, GPX, CSV, MRK, NAV, or OBS text",
            )
        )
    return requirements


def _extraction_requirement(tool: str, package: str, reason: str) -> dict[str, str]:
    return {
        "tool": tool,
        "package": package,
        "status": "planned",
        "reason": reason,
    }


def _sidecar_gps_metadata(
    bucket: str,
    key: str,
    extension: str,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
) -> dict[str, Any]:
    if not parse_sidecar_content:
        return {
            "parsed": False,
            "reason": "sidecar content parsing disabled",
            "point_count": 0,
        }
    if extension not in TEXT_SIDECAR_EXTENSIONS and extension not in GPS_SIDECAR_EXTENSIONS:
        return {
            "parsed": False,
            "reason": "unsupported sidecar text extension",
            "point_count": 0,
        }
    text = sidecar_loader(bucket, key, endpoint_url, max_sidecar_bytes)
    if text is None:
        return {
            "parsed": False,
            "reason": "not loaded or exceeded max_sidecar_bytes",
            "point_count": 0,
        }
    points = parse_sidecar_gps_points_text(text, extension)
    return _gps_summary(points, parsed=True, reason=None)


def parse_sidecar_gps_points_text(
    text: str,
    extension: str,
) -> list[tuple[float, float]]:
    """Parse GPS points from supported sidecar text into ``(lon, lat)`` pairs."""

    extension = extension.lower()
    if extension == ".csv":
        return _parse_csv_gps_points(text)
    if extension == ".gpx":
        return _parse_gpx_points(text)
    if extension == ".srt":
        return _parse_labeled_or_pair_points(text)
    if extension in {".mrk", ".nav", ".obs"}:
        return _parse_labeled_or_pair_points(text)
    return []


def _parse_csv_gps_points(text: str) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    try:
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            normalized = {
                re.sub(r"[^a-z0-9]+", "", str(key).lower()): value
                for key, value in row.items()
            }
            lat = normalized.get("lat") or normalized.get("latitude")
            lon = (
                normalized.get("lon")
                or normalized.get("lng")
                or normalized.get("long")
                or normalized.get("longitude")
            )
            point = _coerce_point(lon, lat)
            if point is not None:
                points.append(point)
    except csv.Error:
        return []
    return points


def _parse_gpx_points(text: str) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return points
    for element in root.iter():
        if _strip_namespace(element.tag) not in {"trkpt", "wpt", "rtept"}:
            continue
        point = _coerce_point(element.attrib.get("lon"), element.attrib.get("lat"))
        if point is not None:
            points.append(point)
    return points


def _parse_labeled_or_pair_points(text: str) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    pending_lat: float | None = None
    pending_lon: float | None = None
    for line in text.splitlines():
        lat_match = LAT_RE.search(line)
        lon_match = LON_RE.search(line)
        if lat_match:
            pending_lat = _coerce_float(lat_match.group(1))
        if lon_match:
            pending_lon = _coerce_float(lon_match.group(1))
        if pending_lat is not None and pending_lon is not None:
            points.append((pending_lon, pending_lat))
            pending_lat = None
            pending_lon = None
            continue
        points.extend(_points_from_decimal_pairs(line))
    return points


def _points_from_decimal_pairs(line: str) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for first, second in DECIMAL_PAIR_RE.findall(line):
        left = _coerce_float(first)
        right = _coerce_float(second)
        if left is None or right is None:
            continue
        if abs(left) <= 90 and abs(right) <= 180:
            points.append((right, left))
        elif abs(left) <= 180 and abs(right) <= 90:
            points.append((left, right))
    return points


def _coerce_point(lon: Any, lat: Any) -> tuple[float, float] | None:
    lon_value = _coerce_float(lon)
    lat_value = _coerce_float(lat)
    if lon_value is None or lat_value is None:
        return None
    if abs(lon_value) > 180 or abs(lat_value) > 90:
        return None
    return (lon_value, lat_value)


def _coerce_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def _strip_namespace(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _required_tools(files: list[Mapping[str, Any]]) -> list[str]:
    return sorted(
        {
            str(requirement["tool"])
            for item in files
            for requirement in item.get("extraction_requirements", [])
        }
    )


def _required_extractor_packages(files: list[Mapping[str, Any]]) -> list[str]:
    return sorted(
        {
            str(requirement["package"])
            for item in files
            for requirement in item.get("extraction_requirements", [])
            if requirement.get("package") != "python"
        }
    )


def _sidecar_gps_summary(files: list[Mapping[str, Any]]) -> dict[str, Any]:
    gps_records = [
        item["sidecar_gps_metadata"]
        for item in files
        if isinstance(item.get("sidecar_gps_metadata"), Mapping)
    ]
    point_count = sum(int(item.get("point_count") or 0) for item in gps_records)
    parsed_records = [item for item in gps_records if item.get("parsed")]
    first_points = [
        item.get("first_point") for item in parsed_records if item.get("first_point")
    ]
    last_points = [
        item.get("last_point") for item in parsed_records if item.get("last_point")
    ]
    return {
        "sidecar_file_count": len(gps_records),
        "parsed_sidecar_file_count": len(parsed_records),
        "point_count": point_count,
        "first_point": first_points[0] if first_points else None,
        "last_point": last_points[-1] if last_points else None,
    }


def _gps_summary(
    points: list[tuple[float, float]],
    *,
    parsed: bool,
    reason: str | None,
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "parsed": parsed,
        "point_count": len(points),
        "first_point": list(points[0]) if points else None,
        "last_point": list(points[-1]) if points else None,
    }
    if reason is not None:
        summary["reason"] = reason
    return summary


def _classification(source: str, files: list[Mapping[str, Any]]) -> dict[str, Any]:
    suffixes = {str(item["extension"]) for item in files}
    names = " ".join(str(item["file_name"]).lower() for item in files)
    reasons: list[str] = []
    if suffixes & {".insv", ".lrv"}:
        return _classification_record("i360_row_video", "i360", "high", reasons)
    if suffixes & {".ply", ".las", ".laz", ".splat", ".ksplat"}:
        return _classification_record("derived_3d_asset", "3d", "high", reasons)
    if source == "m3m" and suffixes & {".tif", ".tiff"} and _has_multispectral_hint(names):
        return _classification_record("drone_multispectral", "multispectral", "high", reasons)
    if suffixes & {".mp4", ".mov"}:
        confidence = "medium" if source in {"m3m", "mini"} else "needs_review"
        if confidence == "needs_review":
            reasons.append("video source could not be confidently assigned")
        return _classification_record("drone_rgb_video", "video", confidence, reasons)
    if suffixes & {".jpg", ".jpeg", ".dng", ".tif", ".tiff"}:
        confidence = "medium" if source in {"m3m", "mini"} else "needs_review"
        if confidence == "needs_review":
            reasons.append("image source could not be confidently assigned")
        return _classification_record("drone_rgb_image", "rgb", confidence, reasons)
    reasons.append("could not classify unsorted media set from source or file extensions")
    return _classification_record("drone_rgb_image", "rgb", "needs_review", reasons)


def _classification_record(
    asset_class: str,
    modality: str,
    confidence: str,
    reasons: list[str],
) -> dict[str, Any]:
    return {
        "asset_class": asset_class,
        "modality": modality,
        "confidence": confidence,
        "reasons": reasons,
    }


def _sorting_candidate(
    bucket: str,
    sorted_prefix: str,
    *,
    block_id: str | None,
    capture_date: str | None,
    source: str,
    set_name: str,
    classification: Mapping[str, Any],
) -> dict[str, Any]:
    reasons = list(classification.get("reasons") or [])
    if block_id is None:
        reasons.append("block assignment requires GPS/GIS classification")
    if capture_date is None:
        reasons.append("capture date requires metadata extraction or review")
    status = (
        "needs_review"
        if reasons or classification.get("confidence") == "needs_review"
        else "ready"
    )
    block_segment = _segment(block_id or REVIEW_BLOCK)
    date_segment = _segment(capture_date or UNKNOWN_DATE)
    source_segment = _segment(source)
    set_segment = _segment(set_name)
    destination_prefix = (
        f"{sorted_prefix.strip('/')}/{block_segment}/{date_segment}/"
        f"{source_segment}/{set_segment}/"
    )
    return {
        "status": status,
        "destination_prefix": destination_prefix,
        "destination_uri": f"s3://{bucket}/{destination_prefix}",
        "block_id": block_id,
        "capture_date": capture_date,
        "source": source,
        "set_name": set_name,
        "reasons": reasons,
    }


def _capture_date(
    files: list[Mapping[str, Any]],
    relative_set_path: str,
    members: list[SortedMediaObject],
) -> dict[str, str | None]:
    folder_date = _date_from_path(relative_set_path)
    if folder_date:
        return {"capture_date": folder_date, "source": "path"}
    filename_dates = [
        _date_from_filename_metadata(item["filename_metadata"])
        for item in files
        if item["filename_metadata"].get("date_token")
    ]
    filename_dates = [item for item in filename_dates if item is not None]
    if filename_dates:
        return {"capture_date": sorted(filename_dates)[0], "source": "filename"}
    latest = _latest_modified(members)
    if latest:
        return {"capture_date": latest[:10], "source": "s3_last_modified"}
    return {"capture_date": None, "source": None}


def _date_from_path(relative_set_path: str) -> str | None:
    for part in Path(relative_set_path).parts:
        if DATE_FOLDER_RE.match(part):
            fields = re.split(r"[-_]", part)
            return f"{int(fields[0]):04d}-{int(fields[1]):02d}-{int(fields[2]):02d}"
    return None


def _date_from_filename_metadata(metadata: Mapping[str, Any]) -> str | None:
    token = metadata.get("date_token")
    if token is None:
        return None
    text = str(token)
    return f"{text[:4]}-{text[4:6]}-{text[6:8]}"


def _filename_metadata(file_name: str) -> dict[str, Any]:
    match = FILENAME_DATETIME_RE.search(file_name)
    metadata: dict[str, Any] = {}
    if match:
        metadata["date_token"] = match.group("date")
        metadata["time_token"] = match.group("time")
    point = POINT_RE.search(file_name)
    if point:
        metadata["point_index"] = int(point.group("point"))
    band = MS_BAND_RE.search(file_name)
    if band:
        metadata["multispectral_band"] = band.group("band").upper()
    camera = CAMERA_SUFFIX_RE.search(file_name)
    if camera:
        metadata["camera_suffix"] = camera.group("camera").upper()
    return metadata


def _source_from_path(relative_set_path: str) -> str:
    parts = [part for part in Path(relative_set_path).parts if part not in {"", "."}]
    if not parts:
        return "unknown"
    first = parts[0].lower()
    if first in {"i360", "m3m", "mini"}:
        return first
    return "unknown"


def _set_name(relative_set_path: str) -> str:
    name = Path(relative_set_path).name
    return name or "unknown"


def _set_id(
    source: str,
    capture_date: str | None,
    set_name: str,
    relative_set_path: str,
) -> str:
    base = "-".join([source or "unknown", capture_date or "unknown-date", set_name])
    slug = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")
    if slug:
        return slug
    return re.sub(r"[^a-z0-9]+", "-", relative_set_path.lower()).strip("-") or "unsorted-set"


def _latest_modified(members: Iterable[SortedMediaObject]) -> str | None:
    return max((item.last_modified for item in members if item.last_modified), default=None)


def _has_multispectral_hint(names: str) -> bool:
    return any(token in names for token in ("_ms_", "_nir", "_re", "multispectral"))


def _summary(
    objects: list[SortedMediaObject],
    sets: list[Mapping[str, Any]],
) -> dict[str, Any]:
    by_status = Counter(str(item["sorting_candidate"]["status"]) for item in sets)
    by_asset_class = Counter(str(item["classification"]["asset_class"]) for item in sets)
    return {
        "object_count": len(objects),
        "total_size": sum(item.size for item in objects),
        "set_count": len(sets),
        "by_sorting_status": dict(sorted(by_status.items())),
        "by_asset_class": dict(sorted(by_asset_class.items())),
    }


def _is_intake_object(payload: Mapping[str, Any]) -> bool:
    key = str(payload.get("Key") or "").strip("/")
    if not key:
        return False
    return Path(key).name not in IGNORED_OBJECT_NAMES


def _file_role(extension: str) -> str:
    if extension in MEDIA_EXTENSIONS or extension in {".lrf"}:
        return "media"
    if extension in SIDECAR_EXTENSIONS or extension in {".scr", ".thm"}:
        return "sidecar"
    return "other"


def _media_kind(extension: str) -> str:
    if extension in {".insv", ".lrv", ".lrf", ".mov", ".mp4"}:
        return "video"
    if extension in {".dng", ".jpeg", ".jpg"}:
        return "image"
    if extension in {".tif", ".tiff"}:
        return "raster"
    if extension == ".ply":
        return "point_cloud"
    return "metadata"


def _segment(value: str) -> str:
    clean = re.sub(r"[^\w.-]+", "_", value.strip())
    clean = clean.strip(".")
    return clean or "unknown"
