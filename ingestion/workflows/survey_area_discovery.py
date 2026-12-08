"""Assemble clear same-day Big surveys and retain unresolved contribution evidence."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import PurePosixPath
from typing import Any

from common.io.json_helpers import canonical_json_bytes
from ingestion.media.capture_area_partitions import (
    CaptureFamily,
    CaptureSource,
    plan_capture_area_partitions,
)
from ingestion.workflows.survey_group_evaluation import (
    AreaMeasure,
    SurveyContribution,
    select_survey_group,
)
from ingestion.spatial.spatial_footprint_geometry import (
    build_convex_footprint_segments,
    footprint_geojson,
)
from ingestion.workflows.survey_review_records import BIG_AREA_NAME, survey_area_routes


def _exclude_launch_families(
    source: dict[str, Any], binding: Mapping[str, Any], applied: list[dict[str, Any]]
) -> dict[str, Any]:
    """Use the reviewed subset for grouping only when its full source binding matches."""
    ids = binding["capture_uuids"]
    families = source["families"]
    if (
        source["prefix"] != binding["prefix"]
        or source["inventory_sha256"] != binding["inventory_sha256"]
        or len(ids) >= len(families)
        or [f["capture_uuid"] for f in families[: len(ids)]] != ids
    ):
        return dict(source, status="held", reason="reviewed_launch_exclusion_mismatch")
    applied.append(dict(binding, capture=source["capture"]))
    return dict(source, families=families[len(ids) :])


def survey_boundary_revision(boundaries: Sequence[Mapping[str, Any]]) -> str:
    """Bind only typed boundary identities, names and actual polygon geometry."""
    rows = [
        {key: b[key] for key in ("boundary_id", "boundary_type", "boundary_name", "geometry")}
        for b in sorted(boundaries, key=lambda b: str(b["boundary_id"]))
    ]
    return sha256(canonical_json_bytes(rows)).hexdigest()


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


def _copy_preference(copy: Mapping[str, Any]) -> tuple[bool, str]:
    """Order physical copies of one capture with the sorted copy first."""
    return (not str(copy["prefix"]).startswith("IHV/SORTED/"), str(copy["prefix"]))


def _deduplicate(
    sources: Sequence[Mapping[str, Any]], held: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Choose an identical physical copy or retain an explicit identity conflict."""
    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for source in sources:
        groups[str(source["capture"])].append(source)
    result = []
    for name, copies in sorted(groups.items()):
        # When no copy has native images, the copies cannot conflict. Keep the sorted copy.
        kept = [c for c in copies if c.get("status") != "absent"] or [
            min(copies, key=_copy_preference)
        ]
        held.extend(
            dict(capture=name, source_prefix=c["prefix"], reason="absent_physical_copy")
            for c in copies
            if not any(c is k for k in kept)
        )
        copies = kept
        if len(copies) == 1:
            result.append(dict(copies[0]))
            continue
        if (
            all(c.get("status") == "qualified" for c in copies)
            and len({_content_identity(c) for c in copies}) == 1
        ):
            ordered = sorted(copies, key=_copy_preference)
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
) -> SurveyContribution | None:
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
    return SurveyContribution(
        source=source, families=chosen, footprint=footprint_geojson(polygons)
    )


def _areas_for_day(
    day: str,
    areas: Sequence[Mapping[str, Any]],
    choices: Mapping[tuple[str, str], Mapping[str, Any]],
    assignments: Mapping[tuple[str, str], str | None],
) -> list[tuple[Mapping[str, Any], Mapping[tuple[str, str], str | None]]]:
    """Return each survey area of one date with its family labels.

    A survey area is one Big route or a reviewed route group. A route group replaces its
    routes for that date. The group measures the union
    of its routes, and its families carry the group name, so visits that alternate between
    its routes form one visit. Families over other Big routes become context, like
    unassigned families, so a pass over another route does not split the group visit. The
    group geometry is a collection of the route geometries, because PostGIS repairs a
    MultiPolygon whose parts overlap by dropping the shared part.
    """
    by_name = {str(a["boundary_name"]): a for a in areas}
    groups = {
        name: routes
        for choice_day, name in choices
        if choice_day == day
        and len(routes := survey_area_routes(name)) > 1
        and set(routes) <= by_name.keys()
    }
    grouped = {route for routes in groups.values() for route in routes}
    result = [(a, assignments) for a in areas if a["boundary_name"] not in grouped]
    for name, routes in groups.items():
        area = dict(
            boundary_name=name,
            boundary_type="ugcs_route_boundary",
            geometry={
                "type": "GeometryCollection",
                "geometries": [by_name[route]["geometry"] for route in routes],
            },
        )
        labels = {k: name if v in routes else None for k, v in assignments.items()}
        result.append((area, labels))
    return sorted(result, key=lambda pair: str(pair[0]["boundary_name"]))


def discover_survey_area_candidates(
    sources: Sequence[Mapping[str, Any]],
    boundaries: Sequence[Mapping[str, Any]],
    *,
    measure: AreaMeasure,
    launch_exclusions: Mapping[str, Mapping[str, Any]] | None = None,
    source_selections: Mapping[tuple[str, str], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Select one clear contiguous contribution group per date and Big.

    Union measurements come from the existing projected area owner. Unknown captures break
    groups. Repeated area visits remain held. Reviewed launch bindings limit only the
    discovery view of their qualified capture. A reviewed source choice skips the qualified
    captures outside its `use` list for one date and area. It applies only while that date
    still has the bound captures. A choice for a group of Big routes replaces those routes
    for its date with one area. Other dates and areas continue independently.

    Args:
        sources: Physical capture sources with their qualification status and families.
        boundaries: Route and field boundaries with their geometry.
        measure: Projected-union adapter for footprints inside target boundaries.
        launch_exclusions: Reviewed leading-family bindings, keyed by capture name.
        source_selections: Reviewed source choices, keyed by capture date and survey area.

    Returns:
        The candidates, the held records, and the boundary revision. It also has the applied
        launch exclusions and source choices when there are any.
    """
    choices = dict(source_selections or {})
    applied_choices: list[Mapping[str, Any]] = []
    held: list[dict[str, Any]] = []
    unique = _deduplicate(sources, held)
    applied: list[dict[str, Any]] = []
    if launch_exclusions:
        unique = [
            _exclude_launch_families(source, launch_exclusions[source["capture"]], applied)
            if source.get("status") == "qualified" and source["capture"] in launch_exclusions
            else source
            for source in unique
        ]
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
            and BIG_AREA_NAME.fullmatch(str(b["boundary_name"]))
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
        day_bindings = {(s["prefix"], s["inventory_sha256"]) for s in qualified}
        for area, labels in _areas_for_day(day, areas, choices, assignments):
            choice = choices.pop((day, area["boundary_name"]), None)
            members = sequence
            if choice is not None:
                reviewed = {(b["prefix"], b["inventory_sha256"]) for b in choice["sources"]}
                if day_bindings != reviewed:
                    held.append(_selection_mismatch(day, area["boundary_name"]))
                    continue
                applied_choices.append(choice)
                # An unqualified capture still breaks a group. Only qualified captures outside
                # `use` are skipped.
                members = [
                    s
                    for s in sequence
                    if s.get("status") != "qualified" or s["capture"] in choice["use"]
                ]
            groups: list[list[SurveyContribution]] = []
            current: list[SurveyContribution] = []
            for source in members:
                part = (
                    _area_source(source, area["boundary_name"], labels, held)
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
            selected = select_survey_group(day, groups, area, fields, measure=measure)
            held.extend(selected.held)
            if selected.candidate is not None:
                candidates.append(selected.candidate)
    # A choice whose date has no qualified capture now cannot match its bound captures.
    held.extend(_selection_mismatch(day, area) for day, area in sorted(choices))
    return dict(
        candidates=candidates,
        held=held,
        boundary_revision=survey_boundary_revision(boundaries),
        **({"reviewed_launch_exclusions": applied} if applied else {}),
        **({"reviewed_source_selections": applied_choices} if applied_choices else {}),
    )


def _selection_mismatch(day: str, area: str) -> dict[str, Any]:
    """Return the hold record for a date and area whose captures differ from its choice."""
    return dict(capture_date=day, area_name=area, reason="reviewed_source_selection_mismatch")


__all__ = [
    "discover_survey_area_candidates",
    "survey_boundary_revision",
]
