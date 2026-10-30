"""Assemble clear same-day Big surveys and retain unresolved contribution evidence."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import PurePosixPath
import re
from typing import Any

from ingestion.capture_area_partitions import (
    CaptureFamily,
    CaptureSource,
    plan_capture_area_partitions,
)
from ingestion.spatial_footprint_geometry import (
    build_convex_footprint_segments,
    footprint_geojson,
)

AreaMeasure = Callable[
    [Sequence[Mapping[str, Any]], Sequence[Mapping[str, Any]]], Mapping[str, Any] | None
]


def survey_boundary_revision(boundaries: Sequence[Mapping[str, Any]]) -> str:
    """Bind only typed boundary identities, names and actual polygon geometry."""
    rows = [
        {key: b[key] for key in ("boundary_id", "boundary_type", "boundary_name", "geometry")}
        for b in sorted(boundaries, key=lambda b: str(b["boundary_id"]))
    ]
    return sha256(
        json.dumps(rows, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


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


def _content_identity(source: Mapping[str, Any]) -> str:
    """Compare actual image bindings and native families across physical copies."""
    images = [
        {
            "name": PurePosixPath(o["key"]).name,
            **{k: o[k] for k in ("size", "etag", "header_sha256")},
        }
        for o in source["source_objects"]
    ]
    families = [
        {k: f[k] for k in ("capture_uuid", "position", "captured_at")}
        for f in source["families"]
    ]
    return sha256(
        json.dumps(
            [sorted(images, key=lambda o: o["name"]), families], sort_keys=True
        ).encode()
    ).hexdigest()


def _deduplicate(
    sources: Sequence[Mapping[str, Any]], held: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Choose an identical physical copy or retain an explicit identity conflict."""
    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for source in sources:
        groups[str(source["capture"])].append(source)
    result = []
    for name, copies in sorted(groups.items()):
        absent = [c for c in copies if c.get("status") == "absent"]
        present = [c for c in copies if c.get("status") != "absent"]
        if absent and present:
            held.extend(
                dict(capture=name, source_prefix=c["prefix"], reason="absent_physical_copy")
                for c in absent
            )
            copies = present
        if len(copies) == 1:
            result.append(dict(copies[0]))
            continue
        if (
            all(c.get("status") == "qualified" for c in copies)
            and len({_content_identity(c) for c in copies}) == 1
        ):
            ordered = sorted(
                copies,
                key=lambda c: (
                    not str(c["prefix"]).startswith("IHV/SORTED/"),
                    str(c["prefix"]),
                ),
            )
            result.append(dict(ordered[0]))
            held.extend(
                dict(source_prefix=c["prefix"], capture=name, reason="duplicate_physical_copy")
                for c in ordered[1:]
            )
        else:
            result.append(dict(copies[0], status="held"))
            held.append(
                dict(
                    capture=name,
                    reason="conflicting_capture_identity",
                    source_prefixes=[c["prefix"] for c in copies],
                )
            )
    return result


def _area_source(
    source: Mapping[str, Any],
    area: str,
    assignments: Mapping[tuple[str, str], str | None],
    held: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Retain one unambiguous area visit plus its intervening whole-family context."""
    visits: list[dict[str, Any]] = []
    families = source["families"]
    for index, family in enumerate(families):
        label = assignments.get((source["capture"], family["capture_uuid"]))
        if label is None:
            continue
        if visits and visits[-1]["area"] == label:
            visits[-1]["indexes"].append(index)
        else:
            visits.append(dict(area=label, indexes=[index]))
    strong: list[dict[str, Any]] = []
    for visit in visits:
        if len(visit["indexes"]) < 3:
            continue
        if strong and strong[-1]["area"] == visit["area"]:
            strong[-1]["indexes"].extend(visit["indexes"])
        else:
            strong.append(deepcopy(visit))
    matches = [v for v in strong if v["area"] == area]
    if len(matches) > 1:
        held.append(
            dict(capture=source["capture"], area_name=area, reason="interleaved_area_visits")
        )
        return None
    if not matches:
        if any(v["area"] == area for v in visits):
            held.append(
                dict(
                    capture=source["capture"],
                    area_name=area,
                    reason="insufficient_area_families",
                    minimum_families=3,
                )
            )
        return None
    first, last = min(matches[0]["indexes"]), max(matches[0]["indexes"])
    chosen = families[first : last + 1]
    ranges: list[list[Mapping[str, Any]]] = []
    for family in chosen:
        if ranges and family["exposure_id"] == ranges[-1][-1]["exposure_id"] + 1:
            ranges[-1].append(family)
        else:
            ranges.append([family])
    polygons = []
    for segment in ranges:
        if len(segment) < 3:
            continue
        shapes, _ = build_convex_footprint_segments([tuple(f["position"]) for f in segment])
        polygons.extend(shapes)
    if not polygons:
        held.append(
            dict(
                capture=source["capture"],
                area_name=area,
                reason="insufficient_contiguous_footprint_evidence",
            )
        )
        return None
    return dict(source=source, families=chosen, footprint=footprint_geojson(polygons))


def _candidate(
    group: Sequence[Mapping[str, Any]],
    area: Mapping[str, Any],
    fields: Sequence[Mapping[str, Any]],
    measure: AreaMeasure,
    held: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Measure one contiguous group's union before constructing any native selection."""
    for previous, current in zip(group, group[1:]):
        if previous["families"][-1]["captured_at"] >= current["families"][0]["captured_at"]:
            a, b = (
                set(previous["source"].get("camera_serials") or []),
                set(current["source"].get("camera_serials") or []),
            )
            if not a or not b or a.intersection(b):
                held.append(
                    dict(
                        area_name=area["boundary_name"],
                        reason="overlapping_capture_times",
                        sources=[p["source"]["capture"] for p in group],
                    )
                )
                return None
    footprints = [p["footprint"] for p in group]
    route = measure(footprints, [area["geometry"]])
    _ratio(route)
    individual = [dict(measure([p["footprint"]], [area["geometry"]]) or {}) for p in group]
    for left in range(len(group)):
        for right in range(left + 1, len(group)):
            left_ratio, right_ratio = _ratio(individual[left]), _ratio(individual[right])
            pair = _ratio(measure([footprints[left], footprints[right]], [area["geometry"]]))
            overlap = (
                max(0.0, left_ratio + right_ratio - pair) / min(left_ratio, right_ratio)
                if min(left_ratio, right_ratio) > 0
                else 0.0
            )
            if overlap >= 0.8:
                held.append(
                    dict(
                        capture_date=group[0]["source"]["capture_date"],
                        area_name=area["boundary_name"],
                        reason="possible_repeated_attempt",
                        sources=[
                            group[left]["source"]["capture"],
                            group[right]["source"]["capture"],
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
                capture_date=group[0]["source"]["capture_date"],
                area_name=area["boundary_name"],
                reason="insufficient_field_union_coverage",
                sources=[part["source"]["capture"] for part in group],
                route_union=dict(route or {}),
                fields=field_measurements,
            )
        )
        return None
    objects, families, members, inputs, headers = [], [], [], [], {}
    for part in group:
        source = part["source"]
        name = source["capture"]
        keys = {key for f in part["families"] for key in f["image_keys"]}
        selected = [deepcopy(o) for o in source["source_objects"] if o["key"] in keys]
        objects.extend(selected)
        families.extend(deepcopy(part["families"]))
        members.append(
            dict(
                source_id=name,
                source_prefix=source["prefix"],
                source_inventory_sha256=source["inventory_sha256"],
                first_exposure_id=part["families"][0]["exposure_id"],
                last_exposure_id=part["families"][-1]["exposure_id"],
                first_exposure_utc=part["families"][0]["captured_at"],
                last_exposure_utc=part["families"][-1]["captured_at"],
                footprint=part["footprint"],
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
        headers[name] = deepcopy(source["summary"])
    points = [f["position"] for f in families]
    selection = dict(
        schema_version=1,
        area_name=area["boundary_name"],
        capture_date=group[0]["source"]["capture_date"],
        members=members,
        source_objects=objects,
        families=families,
        family_count=len(families),
        native_image_count=len(objects),
        spectral_image_count=4 * len(families),
        route_estimate=dict(
            union=dict(route or {}),
            individual=individual,
        ),
        eligible_block_estimates=estimates,
        coverage_basis="segmented_camera_center_union_estimate",
        capture_geometry=dict(
            point_count=len(points),
            bbox=[
                min(p[0] for p in points),
                min(p[1] for p in points),
                max(p[0] for p in points),
                max(p[1] for p in points),
            ],
            capture_path={"type": "LineString", "coordinates": points},
        ),
    )
    return dict(selection=selection, source_inputs=inputs, header_sources=headers)


def discover_survey_area_candidates(
    sources: Sequence[Mapping[str, Any]],
    boundaries: Sequence[Mapping[str, Any]],
    *,
    measure: AreaMeasure,
) -> dict[str, Any]:
    """Select one clear contiguous contribution group per date and Big.

    Union measurements come from the existing projected area owner. Unknown captures break
    groups. Repeated area visits remain held. Other dates and areas continue independently.
    """
    held: list[dict[str, Any]] = []
    unique = _deduplicate(sources, held)
    held.extend(
        dict(
            capture=s["capture"],
            source_prefix=s["prefix"],
            reason="source_not_qualified",
            source_status=s.get("status"),
            detail=s.get("reason"),
        )
        for s in unique
        if s.get("status") != "qualified"
    )
    areas = sorted(
        [
            b
            for b in boundaries
            if b["boundary_type"] == "ugcs_route_boundary"
            and re.fullmatch(r"Big [1-4]/Still boundary", str(b["boundary_name"]))
        ],
        key=lambda b: str(b["boundary_name"]),
    )
    fields = sorted(
        [b for b in boundaries if b["boundary_type"] == "vineyard_block"],
        key=lambda b: str(b["boundary_id"]),
    )
    by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for source in unique:
        day = (
            source.get("capture_date")
            or f"{source['capture'][4:8]}-{source['capture'][8:10]}-{source['capture'][10:12]}"
        )
        by_day[str(day)].append(source)
    candidates = []
    for day, sequence in sorted(by_day.items()):
        sequence.sort(key=lambda source: str(source["capture"]))
        qualified = [source for source in sequence if source.get("status") == "qualified"]
        if not qualified:
            continue
        native = []
        for source in qualified:
            objects = {o["key"]: o for o in source["source_objects"]}
            native.append(
                CaptureSource(
                    source_id=source["capture"],
                    capture_date=day,
                    capture_profile="m3m-nadir-four-band",
                    families=tuple(
                        CaptureFamily(
                            family_id=f["capture_uuid"],
                            sequence=f["exposure_id"],
                            captured_at=datetime.fromisoformat(f["captured_at"]),
                            position=tuple(f["position"]),
                            images=tuple((objects[k]["band"], k) for k in f["image_keys"]),
                        )
                        for f in source["families"]
                    ),
                )
            )
        ledger = plan_capture_area_partitions(
            native, {a["boundary_name"]: a["geometry"] for a in areas}
        )
        assignments = {
            tuple(row["family_ref"]): row["area_ids"][0]
            if row["assignment_status"] == "candidate" and len(row["area_ids"]) == 1
            else None
            for row in ledger["families"]
        }
        for area in areas:
            groups: list[list[dict[str, Any]]] = []
            current: list[dict[str, Any]] = []
            for source in sequence:
                part = (
                    _area_source(source, area["boundary_name"], assignments, held)
                    if source.get("status") == "qualified"
                    else None
                )
                if part is None:
                    if current:
                        groups.append(current)
                        current = []
                else:
                    current.append(part)
            if current:
                groups.append(current)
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
                candidates.append(choices[0])
                held.extend(
                    dict(
                        capture_date=day,
                        area_name=area["boundary_name"],
                        reason="additional_noncontiguous_contribution",
                        source_inputs=c["source_inputs"],
                    )
                    for c in choices[1:]
                )
    return dict(
        candidates=candidates,
        held=held,
        boundary_revision=survey_boundary_revision(boundaries),
    )


__all__ = ["discover_survey_area_candidates", "survey_boundary_revision"]
