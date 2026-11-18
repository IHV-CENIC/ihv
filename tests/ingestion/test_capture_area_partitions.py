"""Check family-level review plans through the public planning interface."""

from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from ingestion.media.capture_area_partitions import (
    CaptureFamily,
    CaptureSource,
    plan_capture_area_partitions,
)


def _box(left: float, right: float) -> dict[str, object]:
    """Return a small survey polygon with a known interior."""
    return {
        "type": "Polygon",
        "coordinates": [[[left, 0], [right, 0], [right, 2], [left, 2], [left, 0]]],
    }


def _family(source: str, number: int, lon: float | None) -> CaptureFamily:
    """Supply a complete family with immutable source keys."""
    return CaptureFamily(
        family_id=str(number),
        sequence=number,
        captured_at=datetime(2026, 9, 25, 18, 0, number, tzinfo=timezone.utc),
        position=(lon, 1.0) if lon is not None else None,
        images=tuple(
            (band, f"{source}/{number}/{band}")
            for band in ("RGB", "Green", "Red", "RedEdge", "NIR")
        ),
    )


def _source(name: str, *longitudes: float | None, **changes: Any) -> CaptureSource:
    """Build one ordered physical source for a test."""
    source = CaptureSource(
        source_id=name,
        capture_date="2026-09-25",
        capture_profile="m3m-multispectral-nadir",
        families=tuple(_family(name, i, lon) for i, lon in enumerate(longitudes, 1)),
    )
    return replace(source, **changes)


def test_mixed_folders_form_separate_area_products_with_whole_families() -> None:
    """Both products must use contributing families from both source folders."""
    sources = [_source("flight-a", 0.5, 2.5), _source("flight-b", 0.6, 2.6)]
    before = deepcopy(sources)
    plan = plan_capture_area_partitions(sources, {"Big 1": _box(0, 2), "Big 2": _box(2, 4)})
    first, second = plan["products"]
    assert first["family_refs"] == [["flight-a", "1"], ["flight-b", "1"]]
    assert second["family_refs"] == [["flight-a", "2"], ["flight-b", "2"]]
    assert plan["input_family_count"] == 4
    assert len(plan["families"]) == 4
    assert all(len(family["images"]) == 5 for family in plan["families"])
    assert sources == before


def test_missing_and_ambiguous_positions_are_retained_for_review() -> None:
    """An unassigned family must never disappear or enter an arbitrary product."""
    plan = plan_capture_area_partitions(
        [_source("flight", 0.5, 1.5, 4.0, None)],
        {"a": _box(0, 2), "b": _box(1, 3)},
    )
    assert [f["assignment_status"] for f in plan["families"]] == [
        "candidate",
        "ambiguous",
        "outside",
        "unlocated",
    ]
    assert plan["products"][0]["family_refs"] == [["flight", "1"]]
    assert plan["products"][1]["family_refs"] == []
    assert len(plan["review_family_refs"]) == 3


def test_holes_and_disconnected_polygons_do_not_fill_gaps() -> None:
    """Interior holes remain unassigned while separate polygon components match."""
    geometry = {
        "type": "MultiPolygon",
        "coordinates": [
            [
                [[0, 0], [3, 0], [3, 3], [0, 3], [0, 0]],
                [[1, 0.5], [2, 0.5], [2, 1.5], [1, 1.5], [1, 0.5]],
            ],
            [[[4, 0], [5, 0], [5, 2], [4, 2], [4, 0]]],
        ],
    }
    plan = plan_capture_area_partitions([_source("flight", 0.5, 1.5, 4.5)], {"a": geometry})
    assert plan["products"][0]["family_refs"] == [["flight", "1"], ["flight", "3"]]
    assert plan["families"][1]["assignment_status"] == "outside"


def test_incomplete_family_is_held_as_one_unit() -> None:
    """Missing a spectral band holds the whole family, including its RGB image."""
    family = _family("flight", 1, 0.5)
    broken = CaptureFamily(**{**vars(family), "images": family.images[:-1]})
    plan = plan_capture_area_partitions(
        [_source("flight", families=(broken,))], {"a": _box(0, 2)}
    )
    assert plan["families"][0]["assignment_status"] == "incomplete_family"
    assert len(plan["families"][0]["images"]) == 4
    assert plan["products"][0]["family_refs"] == []


def test_repeated_coverage_and_partial_flights_are_never_declared_complete() -> None:
    """Identical tracks cannot prove a restart or fill the unsurveyed area."""
    plan = plan_capture_area_partitions(
        [_source("aborted", 0.5, 0.7), _source("repeated", 0.5, 0.7)], {"a": _box(0, 2)}
    )
    product = plan["products"][0]
    assert len(product["family_refs"]) == 4
    assert product["status"] == "review_required"
    assert product["coverage_status"] == "unknown"
    assert product["attempt_status"] == "unknown"
    assert {run["source_id"] for run in plan["source_runs"]} == {"aborted", "repeated"}
    assert "attempts" in product["required_reviews"]


def test_source_runs_preserve_small_excursions_instead_of_majority_relabeling() -> None:
    """A return to an area remains visible in capture order."""
    plan = plan_capture_area_partitions(
        [_source("flight", 2.5, 0.5, 4.5, 0.6)], {"a": _box(0, 2), "b": _box(2, 4)}
    )
    assert [run["family_refs"] for run in plan["source_runs"]] == [
        [["flight", "1"]],
        [["flight", "2"]],
        [["flight", "3"]],
        [["flight", "4"]],
    ]


@pytest.mark.parametrize(
    "changes",
    [
        {"capture_date": "2026-09-26"},
        {"capture_profile": "different-camera"},
        {"source_id": "flight-a"},
        {"capture_date": "September 25"},
    ],
)
def test_incompatible_or_ambiguous_source_identity_is_rejected(
    changes: dict[str, object],
) -> None:
    """Same-day planning must not silently merge dates, profiles, or source identities."""
    with pytest.raises(ValueError):
        plan_capture_area_partitions(
            [_source("flight-a", 0.5), _source("flight-b", 0.6, **changes)], {"a": _box(0, 2)}
        )


def test_input_order_does_not_change_plan_or_membership_digest() -> None:
    """Stable plans can be reviewed without depending on folder listing order."""
    a, b = _source("a", 0.5), _source("b", 2.5)
    first = plan_capture_area_partitions([b, a], {"b": _box(2, 4), "a": _box(0, 2)})
    second = plan_capture_area_partitions([a, b], {"a": _box(0, 2), "b": _box(2, 4)})
    assert first == second


def test_duplicate_source_objects_cannot_be_counted_as_distinct_families() -> None:
    """The same physical image cannot enter two capture-family identities."""
    family = _family("a", 1, 0.5)
    duplicate = CaptureFamily(**{**vars(family), "family_id": "different", "sequence": 2})
    with pytest.raises(ValueError, match="source image"):
        plan_capture_area_partitions(
            [_source("a", families=(family, duplicate))], {"a": _box(0, 2)}
        )


def test_invalid_position_and_time_order_do_not_establish_attempts() -> None:
    """Invalid spatial evidence is held and backwards timestamps remain visible."""
    first, second = _family("a", 1, float("nan")), _family("a", 2, 0.5)
    first = CaptureFamily(**{**vars(first), "captured_at": second.captured_at})
    second = CaptureFamily(
        **{**vars(second), "captured_at": datetime(2026, 9, 25, 17, tzinfo=timezone.utc)}
    )
    plan = plan_capture_area_partitions(
        [_source("a", families=(first, second))], {"a": _box(0, 2)}
    )
    assert plan["families"][0]["assignment_status"] == "unlocated"
    assert plan["sources"][0]["time_order_status"] == "nonmonotonic"
    assert plan["products"][0]["attempt_status"] == "unknown"


def test_shared_edge_is_held_instead_of_arbitrarily_assigned() -> None:
    """A center on the shared edge needs image-footprint review."""
    plan = plan_capture_area_partitions(
        [_source("flight", 2.0)], {"a": _box(0, 2), "b": _box(2, 4)}
    )
    assert plan["families"][0]["assignment_status"] == "boundary"
    assert plan["families"][0]["area_ids"] == ["a", "b"]
    assert all(product["family_refs"] == [] for product in plan["products"])


def test_timestamp_offsets_use_actual_exposure_order() -> None:
    """Different clock offsets cannot reverse the time-order assessment."""
    first, second = _family("a", 1, 0.5), _family("a", 2, 0.6)
    second = CaptureFamily(
        **{
            **vars(second),
            "captured_at": datetime(2026, 9, 25, 11, 1, tzinfo=timezone(timedelta(hours=-7))),
        }
    )
    plan = plan_capture_area_partitions(
        [_source("a", families=(first, second))], {"a": _box(0, 2)}
    )
    assert plan["sources"][0]["time_order_status"] == "ordered"


@pytest.mark.parametrize(
    "captured_at",
    [
        datetime(2026, 9, 25, 18),
        datetime(2026, 9, 26, 18, tzinfo=timezone.utc),
    ],
)
def test_unqualified_clocks_cannot_support_same_day_grouping(captured_at: datetime) -> None:
    """Reject naive clocks and exposure days that contradict the declared day."""
    family = CaptureFamily(**{**vars(_family("a", 1, 0.5)), "captured_at": captured_at})
    with pytest.raises(ValueError):
        plan_capture_area_partitions([_source("a", families=(family,))], {"a": _box(0, 2)})


def test_missing_times_and_sequence_gaps_remain_unknown() -> None:
    """Missing telemetry must not imply continuous progress or completed attempts."""
    first, third = _family("a", 1, 0.5), _family("a", 3, 0.6)
    first = CaptureFamily(**{**vars(first), "captured_at": None})
    plan = plan_capture_area_partitions(
        [_source("a", families=(first, third))], {"a": _box(0, 2)}
    )
    assert plan["sources"][0]["time_order_status"] == "unknown"
    assert len(plan["source_runs"]) == 2
    assert plan["products"][0]["attempt_status"] == "unknown"
