"""Project ingestion metadata into one GPS gallery record per physical capture."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
import hashlib
import math
from typing import Any, Mapping

from ingestion.report_sets import report_capture_source
from ingestion.capture_date_scope import (
    capture_date_from_prefix,
    same_date_capture_files,
)
from ingestion.sorted_paths import parse_sorted_set_path

_SOURCES = {"m3m", "mini", "i360"}


def _valid(point: Any) -> bool:
    """Accept finite geographic coordinates, excluding the empty GPS sentinel."""
    return (
        isinstance(point, (list, tuple))
        and len(point) >= 2
        and all(isinstance(v, (int, float)) and math.isfinite(v) for v in point[:2])
        and -180 <= point[0] <= 180
        and -90 <= point[1] <= 90
        and tuple(point[:2]) != (0, 0)
    )


def _tracks(files: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Keep file and GPS provenance separate, retaining sampled track endpoints."""
    result = []
    for file in sorted(files, key=lambda row: row.get("file_name", "")):
        for kind in ("sidecar", "embedded"):
            metadata = file.get(f"{kind}_gps_metadata") or {}
            points = [p[:2] for p in metadata.get("points", []) if _valid(p)]
            if not points:
                points = [
                    sample["point"][:2]
                    for sample in metadata.get("gps_samples", [])
                    if _valid(sample.get("point"))
                ]
            if (
                not points
                and metadata.get("point_count") == 1
                and _valid(metadata.get("first_point"))
            ):
                points = [metadata["first_point"][:2]]
            if not points:
                continue
            sample = points[:: max(1, math.ceil(len(points) / 2000))]
            if sample[-1] != points[-1]:
                sample.append(points[-1])
            result.append({"file": file.get("file_name"), "kind": kind, "points": sample})
    return result


def _record(
    row: Mapping[str, Any], files: list[dict[str, Any]], state: str
) -> dict[str, Any] | None:
    """Project a capture without inferring a route from disconnected summary geometry."""
    source = report_capture_source(row)
    path = str(row.get("set_prefix") or "").rstrip("/")
    if source not in _SOURCES or not path or "/_correction_backups/" in path:
        return None
    extracted = row.get("extracted_metadata") or {}
    metadata = row.get("path_metadata") or {}
    capture_date = extracted.get("capture_date") or metadata.get("capture_date")
    if source in {"m3m", "mini"} and path.rsplit("/", 1)[-1].startswith("DJI_"):
        capture_date = capture_date_from_prefix(path) or capture_date
    tracks = _tracks(same_date_capture_files(files, path, capture_date=capture_date))
    return {
        "id": hashlib.sha256(path.encode()).hexdigest()[:16],
        "source": source,
        "state": state,
        "path": path,
        "name": extracted.get("set_name")
        or metadata.get("set_name")
        or path.rsplit("/", 1)[-1],
        "date": capture_date or "Unknown",
        "files": len(files),
        "current_block": metadata.get("block_id"),
        "current_route": metadata.get("route_boundary_id"),
        "tracks": tracks,
        "gps_status": "available" if tracks else "not_available_in_reports",
    }


def gallery_records(report: Mapping[str, Any], state: str) -> list[dict[str, Any]]:
    """Split grouped sorted reports into physical paths and project unsorted records."""
    records = []
    if state == "sorted":
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for file in report.get("files", []):
            groups[file["key"].rsplit("/", 1)[0]].append(file)
        for path, files in groups.items():
            if "/_correction_backups/" in path:
                continue
            parsed = parse_sorted_set_path(path.removeprefix("IHV/SORTED/"))
            row = {
                "set_prefix": path,
                "path_metadata": {
                    "source": parsed.source,
                    "block_id": parsed.block_id,
                    "route_boundary_id": parsed.route_boundary_id,
                    "capture_date": parsed.capture_date,
                    "set_name": parsed.set_name,
                },
            }
            record = _record(row, files, state)
            if record:
                records.append(record)
    elif state == "unsorted":
        for row in report.get("sets", []):
            record = _record(row, row.get("files", []), state)
            if record:
                records.append(record)
    else:
        raise ValueError("Gallery report state must be sorted or unsorted")
    return records


def merge_gallery_entries(
    existing: list[dict[str, Any]],
    updates: list[dict[str, Any]],
    *,
    replace_state: str | None = None,
    observed_at: str = "",
    watermarks: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Keep newer observations when an older partial or full inventory arrives late."""
    by_id = {
        row["id"]: row
        for row in existing
        if row["state"] != replace_state or row.get("observed_at", "") > observed_at
    }
    for row in updates:
        previous = by_id.get(row["id"], {})
        watermark = (watermarks or {}).get(row["state"], "")
        if observed_at >= max(previous.get("observed_at", ""), watermark):
            by_id[row["id"]] = row
    return sorted(by_id.values(), key=lambda row: (row["date"], row["path"]), reverse=True)


def deferred_gallery_records(objects: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Include current deferred captures without assigning a location."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in objects:
        key = item["Key"]
        parts = key.split("/")
        if (
            len(parts) < 7
            or parts[:3] != ["IHV_UPLOAD", "_unsorted", "NO_GPS"]
            or parts[4].lower() not in _SOURCES
            or not parts[-1]
            or parts[-1] == ".DS_Store"
            or parts[-1].startswith("._")
        ):
            continue
        groups["/".join(parts[:6])].append(dict(item))
    return [
        {
            "id": hashlib.sha256(path.encode()).hexdigest()[:16],
            "source": path.split("/")[4].lower(),
            "state": "NO_GPS",
            "path": path,
            "name": path.split("/")[-1],
            "date": path.split("/")[3],
            "files": len(files),
            "current_block": None,
            "current_route": None,
            "tracks": [],
            "gps_status": "deferred_no_gps",
        }
        for path, files in groups.items()
    ]
