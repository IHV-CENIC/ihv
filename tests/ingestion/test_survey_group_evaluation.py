"""Keep complete survey decisions, measurement order and evidence ownership unchanged."""

from copy import deepcopy

import pytest

from ingestion.workflows.survey_area_discovery import discover_survey_area_candidates
from tests.support.survey_area_discovery_support import boundaries, capture


@pytest.mark.parametrize("count_matches", [True, False])
def test_family_review_keeps_verified_companion_evidence(count_matches):
    """Count the five-image families for approval and retain the extra header proof."""
    source = capture(1)
    first = source["families"][0]
    companion = {
        "key": source["prefix"] + "DJI_20260715110100_0001_F.JPG",
        "capture_uuid": first["capture_uuid"],
        "header_sha256": "c" * 64,
        "exclusion_reason": "ms_camera_jpeg_view_of_complete_family",
    }
    source["excluded_auxiliary_images"] = [companion]
    source["objects"] = [*source["source_objects"], companion]
    source["summary"] = {"native_headers_checked": 21 if count_matches else 22}
    before = deepcopy(source)
    result = discover_survey_area_candidates(
        [source], boundaries(), measure=lambda *_: {"ratio": 0.99}
    )

    assert source == before
    if count_matches:
        (candidate,) = result["candidates"]
        assert candidate["header_sources"][source["capture"]] == {
            "native_headers_checked": 20,
            "total_native_headers_checked": 21,
            "excluded_auxiliary_images": [companion],
        }
        assert candidate["source_inputs"][0]["source_native_image_count"] == 20
        assert companion["key"] not in {
            obj["key"] for obj in candidate["selection"]["source_objects"]
        }
    else:
        assert result["candidates"] == []
        assert any("header count differs" in hold.get("detail", "") for hold in result["held"])


def test_complete_measurement_order_and_native_copy_boundaries():
    """Keep route, individual, pair and field order with evidence aliases."""
    sources = [capture(n, (1, 2)) for n in (1, 2, 3)]
    for source in sources:
        source["summary"] = {"quality": {"notes": []}}
    before = deepcopy(sources)
    targets = boundaries()
    names = {id(row["geometry"]): row["boundary_id"] for row in targets}
    footprints, calls, responses = [], [], []

    def measure(parts, areas):
        indexes = []
        for part in parts:
            if not any(part is previous for previous in footprints):
                footprints.append(part)
            indexes.append(
                next(n for n, previous in enumerate(footprints) if part is previous)
            )
        calls.append((tuple(indexes), names[id(areas[0])]))
        ratio = 0.5 if len(parts) == 1 else 0.96 if len(parts) == 2 else 0.97
        result = {"ratio": ratio, "proof": {"call": len(calls)}}
        responses.append(result)
        return result

    result = discover_survey_area_candidates(sources, targets, measure=measure)
    expected = []
    for area, offset in ((1, 0), (2, 3)):
        route = f"ugcs_route_boundary-{area}"
        expected.extend(
            [
                ((offset, offset + 1, offset + 2), route),
                ((offset,), route),
                ((offset + 1,), route),
                ((offset + 2,), route),
                ((offset, offset + 1), route),
                ((offset, offset + 2), route),
                ((offset + 1, offset + 2), route),
                ((offset, offset + 1, offset + 2), "vineyard_block-1"),
                ((offset, offset + 1, offset + 2), "vineyard_block-2"),
            ]
        )
    assert calls == expected
    assert result["held"] == []
    assert sources == before
    first = result["candidates"][0]
    selection = first["selection"]
    assert selection["family_count"] == 12
    assert selection["native_image_count"] == 60
    assert selection["spectral_image_count"] == 48
    assert selection["members"][0]["footprint"] is footprints[0]
    assert selection["route_estimate"]["union"] is not responses[0]
    assert selection["route_estimate"]["union"]["proof"] is responses[0]["proof"]
    assert first["header_sources"][sources[0]["capture"]] is not sources[0]["summary"]
    selection["families"][0]["image_keys"].append("changed-copy")
    selection["source_objects"][0]["size"] = 999
    first["header_sources"][sources[0]["capture"]]["quality"]["notes"].append("changed-copy")
    assert sources == before


@pytest.mark.parametrize(
    "stage,expected_calls", [("route", 1), ("individual", 3), ("pair", 4), ("field", 5)]
)
def test_group_validation_preserves_measurement_failure_order(stage, expected_calls):
    """Validate individuals after collecting all of them and stop at the same failed stage."""
    calls = []
    failing_call = {"route": 1, "individual": 2, "pair": 4, "field": 5}[stage]

    def measure(parts, targets):
        calls.append((len(parts), len(targets)))
        ratio = True if len(calls) == failing_call else 0.5 if len(parts) == 1 else 0.97
        return {"ratio": ratio}

    result = discover_survey_area_candidates(
        [capture(1), capture(2)], boundaries(), measure=measure
    )
    assert len(calls) == expected_calls
    assert result["candidates"] == []
    assert result["held"] == [
        {
            "capture_date": "2026-07-15",
            "area_name": "Big 1/Still boundary",
            "reason": "area_selection_invalid",
            "detail": "A complete finite union measurement is required",
        }
    ]


@pytest.mark.parametrize(
    "serials,allowed", [(None, False), (["same-camera"], False), (["different-camera"], True)]
)
def test_overlapping_times_require_known_disjoint_cameras_before_measurement(serials, allowed):
    """Reject temporal ambiguity before any geometric measurement, retaining camera policy."""
    sources = [capture(1), capture(2)]
    sources[1]["camera_serials"] = serials
    sources[1]["families"][0]["captured_at"] = sources[0]["families"][0]["captured_at"]
    calls = []

    def measure(parts, targets):
        calls.append(len(parts))
        return {"ratio": 0.5 if len(parts) == 1 else 0.97}

    result = discover_survey_area_candidates(sources, boundaries(), measure=measure)
    assert bool(result["candidates"]) is allowed
    if allowed:
        assert calls == [2, 1, 1, 2, 2, 2]
    else:
        assert calls == []
        assert [row["reason"] for row in result["held"]] == ["overlapping_capture_times"]


def test_ranking_retains_losing_group_after_prior_source_hold():
    """Choose the stronger noncontiguous group and retain all earlier holds in order."""
    sources = [capture(n, status="held" if n == 3 else "qualified") for n in range(1, 6)]
    groups = []

    def measure(parts, targets):
        if len(parts) == 1:
            return {"ratio": 0.5}
        first = parts[0]
        if not any(first is previous for previous in groups):
            groups.append(first)
        return {"ratio": 0.97 if first is groups[0] else 0.98}

    result = discover_survey_area_candidates(sources, boundaries(), measure=measure)
    assert [item["source"] for item in result["candidates"][0]["source_inputs"]] == [
        sources[3]["capture"],
        sources[4]["capture"],
    ]
    assert [row["reason"] for row in result["held"]] == [
        "source_not_qualified",
        "additional_noncontiguous_contribution",
    ]
    assert [item["source"] for item in result["held"][1]["source_inputs"]] == [
        sources[0]["capture"],
        sources[1]["capture"],
    ]


def test_unexpected_measurement_error_still_propagates():
    """Keep the existing caught-error set without hiding another transport failure."""
    failure = RuntimeError("measurement transport failed")

    def measure(parts, targets):
        raise failure

    with pytest.raises(RuntimeError) as caught:
        discover_survey_area_candidates([capture(1)], boundaries(), measure=measure)
    assert caught.value is failure
