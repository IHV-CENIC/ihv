"""Evaluate contiguous survey contributions and retain their native selection evidence.

Discovery supplies ordered groups for one date and area. This owner keeps temporal checks,
measured union policy, native selection construction, group errors and ranking together.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
import math
from typing import Any

AreaMeasure = Callable[
    [Sequence[Mapping[str, Any]], Sequence[Mapping[str, Any]]], Mapping[str, Any] | None
]


@dataclass(frozen=True)
class SurveyContribution:
    """Borrow one physical source, its selected families and its area footprint.

    The record fixes the intermediate shape. Nested values keep their existing mutable
    identities; construction performs no validation, copying or normalization.
    """

    source: Mapping[str, Any]
    families: Sequence[Mapping[str, Any]]
    footprint: Mapping[str, Any]


@dataclass(frozen=True)
class SurveyGroupSelection:
    """Return the chosen serialized candidate and ordered group hold records.

    Candidate dictionaries retain the planner's existing wire shape. Held rows stay mutable
    and owned by this result until discovery appends them to its full report.
    """

    candidate: dict[str, Any] | None
    held: list[dict[str, Any]]


def select_survey_group(
    day: str,
    groups: Sequence[Sequence[SurveyContribution]],
    area: Mapping[str, Any],
    fields: Sequence[Mapping[str, Any]],
    *,
    measure: AreaMeasure,
) -> SurveyGroupSelection:
    """Select the strongest qualified contribution group for one date and area.

    Args:
        day: Discovery's date key for caught errors and noncontiguous holds.
        groups: Ordered contiguous groups already assembled for that date and area.
        area: Route boundary whose union estimate ranks qualified candidates.
        fields: Physical field boundaries in discovery's stable measurement order.
        measure: Existing projected-union adapter, called in its original order.

    Returns:
        The chosen native selection, if any, plus ordered group holds. Selection
        dictionaries preserve their selective copies and borrowed evidence references.

    Raises:
        ValueError: If final ranking finds an invalid retained route ratio.
        KeyError: If final ranking lacks required selection fields.
        Exception: If measurement fails outside the caught per-group source-error set.
    """
    held: list[dict[str, Any]] = []
    choices = []
    for group in groups:
        try:
            result = _candidate(group, area, fields, measure, held)
            if result:
                choices.append(result)
        except (ValueError, KeyError, TypeError) as exc:
            held.append(
                dict(
                    capture_date=day,
                    area_name=area["boundary_name"],
                    reason="area_selection_invalid",
                    detail=str(exc)[:200],
                )
            )
    if choices:
        choices.sort(
            key=lambda c: (
                _ratio(c["selection"]["route_estimate"]["union"]),
                len(c["selection"]["eligible_block_estimates"]),
                c["selection"]["members"][-1]["last_exposure_utc"],
            ),
            reverse=True,
        )
        held.extend(
            dict(
                capture_date=day,
                area_name=area["boundary_name"],
                reason="additional_noncontiguous_contribution",
                source_inputs=c["source_inputs"],
            )
            for c in choices[1:]
        )
    return SurveyGroupSelection(choices[0] if choices else None, held)


def _ratio(value: Mapping[str, Any] | None) -> float:
    """Reject incomplete or nonfinite area results before selecting captures."""
    ratio = (value or {}).get("ratio")
    if (
        not isinstance(ratio, (int, float))
        or isinstance(ratio, bool)
        or not math.isfinite(ratio)
        or not 0 <= ratio <= 1
    ):
        raise ValueError("A complete finite union measurement is required")
    return float(ratio)


def _family_header_review(source: Mapping[str, Any]) -> dict[str, Any]:
    """Bind the family header count while retaining the complete camera review.

    Companion camera views and a left-out last RGB-only capture count as reviewed headers, but
    not as family images.
    """
    quality: dict[str, Any] = deepcopy(source["summary"])
    excluded = {
        field: source.get(field) or []
        for field in ("excluded_auxiliary_images", "excluded_trailing_rgb_images")
    }
    images = [image for field_images in excluded.values() for image in field_images]
    if images:
        family_objects = source["source_objects"]
        keys = {image["key"] for image in images}
        total = quality["native_headers_checked"]
        if (
            type(total) is not int
            or len(keys) != len(images)
            or any(image["key"] in keys for image in family_objects)
            or total != len(family_objects) + len(images)
        ):
            raise ValueError("Excluded header count differs from the native review")
        quality.update(
            native_headers_checked=len(family_objects),
            total_native_headers_checked=total,
            **{field: deepcopy(value) for field, value in excluded.items() if value},
        )
    return quality


def _candidate(
    group: Sequence[SurveyContribution],
    area: Mapping[str, Any],
    fields: Sequence[Mapping[str, Any]],
    measure: AreaMeasure,
    held: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Measure one contiguous group's union before constructing any native selection."""
    for previous, current in zip(group, group[1:]):
        if previous.families[-1]["captured_at"] >= current.families[0]["captured_at"]:
            a, b = (
                set(previous.source.get("camera_serials") or []),
                set(current.source.get("camera_serials") or []),
            )
            if not a or not b or a.intersection(b):
                held.append(
                    dict(
                        area_name=area["boundary_name"],
                        reason="overlapping_capture_times",
                        sources=[p.source["capture"] for p in group],
                    )
                )
                return None
    footprints = [p.footprint for p in group]
    route = measure(footprints, [area["geometry"]])
    _ratio(route)
    individual = [dict(measure([p.footprint], [area["geometry"]]) or {}) for p in group]
    for left in range(len(group)):
        for right in range(left + 1, len(group)):
            left_ratio, right_ratio = (_ratio(individual[left]), _ratio(individual[right]))
            pair = _ratio(measure([footprints[left], footprints[right]], [area["geometry"]]))
            overlap = (
                max(0.0, left_ratio + right_ratio - pair) / min(left_ratio, right_ratio)
                if min(left_ratio, right_ratio) > 0
                else 0.0
            )
            if overlap >= 0.8:
                held.append(
                    dict(
                        capture_date=group[0].source["capture_date"],
                        area_name=area["boundary_name"],
                        reason="possible_repeated_attempt",
                        sources=[
                            group[left].source["capture"],
                            group[right].source["capture"],
                        ],
                        smaller_contribution_overlap=overlap,
                        union=dict(route or {}),
                    )
                )
                return None
    estimates = []
    field_measurements = []
    for field in fields:
        union = measure(footprints, [field["geometry"]])
        field_measurements.append(
            dict(boundary_name=field["boundary_name"], union=dict(union or {}))
        )
        if _ratio(union) > 0.95:
            estimates.append(
                dict(
                    boundary_type="vineyard_block",
                    boundary_name=field["boundary_name"],
                    union=dict(union or {}),
                )
            )
    if not estimates:
        held.append(
            dict(
                capture_date=group[0].source["capture_date"],
                area_name=area["boundary_name"],
                reason="insufficient_field_union_coverage",
                sources=[part.source["capture"] for part in group],
                route_union=dict(route or {}),
                fields=field_measurements,
            )
        )
        return None
    families: list[Mapping[str, Any]]
    objects, families, members, inputs, headers = ([], [], [], [], {})
    for part in group:
        source = part.source
        name = source["capture"]
        keys = {key for f in part.families for key in f["image_keys"]}
        selected = [deepcopy(o) for o in source["source_objects"] if o["key"] in keys]
        objects.extend(selected)
        families.extend(deepcopy(part.families))
        members.append(
            dict(
                source_id=name,
                source_prefix=source["prefix"],
                source_inventory_sha256=source["inventory_sha256"],
                first_exposure_id=part.families[0]["exposure_id"],
                last_exposure_id=part.families[-1]["exposure_id"],
                first_exposure_utc=part.families[0]["captured_at"],
                last_exposure_utc=part.families[-1]["captured_at"],
                footprint=part.footprint,
            )
        )
        inputs.append(
            dict(
                source=name,
                set_prefix=source["prefix"],
                capture_date=source["capture_date"],
                source_manifest_sha256=source["inventory_sha256"],
                selected_native_images=len(selected),
                source_native_image_count=len(source["source_objects"]),
                dataset_id=source["dataset_id"],
            )
        )
        headers[name] = _family_header_review(source)
    points = [f["position"] for f in families]
    selection = dict(
        schema_version=1,
        area_name=area["boundary_name"],
        capture_date=group[0].source["capture_date"],
        members=members,
        source_objects=objects,
        families=families,
        family_count=len(families),
        native_image_count=len(objects),
        spectral_image_count=4 * len(families),
        route_estimate=dict(union=dict(route or {}), individual=individual),
        eligible_block_estimates=estimates,
        coverage_basis="segmented_camera_center_union_estimate",
        capture_geometry=dict(
            point_count=len(points),
            bbox=[
                min((p[0] for p in points)),
                min((p[1] for p in points)),
                max((p[0] for p in points)),
                max((p[1] for p in points)),
            ],
            capture_path={"type": "LineString", "coordinates": points},
        ),
    )
    return dict(selection=selection, source_inputs=inputs, header_sources=headers)


__all__ = [
    "AreaMeasure",
    "SurveyContribution",
    "SurveyGroupSelection",
    "select_survey_group",
]
