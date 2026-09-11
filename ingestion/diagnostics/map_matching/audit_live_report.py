#!/usr/bin/env python3
"""Summarize matching and geometry invariants in a generated map report."""

from __future__ import annotations

import collections
from datetime import datetime
import json
import sys
from typing import Any
from zoneinfo import ZoneInfo

from osgeo import ogr


_PACIFIC = ZoneInfo("America/Los_Angeles")


def _sets(report: dict[str, Any]) -> list[dict[str, Any]]:
    validation = report.get("set_validation")
    if isinstance(validation, dict) and isinstance(validation.get("sets"), list):
        return validation["sets"]
    for key in ("sets", "review_queue", "sorting_candidates"):
        value = report.get(key)
        if isinstance(value, list) and value and isinstance(value[0], dict):
            return value
    raise KeyError(f"could not locate report sets; keys={sorted(report)}")


def _spatial(record: dict[str, Any]) -> dict[str, Any]:
    extracted = record.get("extracted_metadata") or record.get("metadata") or {}
    return extracted.get("spatial_assignment") or record.get("spatial_assignment") or {}


def _geometry(record: dict[str, Any], location: str) -> dict[str, Any] | None:
    extracted = record.get("extracted_metadata") or record.get("metadata") or {}
    if location == "capture_geometry":
        return (extracted.get("capture_geometry") or {}).get("footprint")
    return (_spatial(record).get("boundary_fit") or {}).get("footprint")


def _finding_category(finding: dict[str, Any]) -> str | None:
    return finding.get("category") or finding.get("finding_category")


def _path(record: dict[str, Any]) -> str:
    return str(record.get("relative_set_path") or record.get("set_prefix") or "")


def _top_block(spatial: dict[str, Any]) -> tuple[str | None, int]:
    counts = spatial.get("block_counts") or {}
    if not counts:
        return None, 0
    block, count = max(counts.items(), key=lambda item: (item[1], item[0]))
    return str(block), int(count)


def _continuation_pacific_days(candidate: dict[str, Any]) -> set[str] | None:
    """Return candidate capture days, or None for ambiguous/missing timestamps."""

    days: set[str] = set()
    for contribution in candidate.get("contributions") or []:
        for key in ("first_timestamp", "last_timestamp"):
            value = contribution.get(key)
            if not value:
                return None
            timestamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=_PACIFIC)
            days.add(timestamp.astimezone(_PACIFIC).date().isoformat())
    return days or None


def main() -> int:
    report_path = sys.argv[1]
    with open(report_path, encoding="utf-8") as stream:
        report = json.load(stream)
    records = _sets(report)

    methods: collections.Counter[str] = collections.Counter()
    assignment_confidence: collections.Counter[str] = collections.Counter()
    identity_confidence: collections.Counter[str] = collections.Counter()
    completeness: collections.Counter[str] = collections.Counter()
    candidate_statuses: collections.Counter[str] = collections.Counter()
    flags: collections.Counter[str] = collections.Counter()
    findings: collections.Counter[str] = collections.Counter()
    footprint_types: collections.Counter[str] = collections.Counter()
    invalid_footprints: list[dict[str, str]] = []
    low_assigned: list[dict[str, Any]] = []
    sorted_path_conflicts: list[dict[str, Any]] = []
    no_gps_mismatches: list[dict[str, Any]] = []
    tiny: list[dict[str, Any]] = []
    continuations: list[dict[str, Any]] = []
    continuation_candidates: dict[tuple[str, ...], dict[str, Any]] = {}
    ready_below_high_identity: list[dict[str, Any]] = []
    target_sets: list[dict[str, Any]] = []

    for record in records:
        path = _path(record)
        spatial = _spatial(record)
        best_fit = spatial.get("best_fit") or {}
        candidate = record.get("sorting_candidate") or {}
        status = str(candidate.get("status") or record.get("status") or "none")
        candidate_statuses[status] += 1
        methods[str(spatial.get("assignment_method") or "none")] += 1
        assignment_confidence[str(spatial.get("assignment_confidence") or "none")] += 1
        identity_confidence[str(best_fit.get("identity_confidence") or "none")] += 1
        completeness[str(best_fit.get("coverage_completeness") or "none")] += 1

        record_flags = set(record.get("set_flags") or [])
        flags.update(record_flags)
        for finding in record.get("findings") or []:
            category = _finding_category(finding)
            if category:
                findings[category] += 1
            if category == "route_continuation_candidate":
                continuations.append({"path": path, **finding})

        extracted = record.get("extracted_metadata") or record.get("metadata") or {}
        for route_candidate in extracted.get("route_continuation_candidates") or []:
            members = tuple(route_candidate.get("member_relative_set_paths") or [])
            continuation_candidates[members] = route_candidate

        quality = record.get("set_quality") or {}
        gps_count = int(quality.get("gps_point_count") or 0)
        if ("no_gps" in record_flags) != (gps_count == 0):
            no_gps_mismatches.append(
                {"path": path, "flagged": "no_gps" in record_flags, "gps_count": gps_count}
            )
        if "tiny" in record_flags:
            tiny.append({"path": path, **quality})

        assigned = spatial.get("block_id")
        identity = str(best_fit.get("identity_confidence") or "none")
        if assigned and identity not in {"high", "none"}:
            low_assigned.append(
                {
                    "path": path,
                    "assigned": assigned,
                    "identity": identity,
                    "identity_percent": best_fit.get("identity_percent"),
                    "method": spatial.get("assignment_method"),
                }
            )
        if status == "ready" and identity not in {"high", "none"}:
            ready_below_high_identity.append(
                {
                    "path": path,
                    "candidate_block": candidate.get("block_id"),
                    "spatial_block": assigned,
                    "identity": identity,
                    "identity_percent": best_fit.get("identity_percent"),
                    "coverage_completeness": best_fit.get("coverage_completeness"),
                    "method": spatial.get("assignment_method"),
                }
            )

        if any(
            token in path
            for token in (
                "DJI_202508271641_001",
                "DJI_202605271323_002",
                "DJI_202605271529_007",
            )
        ):
            target_sets.append(
                {
                    "path": path,
                    "status": status,
                    "set_flags": sorted(record_flags),
                    "sorting_candidate": candidate,
                    "spatial_assignment": {
                        key: value for key, value in spatial.items() if key != "boundary_fit"
                    },
                }
            )

        expected = (record.get("path_metadata") or {}).get("block_id")
        top_block, top_count = _top_block(spatial)
        if expected and top_block and expected != top_block:
            sorted_path_conflicts.append(
                {
                    "path": path,
                    "path_block": expected,
                    "top_block": top_block,
                    "top_count": top_count,
                    "path_count": (spatial.get("block_counts") or {}).get(expected, 0),
                    "method": spatial.get("assignment_method"),
                }
            )

        for location in ("capture_geometry", "boundary_fit"):
            geometry = _geometry(record, location)
            if not geometry:
                continue
            geometry_type = str(geometry.get("type") or "missing")
            footprint_types[f"{location}:{geometry_type}"] += 1
            ogr_geometry = ogr.CreateGeometryFromJson(json.dumps(geometry))
            if ogr_geometry is None or not ogr_geometry.IsValid():
                invalid_footprints.append(
                    {"path": path, "location": location, "type": geometry_type}
                )

    validation_summary = report.get("set_validation") or report.get("summary") or {}
    if isinstance(validation_summary, dict):
        validation_summary = {
            key: value for key, value in validation_summary.items() if key != "sets"
        }
    continuation_days = [
        {
            "route_boundary_id": candidate.get("route_boundary_id"),
            "member_relative_set_paths": candidate.get("member_relative_set_paths"),
            "pacific_days": sorted(days) if days is not None else None,
        }
        for candidate in continuation_candidates.values()
        for days in [_continuation_pacific_days(candidate)]
    ]
    output = {
        "report_path": report_path,
        "schema_version": report.get("schema_version"),
        "set_count": len(records),
        "summary": validation_summary,
        "assignment_methods": methods,
        "assignment_confidence": assignment_confidence,
        "candidate_statuses": candidate_statuses,
        "identity_confidence": identity_confidence,
        "coverage_completeness": completeness,
        "flags": flags,
        "findings": findings,
        "footprint_types": footprint_types,
        "invalid_footprints": invalid_footprints,
        "low_or_medium_identity_assignments": low_assigned,
        "sorted_path_top_point_conflicts": sorted_path_conflicts,
        "no_gps_flag_mismatches": no_gps_mismatches,
        "tiny_sets": tiny,
        "route_continuation_findings": continuations,
        "route_continuation_candidates": list(continuation_candidates.values()),
        "route_continuation_pacific_days": continuation_days,
        "route_continuation_pacific_day_mismatches": [
            item
            for item in continuation_days
            if item["pacific_days"] is None or len(item["pacific_days"]) != 1
        ],
        "ready_below_high_identity": ready_below_high_identity,
        "target_sets": target_sets,
    }
    print(json.dumps(output, indent=2, default=dict))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
