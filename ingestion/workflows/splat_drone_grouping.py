"""Group continuous flight recordings and preserve distinct drone comparison missions."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from copy import deepcopy
from itertools import combinations
from typing import Any

from common.values.numeric_values import finite_float
from ingestion.workflows.splat_capture_planning import content_id

DEFAULT_DRONE_GROUPING_POLICY = {
    "max_mutual_overlap": 0.25,
    "min_combined_block_coverage": 0.8,
    "min_coverage_gain": 0.1,
    "max_recording_gap_seconds": 2.0,
    "max_recording_endpoint_distance_m": 10.0,
}
_REQUIRED_PARAMETERS = {
    "camera",
    "spectral_mode",
    "track_pattern",
    "gimbal_pitch_deg",
    "height_reference",
    "height_m",
    "focal_length_mm",
    "resolution",
    "fps",
}


def drone_trial_groups(
    drones: Sequence[Mapping[str, Any]],
    evidence: Sequence[Mapping[str, Any]],
    policy: Mapping[str, float],
) -> tuple[list[list[str]], list[dict[str, Any]]]:
    """Admit explicit groups only with matching settings and measured camera coverage.

    Same-flight recording continuations use timing, GPS adjacency and optical settings.
    Independent flights require coverage evidence; track buffers do not prove camera coverage.
    Require every pair in a proposed group to pass; never merge groups transitively.
    Source versions bind evidence to the exact inventory and metadata being planned.
    """
    thresholds = resolve_drone_grouping_policy(policy)
    available = {s["source_version"] for s in drones}
    reviews = []
    indexed = [(content_id(record), record) for record in evidence]
    for evidence_id, record in sorted(indexed, key=lambda item: item[0]):
        members = record.get("source_versions", [])
        reasons = _review(record, available, thresholds)
        reviews.append(
            {
                "evidence_id": evidence_id,
                "source_versions": sorted(members),
                "status": "keep_separate"
                if reasons
                else "combine_recording_continuation"
                if record.get("mode") == "recording_continuation"
                else "combine_complementary",
                "reasons": reasons,
                "evidence": deepcopy(record),
            }
        )
    accepted = [r for r in reviews if not r["reasons"]]
    # Conflicting group specifications are ambiguous, even if each is independently valid.
    memberships = Counter(v for review in accepted for v in review["source_versions"])
    for review in accepted:
        if any(memberships[v] > 1 for v in review["source_versions"]):
            review["status"] = "keep_separate"
            review["reasons"] = ["conflicting_group_membership"]
    groups = [r["source_versions"] for r in reviews if r["status"].startswith("combine_")]
    grouped = {v for group in groups for v in group}
    groups.extend([v] for v in sorted(available - grouped))
    return sorted(groups), reviews


def resolve_drone_grouping_policy(
    overrides: Mapping[str, float] | None = None,
) -> dict[str, float]:
    """Resolve independent-flight coverage and same-flight recording continuity thresholds."""
    if overrides is not None and not set(overrides) <= set(DEFAULT_DRONE_GROUPING_POLICY):
        raise ValueError("Drone grouping policy keys differ from the supported thresholds")
    result = {**DEFAULT_DRONE_GROUPING_POLICY, **(overrides or {})}
    for key, value in result.items():
        number = _nonnegative(value) if key.startswith("max_recording_") else _fraction(value)
        if number is None:
            raise ValueError(
                "Drone grouping thresholds must be finite and within their valid ranges"
            )
        result[key] = number
    return result


def _nonnegative(value):
    number = finite_float(value) if not isinstance(value, bool) else None
    return number if number is not None and number >= 0 else None


def _fraction(value):
    number = finite_float(value) if not isinstance(value, bool) else None
    return number if number is not None and 0 <= number <= 1 else None


def _review(record, available, policy):
    members = record.get("source_versions", [])
    if record.get("holds"):
        return sorted(set(record["holds"]))
    if len(members) < 2 or len(set(members)) != len(members) or not set(members) <= available:
        return ["missing_or_stale_source_versions"]
    if record.get("mode", "complementary_flights") == "recording_continuation":
        return _review_continuation(record, policy)
    if record.get("mode", "complementary_flights") != "complementary_flights":
        return ["unknown_drone_grouping_mode"]
    reasons = []
    parameters = record.get("parameters_by_source", {})
    settings = [parameters.get(v) for v in members]
    if any(
        not isinstance(p, dict)
        or not _REQUIRED_PARAMETERS <= set(p)
        or any(
            p[key] is None or p[key] == "" or p[key] == "unknown"
            for key in _REQUIRED_PARAMETERS
        )
        for p in settings
    ):
        reasons.append("capture_parameters_unconfirmed")
    elif any(p != settings[0] for p in settings[1:]):
        reasons.append("different_capture_parameters")
    if record.get("coverage_basis") != "camera_footprints" or not record.get("evidence_uri"):
        reasons.append("camera_coverage_evidence_required")
    overlaps = {}
    for pair in record.get("pair_overlaps", []):
        key = tuple(sorted(pair.get("source_versions", [])))
        value = _fraction(pair.get("intersection_over_smaller"))
        if key in overlaps:
            reasons.append("duplicate_pair_overlap")
        overlaps[key] = value
    for pair in combinations(sorted(members), 2):
        value = overlaps.get(pair)
        if value is None:
            reasons.append("pair_overlap_evidence_required")
        elif value > policy["max_mutual_overlap"]:
            reasons.append("high_mutual_overlap")
    individual = [
        _fraction(record.get("individual_block_coverage", {}).get(v)) for v in members
    ]
    combined = _fraction(record.get("combined_block_coverage"))
    if combined is None or any(v is None for v in individual):
        reasons.append("block_coverage_evidence_required")
    elif combined < max(individual) or combined > sum(individual) + 1e-9:
        reasons.append("inconsistent_block_coverage")
    elif (
        combined < policy["min_combined_block_coverage"]
        or combined - max(individual) < policy["min_coverage_gain"]
    ):
        reasons.append("insufficient_combined_coverage")
    return sorted(set(reasons))


def _review_continuation(record, policy):
    """Group consecutive files from one RGB mission, including cross-grid direction changes."""
    members = record["source_versions"]
    reasons = []
    optical_keys = {"camera", "spectral_mode", "focal_length_mm", "resolution", "fps"}
    settings = [record.get("parameters_by_source", {}).get(v) for v in members]
    if any(
        not isinstance(p, dict)
        or not optical_keys <= set(p)
        or any(p[k] is None or p[k] == "" or p[k] == "unknown" for k in optical_keys)
        for p in settings
    ):
        reasons.append("capture_parameters_unconfirmed")
    elif (
        any(
            {k: p[k] for k in optical_keys} != {k: settings[0][k] for k in optical_keys}
            for p in settings[1:]
        )
        or settings[0]["spectral_mode"] != "rgb"
    ):
        reasons.append("different_capture_parameters")
    if not record.get("flight_id") or not record.get("evidence_uri"):
        reasons.append("flight_continuity_evidence_required")
    links = record.get("recording_links", [])
    expected = set(zip(members, members[1:]))
    actual = {
        (link.get("first_source_version"), link.get("second_source_version")) for link in links
    }
    if len(links) != len(expected) or actual != expected:
        reasons.append("recording_links_required")
    for link in links:
        gap = _nonnegative(link.get("gap_seconds"))
        distance = _nonnegative(link.get("endpoint_distance_m"))
        if (
            gap is None
            or gap > policy["max_recording_gap_seconds"]
            or distance is None
            or distance > policy["max_recording_endpoint_distance_m"]
        ):
            reasons.append("recording_continuity_unconfirmed")
    return sorted(set(reasons))


def resolve_reviewed_drone_groupings(
    plan: Mapping[str, Any], registry: Mapping[str, Any]
) -> dict[str, Any]:
    """Bind reviewed flight recordings to current RGB objects, preserving stale-input holds."""
    sources: dict[frozenset[str], Any] = {}
    for source in plan["sources"]:
        if source["kind"] == "drone":
            keys = frozenset(obj["key"] for obj in source["objects"])
            sources.setdefault(keys, source)
    registry_id = None
    groups = []
    findings = []
    for flight in registry.get("flights", []):
        matched = []
        holds = []
        for recording in flight["recordings"]:
            expected = recording["objects"]
            source = sources.get(frozenset(obj["key"] for obj in expected))
            matched.append(source)
            if source is None:
                holds.append("reviewed_flight_inventory_incomplete")
            elif source["objects"] != expected:
                holds.append("reviewed_flight_inventory_changed")
        if not any(matched):
            findings.append({"flight_id": flight["flight_id"], "status": "not_present"})
            continue
        versions = [s["source_version"] for s in matched if s is not None]
        parameters = {
            s["source_version"]: recording["parameters"]
            for s, recording in zip(matched, flight["recordings"])
            if s is not None
        }
        links = []
        if not holds:
            for link in flight["recording_links"]:
                first = matched[link["first_recording_index"]]
                second = matched[link["second_recording_index"]]
                links.append(
                    {
                        "first_source_version": first["source_version"],
                        "second_source_version": second["source_version"],
                        "gap_seconds": link["gap_seconds"],
                        "endpoint_distance_m": link["endpoint_distance_m"],
                    }
                )
        if registry_id is None:
            registry_id = content_id(registry)
        group = {
            "mode": "recording_continuation",
            "flight_id": flight["flight_id"],
            "source_versions": versions,
            "parameters_by_source": parameters,
            "recording_links": links,
            "evidence_uri": flight["evidence_uri"],
            "review_registry_id": registry_id,
            "holds": sorted(set(holds)),
            "frame_selections": {
                s["source_version"]: recording["frame_selection"]
                for s, recording in zip(matched, flight["recordings"])
                if s is not None and recording.get("frame_selection")
            },
        }
        groups.append(group)
        findings.append(
            {
                "flight_id": flight["flight_id"],
                "status": "held" if holds else "bound_to_current_objects",
                "holds": group["holds"],
            }
        )
    return {"groups": groups, "findings": findings}
