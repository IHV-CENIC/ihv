"""Discover versioned video sources and same-day aerial/ground trial candidates."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import date
from hashlib import sha256
import json
from pathlib import PurePosixPath
from typing import Any

from common.values.numeric_values import finite_float
from ingestion.gps.altitude_summaries import has_only_relative_altitude_reference
from ingestion.contracts.filename_metadata import parse_filename_metadata
from ingestion.contracts.report_sets import report_capture_source, report_set_reference
from ingestion.spatial.spatial_boundary_labels import canonical_block_id, is_big_route_boundary
from ingestion.workflows.splat_i360_continuity import build_i360_continuity, i360_clips

LOW_ALTITUDE_MAX_M = 50.0


def content_id(value: Any) -> str:
    """Hash the complete JSON value in stable key order."""
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def build_splat_capture_plan(reports: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Read organized or sorted reports without inferring visual alignment.

    Keep unknown drone heights and source review findings visible as holds.
    Require a shared local capture day for every proposed aerial/ground trial.
    Deduplicate identical inventories and reject conflicting records for one source.
    """
    sources: dict[str, dict[str, Any]] = {}
    skipped = []
    for report in reports:
        bucket = str((report.get("source") or {}).get("bucket") or "")
        sorted_sets = (report.get("set_validation") or {}).get("sets", [])
        files_by_parent: dict[str, list[dict[str, Any]]] = {}
        for file in report.get("files", []):
            files_by_parent.setdefault(str(file.get("relative_parent") or ""), []).append(file)
        for item in report.get("sets", sorted_sets):
            asset_class = item.get("asset_class") or (item.get("classification") or {}).get(
                "asset_class"
            )
            if asset_class not in {"drone_rgb_video", "i360_row_video"}:
                continue
            files = item.get("files", files_by_parent.get(item.get("relative_set_path"), []))
            source, reason = _source(item, files, bucket, asset_class)
            if source is None:
                skipped.append({"set_id": report_set_reference(item), "reason": reason})
                continue
            key = source["source_id"]
            if key in sources and sources[key] != source:
                source = _reconcile_source(sources[key], source)
            sources[key] = source
    ordered = sorted(sources.values(), key=lambda s: (s["capture_date"], s["source_id"]))
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for source in ordered:
        for membership in source["block_memberships"]:
            groups[(source["capture_date"], membership["block_id"])].append(source)
    candidates = []
    for (day, block), group in sorted(groups.items()):
        drones = [s for s in group if s["kind"] == "drone"]
        ground = [s for s in group if s["kind"] == "i360"]
        if not drones or not ground:
            continue
        comparisons = [
            _extents_intersect(a["bbox"], b["bbox"]) for a in drones for b in ground
        ]
        spatial_basis = (
            "gps_extent_intersection"
            if any(value is True for value in comparisons)
            else "same_block_disjoint_gps_extents"
            if all(value is False for value in comparisons)
            else "same_block_only"
        )
        members = sorted(s["source_version"] for s in group)
        candidates.append(
            {
                "candidate_id": "splat-dual-" + content_id([day, block, members])[:24],
                "source_versions": members,
                "capture_date": day,
                "block_id": block,
                "timing_delta_days": 0,
                "spatial_basis": spatial_basis,
                "status": "awaiting_visual_alignment",
                "block_memberships": [
                    {"source_version": s["source_version"], **m}
                    for s in group
                    for m in s["block_memberships"]
                    if m["block_id"] == block
                ],
                "i360_continuity": build_i360_continuity(
                    [clip for source in ground for clip in source["i360_clips"]]
                ),
            }
        )
    candidates.sort(
        key=lambda c: (c["spatial_basis"] != "gps_extent_intersection", c["candidate_id"])
    )
    policy = {
        "version": 2,
        "drone_spectral_mode": "rgb_only",
        "max_timing_delta_days": 0,
        "require_same_canonical_block": True,
        "low_altitude_max_relative_m": LOW_ALTITUDE_MAX_M,
        "larger_timing_deltas": "disabled_until_positive_same_day_trials",
        "spatial_evidence": "candidate_selection_only",
    }
    skipped_keys = sorted({(s["set_id"], s["reason"]) for s in skipped})
    result = {
        "schema_version": 1,
        "policy": policy,
        "sources": ordered,
        "candidates": candidates,
        "skipped_sets": [{"set_id": key, "reason": reason} for key, reason in skipped_keys],
        "summary": {
            "source_count": len(ordered),
            "candidate_count": len(candidates),
            "blocked_source_count": sum(bool(s["holds"]) for s in ordered),
            "by_kind": dict(Counter(s["kind"] for s in ordered)),
        },
    }
    return {"plan_id": content_id(result), **result}


def _reconcile_source(first, second):
    """Reconcile upload and sorted views only when their object identities agree."""
    if any(first[key] != second[key] for key in ("objects", "kind", "capture_date")):
        raise ValueError("Conflicting splat source inventories: " + first["source_id"])
    first_pending = "sorted_object_readback_required" in first["holds"]
    second_pending = "sorted_object_readback_required" in second["holds"]
    first_facts = {
        key: value for key, value in first.items() if key not in {"holds", "source_version"}
    }
    second_facts = {
        key: value for key, value in second.items() if key not in {"holds", "source_version"}
    }
    if first_pending == second_pending and first_facts != second_facts:
        raise ValueError("Conflicting splat source metadata: " + first["source_id"])
    # The sorted inventory confirms the canonical keys. Workers still verify current bytes.
    result = deepcopy(second if first_pending else first)
    holds = set(first["holds"]) | set(second["holds"])
    if not first_pending or not second_pending:
        holds.discard("sorted_object_readback_required")
    if "relative_altitude_evidence_required" not in result["holds"]:
        holds.discard("relative_altitude_evidence_required")
    result["holds"] = sorted(holds)
    result.pop("source_version")
    result["source_version"] = content_id(result)
    return result


def _source(item, files, bucket, asset_class):
    """Normalize one source using existing capture-date and altitude provenance."""
    metadata = item.get("extracted_metadata") or {}
    path = item.get("path_metadata") or {}
    candidate = item.get("sorting_candidate") or {}
    days = {
        str(value)
        for value in (
            metadata.get("capture_date"),
            path.get("capture_date"),
            candidate.get("capture_date"),
        )
        if value
    }
    if len(days) != 1:
        return None, "missing_or_conflicting_capture_day"
    day = next(iter(days))
    try:
        if date.fromisoformat(day).isoformat() != day:
            return None, "invalid_capture_day"
    except ValueError:
        return None, "invalid_capture_day"
    prefix = (
        str(candidate.get("destination_prefix") or item.get("set_prefix") or "").rstrip("/")
        + "/"
    )
    if not bucket or not prefix.startswith("IHV/SORTED/") or ".." in prefix.split("/"):
        return None, "missing_canonical_sorted_source"
    if any(
        part in {"_correction_backups", "_dagster_artifacts", "derivatives"}
        for part in prefix.split("/")
    ):
        return None, "backup_or_internal_source"
    media = []
    excluded_non_rgb = []
    requires_sorted_readback = False
    camera_source = report_capture_source(item)
    normalized_files = []
    for file in files:
        key = str(file.get("key") or "")
        if file.get("role") != "media" or PurePosixPath(key).suffix.lower() not in {
            ".mp4",
            ".mov",
            ".insv",
        }:
            continue
        # Incoming reports still refer to upload keys. Bind the sorted destination.
        name = str(file.get("file_name") or PurePosixPath(key).name)
        target = key if key.startswith(prefix) else prefix + name
        naming = parse_filename_metadata(name)
        if (
            asset_class == "drone_rgb_video"
            and str(camera_source).lower() == "m3m"
            and (naming.get("camera_suffix") == "F" or naming.get("multispectral_band"))
        ):
            excluded_non_rgb.append(target)
            continue
        requires_sorted_readback = requires_sorted_readback or not key.startswith(prefix)
        media.append({"key": target, "size": file.get("size"), "etag": file.get("etag")})
        normalized_files.append({**file, "key": target})
    media.sort(key=lambda f: f["key"])
    if not media and excluded_non_rgb:
        return None, "non_rgb_drone_video"
    if not media or len({f["key"] for f in media}) != len(media):
        return None, "missing_or_duplicate_video_objects"
    holds = []
    status = candidate.get("status") or item.get("status")
    if status != "ready":
        holds.append("source_review_required")
    if any(not f["size"] or not f["etag"] for f in media):
        holds.append("source_object_identity_required")
    if requires_sorted_readback:
        holds.append("sorted_object_readback_required")
    kind = "i360" if asset_class == "i360_row_video" else "drone"
    altitude = metadata.get("altitude_summary") or {}
    if kind == "drone":
        height = finite_float(altitude.get("max_altitude_m"))
        if not has_only_relative_altitude_reference(altitude) or height is None:
            holds.append("relative_altitude_evidence_required")
        elif height >= LOW_ALTITUDE_MAX_M:
            holds.append("outside_low_altitude_trial")
    geometry = metadata.get("capture_geometry") or {}
    coordinates = metadata.get("coordinates") or metadata.get("coordinate_summary") or {}
    bbox = _bbox(geometry.get("bbox") or coordinates.get("bbox") or item.get("bbox"))
    source = {
        "source_id": f"{bucket}/{prefix}",
        "set_id": prefix.rstrip("/"),
        "bucket": bucket,
        "prefix": prefix,
        "kind": kind,
        "camera_source": camera_source,
        "spectral_mode": "rgb",
        "excluded_non_rgb_keys": sorted(excluded_non_rgb),
        "capture_date": day,
        "block_id": canonical_block_id(
            str(
                candidate.get("block_id")
                or path.get("block_id")
                or coordinates.get("block_id")
                or ""
            )
        )
        or None,
        "bbox": bbox,
        "altitude_summary": deepcopy(altitude),
        "objects": media,
        "holds": sorted(holds),
        "i360_clips": i360_clips(normalized_files) if kind == "i360" else [],
    }
    source["block_memberships"] = _block_memberships(source["block_id"], metadata)
    source["source_version"] = content_id(source)
    return source, ""


def _bbox(value):
    """Accept finite WGS84 extents, including point and line extents."""
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    numbers = [finite_float(v) for v in value]
    if any(v is None for v in numbers):
        return None
    west, south, east, north = numbers
    if not (-180 <= west <= east <= 180 and -90 <= south <= north <= 90):
        return None
    return numbers


def _extents_intersect(a, b):
    if a is None or b is None:
        return None
    return max(a[0], b[0]) <= min(a[2], b[2]) and max(a[1], b[1]) <= min(a[3], b[3])


def _block_memberships(block, metadata):
    """Retain path assignments and observed field points from partial-block flights."""
    memberships = {}
    if block and not is_big_route_boundary(block):
        memberships[block] = {"block_id": block, "basis": "canonical_path_block"}
    assignment = metadata.get("spatial_assignment") or {}
    fields = (assignment.get("boundary_fit") or {}).get("field_blocks")
    if isinstance(fields, list):
        counts = {
            str(f.get("block_id") or ""): f.get("capture_point_count_inside_boundary")
            for f in fields
            if f.get("boundary_type") == "vineyard_block"
        }
    else:
        counts = (
            assignment.get("block_counts")
            or (metadata.get("coordinate_summary") or {}).get("block_counts")
            or {}
        )
    for name, count in sorted(counts.items()):
        if not name or is_big_route_boundary(str(name)) or (finite_float(count) or 0) <= 0:
            continue
        canonical = canonical_block_id(str(name))
        memberships[canonical] = {
            "block_id": canonical,
            "basis": "path_and_observed_track_points"
            if canonical in memberships
            else "observed_track_points",
            "point_count": count,
        }
    return [memberships[key] for key in sorted(memberships)]


__all__ = ["build_splat_capture_plan", "content_id"]
