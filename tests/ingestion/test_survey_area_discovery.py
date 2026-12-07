"""Check same-day area assembly and decisions based on measured geometric unions."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256

import pytest

from ingestion.workflows.survey_area_discovery import discover_survey_area_candidates


def box(x: float) -> dict:
    """Provide distinct small WGS-84 survey areas."""
    return {
        "type": "Polygon",
        "coordinates": [
            [[x, 38.45], [x + 0.002, 38.45], [x + 0.002, 38.452], [x, 38.452], [x, 38.45]]
        ],
    }


def capture(index: int, areas=(1,), *, day="2026-07-15", status="qualified") -> dict:
    """Provide native families in each declared survey area."""
    name = f"DJI_{day.replace('-', '')}11{index:02}_00{index}"
    prefix = f"IHV_UPLOAD/_unsorted/M3M/{name}/"
    objects, families = [], []
    start = datetime.fromisoformat(day).replace(hour=18, tzinfo=timezone.utc) + timedelta(
        minutes=index
    )
    for area in areas:
        x = -122.91 + 0.01 * area
        for point in [
            (x + 0.0002, 38.4502),
            (x + 0.0018, 38.4502),
            (x + 0.0018, 38.4518),
            (x + 0.0002, 38.4518),
        ]:
            n = len(families) + 1
            uid = sha256(f"{name}:{n}".encode()).hexdigest()[:32]
            keys = []
            for band in ["RGB", "Green", "Red", "RedEdge", "NIR"]:
                key = prefix + f"{n}-{band}"
                keys.append(key)
                objects.append(
                    dict(
                        key=key,
                        source_id=name,
                        size=3,
                        etag='"' + "a" * 32 + '"',
                        band=band,
                        capture_uuid=uid,
                        header_sha256="b" * 64,
                    )
                )
            families.append(
                dict(
                    source_id=name,
                    exposure_id=n,
                    capture_uuid=uid,
                    image_keys=keys,
                    position=point,
                    captured_at=(start + timedelta(seconds=n)).isoformat(),
                )
            )
    return dict(
        capture=name,
        prefix=prefix,
        capture_date=day,
        status=status,
        families=families,
        source_objects=objects,
        objects=objects,
        inventory_sha256=str(index) * 64,
        dataset_id=f"physical-{index}",
        summary={},
        camera_serials=["same-camera"],
    )


def boundaries() -> list[dict]:
    """Provide two routes and their whole physical fields."""
    return [
        dict(
            boundary_id=f"{kind}-{n}",
            boundary_name=f"Big {n}/Still boundary"
            if kind == "ugcs_route_boundary"
            else f"field-{n}",
            boundary_type=kind,
            geometry=box(-122.91 + 0.01 * n),
        )
        for n in [1, 2]
        for kind in ["ugcs_route_boundary", "vineyard_block"]
    ]


def measurement(union: float):
    """Separate union truth from individual percentages without replacing native SQL."""

    def measure(footprints, targets):
        """Return a fixed independently supplied area result for this planning test."""
        ratio = union if len(footprints) > 1 else 0.5
        return dict(ratio=ratio, boundary_area_m2=100, covered_area_m2=100 * ratio)

    return measure


def test_mixed_folders_produce_one_product_per_area_with_both_sources() -> None:
    """Source folders are split into whole families for separate Big products."""
    sources = [capture(1, (1, 2)), capture(2, (1, 2))]
    before = deepcopy(sources)
    result = discover_survey_area_candidates(sources, boundaries(), measure=measurement(0.97))
    assert {c["selection"]["area_name"] for c in result["candidates"]} == {
        "Big 1/Still boundary",
        "Big 2/Still boundary",
    }
    for c in result["candidates"]:
        assert len(c["source_inputs"]) == 2
        assert c["selection"]["family_count"] == 8
        assert len(c["selection"]["source_objects"]) == 40
    assert sources == before


def test_reviewed_launch_families_restore_independent_area_choices() -> None:
    """Drop the reviewed lead-in only from discovery and preserve full native lineage."""
    first = capture(1, (2, 1))
    second = capture(2, (2,))
    before = deepcopy(first)

    def measure(*_):
        return dict(ratio=0.99, boundary_area_m2=100, covered_area_m2=99)

    (existing,) = discover_survey_area_candidates(
        [dict(first, status="held"), second], boundaries(), measure=measure
    )["candidates"]
    unreviewed = discover_survey_area_candidates(
        [first, second], boundaries(), measure=measure
    )
    assert any(hold["reason"] == "possible_repeated_attempt" for hold in unreviewed["held"])

    exclusions = {
        first["capture"]: dict(
            prefix=first["prefix"],
            inventory_sha256=first["inventory_sha256"],
            capture_uuids=[family["capture_uuid"] for family in first["families"][:4]],
        )
    }
    result = discover_survey_area_candidates(
        [first, second], boundaries(), measure=measure, launch_exclusions=exclusions
    )

    big1, big2 = result["candidates"]
    assert big1["selection"]["families"] == first["families"][4:]
    assert big1["source_inputs"][0]["source_native_image_count"] == 40
    assert big1["source_inputs"][0]["source_manifest_sha256"] == first["inventory_sha256"]
    assert big2 == existing
    assert result["reviewed_launch_exclusions"] == [
        dict(exclusions[first["capture"]], capture=first["capture"])
    ]
    assert first == before


@pytest.mark.parametrize("changed", ["inventory", "leading_family", "physical_copy"])
def test_stale_launch_exclusion_holds_only_the_affected_source(changed: str) -> None:
    """A changed binding must never silently admit an unreviewed launch sequence."""
    first = capture(1, (2, 1))
    second = capture(2, (2,))
    exclusion = dict(
        prefix=first["prefix"],
        inventory_sha256=first["inventory_sha256"],
        capture_uuids=[family["capture_uuid"] for family in first["families"][:4]],
    )
    if changed == "inventory":
        first["inventory_sha256"] = "f" * 64
    elif changed == "leading_family":
        exclusion["capture_uuids"].reverse()
    else:
        exclusion["prefix"] = f"IHV/SORTED/UGCS/Big-1/2026-07-15/m3m/{first['capture']}/"

    result = discover_survey_area_candidates(
        [first, second],
        boundaries(),
        measure=lambda *_: dict(ratio=0.99, boundary_area_m2=100, covered_area_m2=99),
        launch_exclusions={first["capture"]: exclusion},
    )

    (only,) = result["candidates"]
    assert only["selection"]["members"][0]["source_id"] == second["capture"]
    assert any(
        hold.get("capture") == first["capture"]
        and hold.get("detail") == "reviewed_launch_exclusion_mismatch"
        for hold in result["held"]
    )


@pytest.mark.parametrize("union", [0.5, 0.95, 0.950001])
def test_collective_union_threshold_does_not_add_overlapping_percentages(union: float) -> None:
    """Overlapping or exactly95 percent unions cannot admit a survey product."""
    result = discover_survey_area_candidates(
        [capture(1), capture(2)], boundaries(), measure=measurement(union)
    )
    assert bool(result["candidates"]) is (union > 0.95)


def test_capture_dates_never_combine() -> None:
    """Complementary half captures on different dates remain separate holds."""
    result = discover_survey_area_candidates(
        [capture(1), capture(2, day="2026-07-16")], boundaries(), measure=measurement(0.99)
    )
    assert not result["candidates"]


def test_unqualified_intervening_source_breaks_a_contiguous_group() -> None:
    """Unknown captures cannot be skipped to manufacture a clear continuation."""
    result = discover_survey_area_candidates(
        [capture(1), capture(2, status="held"), capture(3)],
        boundaries(),
        measure=measurement(0.99),
    )
    assert not result["candidates"]


def test_returning_to_an_area_after_another_area_stays_for_attempt_review() -> None:
    """An interleaved revisit is not silently declared one completed attempt."""
    result = discover_survey_area_candidates(
        [capture(1, (1, 2, 1))],
        boundaries(),
        measure=lambda *args: dict(ratio=0.99, boundary_area_m2=100, covered_area_m2=99),
    )
    assert [c["selection"]["area_name"] for c in result["candidates"]] == [
        "Big 2/Still boundary"
    ]
    assert any(h.get("reason") == "interleaved_area_visits" for h in result["held"])


def test_sequential_repeated_footprints_remain_for_attempt_review():
    """A later full revisit is not automatically merged with the earlier attempt."""
    result = discover_survey_area_candidates(
        [capture(1), capture(2)],
        boundaries(),
        measure=lambda *_: dict(ratio=0.99, boundary_area_m2=100, covered_area_m2=99),
    )
    assert result["candidates"] == []
    assert any(h["reason"] == "possible_repeated_attempt" for h in result["held"])


def test_insufficient_coverage_is_explicit_and_retains_measured_union():
    """Incomplete dates remain accountable with field evidence and source identities."""
    result = discover_survey_area_candidates(
        [capture(1)], boundaries(), measure=measurement(0.5)
    )
    assert result["candidates"] == []
    hold = next(
        h for h in result["held"] if h["reason"] == "insufficient_field_union_coverage"
    )
    assert hold["capture_date"] == "2026-07-15"
    assert hold["route_union"]["ratio"] == 0.5
    assert hold["fields"][0]["union"]["ratio"] == 0.5
    assert hold["sources"] == [capture(1)["capture"]]


def test_copies_without_native_images_are_held_as_absent_not_as_a_conflict() -> None:
    """Hold two image-free copies of one capture as absent, keeping the sorted copy."""
    unsorted = capture(1, status="absent")
    unsorted["reason"] = "source_native_images_missing"
    sorted_copy = dict(
        unsorted,
        prefix=f"IHV/SORTED/UGCS/Ca-Cc/2026-07-15/m3m/{unsorted['capture']}/",
        inventory_sha256="f" * 64,
    )
    result = discover_survey_area_candidates(
        [unsorted, sorted_copy], boundaries(), measure=measurement(0.99)
    )
    holds = {(hold["reason"], hold.get("source_prefix")) for hold in result["held"]}
    assert holds == {
        ("source_not_qualified", sorted_copy["prefix"]),
        ("absent_physical_copy", unsorted["prefix"]),
    }
    [not_qualified] = [h for h in result["held"] if h["reason"] == "source_not_qualified"]
    assert not_qualified["source_status"] == "absent"
    assert not_qualified["detail"] == "source_native_images_missing"
    assert not result["candidates"]


def _reviewed_choice(day_sources: list[dict], area: str, use: list[dict]) -> dict:
    """Bind one reviewed source choice to every qualified capture of its day."""
    day = day_sources[0]["capture_date"]
    return {
        (day, area): dict(
            capture_date=day,
            area_name=area,
            sources=[
                dict(prefix=s["prefix"], inventory_sha256=s["inventory_sha256"])
                for s in day_sources
            ],
            use=[s["capture"] for s in use],
        )
    }


def test_reviewed_source_selection_admits_one_of_two_repeated_attempts() -> None:
    """A reviewed choice clears a repeated attempt and leaves the other area unchanged."""
    partial = capture(1, (1, 2))
    repeat = capture(2, (2,))

    def measure(*_):
        return dict(ratio=0.99, boundary_area_m2=100, covered_area_m2=99)

    unreviewed = discover_survey_area_candidates(
        [partial, repeat], boundaries(), measure=measure
    )
    assert any(h["reason"] == "possible_repeated_attempt" for h in unreviewed["held"])
    selections = _reviewed_choice([partial, repeat], "Big 2/Still boundary", [repeat])

    result = discover_survey_area_candidates(
        [partial, repeat], boundaries(), measure=measure, source_selections=selections
    )

    big1, big2 = result["candidates"]
    assert big1 == unreviewed["candidates"][0]
    assert big2["selection"]["area_name"] == "Big 2/Still boundary"
    assert [m["source_id"] for m in big2["selection"]["members"]] == [repeat["capture"]]
    assert result["reviewed_source_selections"] == list(selections.values())


def test_reviewed_source_selection_skips_an_unused_capture_between_used_ones() -> None:
    """Discovery skips a transit pass outside `use` and keeps the used captures together."""
    first, transit, last = capture(1, (2,)), capture(2, (2,)), capture(3, (2,))
    selections = _reviewed_choice(
        [first, transit, last], "Big 2/Still boundary", [first, last]
    )

    result = discover_survey_area_candidates(
        [first, transit, last],
        boundaries(),
        measure=measurement(0.97),
        source_selections=selections,
    )

    (only,) = result["candidates"]
    assert [m["source_id"] for m in only["selection"]["members"]] == [
        first["capture"],
        last["capture"],
    ]


def test_reviewed_source_selection_still_needs_the_coverage_gate() -> None:
    """A reviewed choice selects sources only, so field coverage still decides admission."""
    first, second = capture(1, (2,)), capture(2, (2,))
    selections = _reviewed_choice([first, second], "Big 2/Still boundary", [first])

    result = discover_survey_area_candidates(
        [first, second], boundaries(), measure=measurement(0.97), source_selections=selections
    )

    assert result["candidates"] == []
    assert any(h["reason"] == "insufficient_field_union_coverage" for h in result["held"])


def test_reviewed_choices_for_two_areas_drop_the_captures_that_each_other_uses() -> None:
    """Each area keeps its named captures, even when the dropped one comes after them."""
    field_shape = box(-122.9)
    areas = [
        dict(b, geometry=field_shape) if b["boundary_type"] == "vineyard_block" else b
        for b in boundaries()
    ]
    start, middle, restart = capture(1, (1,)), capture(2, (1, 2)), capture(3, (1, 2))
    later_day = capture(4, (1,), day="2026-07-16")
    day = [start, middle, restart]
    selections = {
        **_reviewed_choice(day, "Big 1/Still boundary", [start, middle]),
        **_reviewed_choice(day, "Big 2/Still boundary", [restart]),
    }

    def measure(footprints, targets):
        """Pass every field, and keep each pair of route visits apart."""
        ratio = 0.99 if targets == [field_shape] else (0.97 if len(footprints) > 1 else 0.5)
        return dict(ratio=ratio, boundary_area_m2=100, covered_area_m2=100 * ratio)

    result = discover_survey_area_candidates(
        [*day, later_day], areas, measure=measure, source_selections=selections
    )

    members = {
        (c["selection"]["capture_date"], c["selection"]["area_name"]): [
            m["source_id"] for m in c["selection"]["members"]
        ]
        for c in result["candidates"]
    }
    assert members == {
        ("2026-07-15", "Big 1/Still boundary"): [start["capture"], middle["capture"]],
        ("2026-07-15", "Big 2/Still boundary"): [restart["capture"]],
        ("2026-07-16", "Big 1/Still boundary"): [later_day["capture"]],
    }


def test_reviewed_source_selection_keeps_unknown_captures_as_group_breaks() -> None:
    """An unqualified capture between the named ones still splits the group."""
    first, unknown, last = (
        capture(1, (2,)),
        capture(2, (2,), status="held"),
        capture(3, (2,)),
    )
    selections = _reviewed_choice([first, last], "Big 2/Still boundary", [first, last])

    result = discover_survey_area_candidates(
        [first, unknown, last],
        boundaries(),
        measure=measurement(0.97),
        source_selections=selections,
    )

    assert result["candidates"] == []
    assert any(h["reason"] == "insufficient_field_union_coverage" for h in result["held"])


@pytest.mark.parametrize("changed", ["inventory", "new_capture", "missing_capture", "no_day"])
def test_stale_source_selection_holds_its_area_and_day_but_not_other_dates(
    changed: str,
) -> None:
    """A changed day never admits an unreviewed choice, and other dates continue."""
    partial, repeat = capture(1, (1, 2)), capture(2, (2,))
    other_day = capture(3, (2,), day="2026-07-16")
    selections = _reviewed_choice([partial, repeat], "Big 2/Still boundary", [repeat])
    sources = [partial, repeat, other_day]
    if changed == "inventory":
        repeat["inventory_sha256"] = "f" * 64
    elif changed == "new_capture":
        sources.append(capture(4, (1,)))
    elif changed == "missing_capture":
        sources.remove(partial)
    else:
        sources = [other_day]

    result = discover_survey_area_candidates(
        sources,
        boundaries(),
        measure=lambda *_: dict(ratio=0.99, boundary_area_m2=100, covered_area_m2=99),
        source_selections=selections,
    )

    chosen = {
        (c["selection"]["capture_date"], c["selection"]["area_name"])
        for c in result["candidates"]
    }
    assert ("2026-07-15", "Big 2/Still boundary") not in chosen
    assert ("2026-07-16", "Big 2/Still boundary") in chosen
    assert (
        dict(
            capture_date="2026-07-15",
            area_name="Big 2/Still boundary",
            reason="reviewed_source_selection_mismatch",
        )
        in result["held"]
    )
    assert "reviewed_source_selections" not in result
