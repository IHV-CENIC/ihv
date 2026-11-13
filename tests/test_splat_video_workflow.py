"""Exercise same-day video discovery and withheld 3DGS worker requests."""

from copy import deepcopy
from itertools import permutations, product

import pytest

from ingestion.derivative_planning import plan_derivatives_for_report
from ingestion.splat_capture_planning import build_splat_capture_plan
from ingestion.splat_workflow import (
    build_splat_combination_requests,
    build_splat_reconstruction_requests,
)


def video_set(kind="drone", day="2026-06-01", name="a", block="H4"):
    prefix = f"IHV/SORTED/BLOCKS/{block}/{day}/{kind}/{name}/"
    return {
        "set_id": name,
        "relative_set_path": f"{block}/{day}/{kind}/{name}",
        "set_prefix": prefix,
        "status": "ready",
        "asset_class": "drone_rgb_video" if kind == "drone" else "i360_row_video",
        "path_metadata": {"capture_date": day, "block_id": block, "source": kind},
        "sorting_candidate": {
            "status": "ready",
            "destination_prefix": prefix,
            "capture_date": day,
            "block_id": block,
            "source": kind,
        },
        "extracted_metadata": {
            "capture_date": day,
            "altitude_summary": {
                "altitude_reference": "relative",
                "altitude_reference_counts": {"relative": 10},
                "altitude_count": 10,
                "max_altitude_m": 12,
            },
            "capture_geometry": {"bbox": [-122.9, 38.4, -122.8, 38.5]},
        },
        "files": [
            {
                "key": prefix + name + (".mp4" if kind == "drone" else ".insv"),
                "role": "media",
                "size": 123,
                "etag": "etag-original",
            }
        ],
    }


def report(*sets):
    return {"source": {"bucket": "ihv-cenic"}, "sets": list(sets)}


def test_incoming_derivative_report_includes_same_day_splat_discovery():
    result = plan_derivatives_for_report(report(video_set(), video_set("i360")))
    assert result["splat_workflow"]["summary"]["candidate_count"] == 1
    assert result["splat_workflow"]["policy"]["max_timing_delta_days"] == 0


def test_sorted_and_incoming_report_shapes_select_the_same_objects():
    incoming = report(video_set(), video_set("i360"))
    sorted_report = {"source": incoming["source"], "set_validation": {"sets": []}, "files": []}
    for source in deepcopy(incoming["sets"]):
        files = source.pop("files")
        source.pop("sorting_candidate")
        for file in files:
            file["relative_parent"] = source["relative_set_path"]
        sorted_report["set_validation"]["sets"].append(source)
        sorted_report["files"].extend(files)
    assert build_splat_capture_plan([incoming]) == build_splat_capture_plan([sorted_report])
    assert len(build_splat_capture_plan([incoming, sorted_report])["sources"]) == 2


@pytest.mark.parametrize(
    "change", ["next_day", "disjoint", "high_altitude", "absolute_altitude"]
)
def test_no_automatic_cross_day_or_ineligible_pair(change):
    drone = video_set()
    i360 = video_set("i360", day="2026-06-02" if change == "next_day" else "2026-06-01")
    if change == "disjoint":
        i360["extracted_metadata"]["capture_geometry"]["bbox"] = [-121, 38.4, -120, 38.5]
    if change == "high_altitude":
        drone["extracted_metadata"]["altitude_summary"]["max_altitude_m"] = 75
    if change == "absolute_altitude":
        drone["extracted_metadata"]["altitude_summary"]["altitude_reference"] = "gps"
        drone["extracted_metadata"]["altitude_summary"]["altitude_reference_counts"] = {
            "gps": 10
        }
    plan = build_splat_capture_plan([report(drone, i360)])
    if change in {"absolute_altitude", "high_altitude"}:
        source = next(s for s in plan["sources"] if s["kind"] == "drone")
        expected = (
            "relative_altitude_evidence_required"
            if change == "absolute_altitude"
            else "outside_low_altitude_trial"
        )
        assert expected in source["holds"]
    elif change == "disjoint":
        assert plan["candidates"][0]["spatial_basis"] == "same_block_disjoint_gps_extents"
    else:
        assert plan["candidates"] == []


def test_missing_geometry_uses_shared_block_only_as_a_candidate():
    drone, ground = video_set(), video_set("i360")
    ground["extracted_metadata"].pop("capture_geometry")
    plan = build_splat_capture_plan([report(drone, ground)])
    assert plan["candidates"][0]["spatial_basis"] == "same_block_only"
    assert plan["candidates"][0]["status"] == "awaiting_visual_alignment"


def test_identity_is_stable_for_reordering_and_changes_with_video_replacement():
    a, b = video_set(), video_set("i360")
    first = build_splat_capture_plan([report(a, b)])
    assert build_splat_capture_plan([report(b, a)]) == first
    a["files"][0]["etag"] = "replacement"
    assert build_splat_capture_plan([report(a, b)])["plan_id"] != first["plan_id"]


def test_conflicting_same_source_inventories_fail_instead_of_choosing_stale_input():
    a = report(video_set())
    b = deepcopy(a)
    b["sets"][0]["files"][0]["etag"] = "replacement"
    with pytest.raises(ValueError, match="Conflicting"):
        build_splat_capture_plan([a, b])


def test_source_date_conflict_and_stills_are_not_admitted():
    a = video_set()
    a["extracted_metadata"]["capture_date"] = "2026-06-02"
    b = video_set(name="stills")
    b["asset_class"] = "drone_multispectral"
    plan = build_splat_capture_plan([report(a, b)])
    assert plan["sources"] == []
    assert plan["skipped_sets"][0]["reason"] == "missing_or_conflicting_capture_day"


@pytest.mark.parametrize("backend", ["splatfacto", "odm_opensplat", "infinisplat_v3"])
def test_worker_requests_keep_baselines_joint_trial_and_merge_gates(backend):
    plan = build_splat_capture_plan([report(video_set(), video_set("i360"))])
    reconstruction = build_splat_reconstruction_requests(plan, backend=backend)
    assert [r["mode"] for r in reconstruction["requests"]] == ["baseline", "baseline", "joint"]
    assert reconstruction["summary"]["submitted_count"] == 0
    assert all(r["publication_status"] == "withheld" for r in reconstruction["requests"])
    combined = build_splat_combination_requests(plan, reconstruction)
    assert combined["summary"] == {"combination_count": 1, "merged_count": 0}
    assert combined["requests"][0]["status"] == "awaiting_verified_source_splats_and_alignment"
    assert len(combined["requests"][0]["baseline_request_ids"]) == 2


def test_backend_and_stale_plan_cannot_pass_combination():
    plan = build_splat_capture_plan([report(video_set())])
    with pytest.raises(ValueError, match="Unknown"):
        build_splat_reconstruction_requests(plan, backend="invented")
    reconstruction = build_splat_reconstruction_requests(plan)
    reconstruction["plan_id"] = "stale"
    with pytest.raises(ValueError, match="identity"):
        build_splat_combination_requests(plan, reconstruction)


def test_backups_are_excluded_and_negative_takeoff_relative_heights_are_retained():
    backup = video_set(name="backup")
    backup["set_prefix"] = "IHV/SORTED/_correction_backups/old/"
    backup["sorting_candidate"]["destination_prefix"] = backup["set_prefix"]
    drone = video_set()
    drone["extracted_metadata"]["altitude_summary"]["max_altitude_m"] = -10
    plan = build_splat_capture_plan([report(backup, drone)])
    assert len(plan["sources"]) == 1
    assert plan["sources"][0]["holds"] == []
    assert plan["skipped_sets"][0]["reason"] == "backup_or_internal_source"


def test_incoming_upload_keys_require_sorted_object_readback():
    drone = video_set()
    drone["files"][0]["key"] = "IHV_UPLOAD/_unsorted/mini/a.mp4"
    plan = build_splat_capture_plan([report(drone)])
    source = plan["sources"][0]
    assert source["objects"][0]["key"].startswith(source["prefix"])
    assert "sorted_object_readback_required" in source["holds"]


def test_one_block_day_candidate_includes_all_recording_breaks():
    plan = build_splat_capture_plan(
        [
            report(
                video_set(name="flight1"),
                video_set(name="flight2"),
                video_set("i360", name="walk1"),
                video_set("i360", name="walk2"),
                video_set("i360", name="other-block", block="H5"),
            )
        ]
    )
    assert len(plan["candidates"]) == 1
    assert plan["candidates"][0]["block_id"] == "H4"
    assert len(plan["candidates"][0]["source_versions"]) == 4


def test_i360_lens_pairs_and_nearby_breaks_form_one_proposed_continuation():
    walk = video_set("i360")
    prefix = walk["set_prefix"]
    walk["files"] = []
    for clip, minute, first, last in [
        ("001", "00", [-122.9, 38.4], [-122.9, 38.401]),
        ("002", "06", [-122.9, 38.40101], [-122.9, 38.402]),
    ]:
        for lens in ("00", "10"):
            walk["files"].append(
                {
                    "key": f"{prefix}VID_20260601_12{minute}00_{lens}_{clip}.insv",
                    "role": "media",
                    "size": 123,
                    "etag": lens + clip,
                    "embedded_gps_metadata": {
                        "first_point": first,
                        "last_point": last,
                        "gps_samples": [
                            {"point": first, "timestamp": f"2026-06-01T19:{minute}:00Z"},
                            {
                                "point": last,
                                "timestamp": f"2026-06-01T19:{int(minute) + 4:02d}:00Z",
                            },
                        ],
                    },
                }
            )
    plan = build_splat_capture_plan([report(video_set(), walk)])
    continuity = plan["candidates"][0]["i360_continuity"]
    assert len(continuity["clips"]) == 2
    assert len(continuity["joins"]) == 1
    assert continuity["joins"][0]["gap_seconds"] == 120
    assert continuity["joins"][0]["status"] == "proposed_continuation"


def test_route_flight_uses_observed_field_membership_without_claiming_whole_block():
    drone = video_set()
    drone["path_metadata"]["block_id"] = None
    drone["sorting_candidate"]["block_id"] = None
    drone["extracted_metadata"]["spatial_assignment"] = {
        "block_counts": {"H4": 30, "Big 1": 90}
    }
    plan = build_splat_capture_plan([report(drone, video_set("i360"))])
    assert plan["candidates"][0]["block_id"] == "H4"
    membership = next(
        m
        for m in plan["candidates"][0]["block_memberships"]
        if m["basis"] == "observed_track_points"
    )
    assert membership["point_count"] == 30
    assert all(m["block_id"] == "H4" for m in plan["candidates"][0]["block_memberships"])


def test_real_upload_and_sorted_views_reconcile_identical_bytes_in_either_order():
    sorted_report = report(video_set())
    incoming = deepcopy(sorted_report)
    incoming["sets"][0]["files"][0]["key"] = "IHV_UPLOAD/_unsorted/mini/a.mp4"
    expected = build_splat_capture_plan([sorted_report])
    assert build_splat_capture_plan([incoming, sorted_report]) == expected
    assert build_splat_capture_plan([sorted_report, incoming]) == expected


def test_rejected_set_order_and_repeated_reports_do_not_change_plan_identity():
    a, b = video_set(name="a"), video_set(name="b")
    a["extracted_metadata"]["capture_date"] = "wrong"
    b["extracted_metadata"]["capture_date"] = "wrong"
    assert build_splat_capture_plan([report(a), report(b)]) == build_splat_capture_plan(
        [report(b), report(a), report(b)]
    )


def test_held_archives_do_not_block_an_eligible_low_altitude_dual_trial():
    high = video_set(name="high-archive")
    high["extracted_metadata"]["altitude_summary"]["max_altitude_m"] = 100
    plan = build_splat_capture_plan([report(high, video_set(), video_set("i360"))])
    reconstruction = build_splat_reconstruction_requests(plan)
    joint = next(r for r in reconstruction["requests"] if r["mode"] == "joint")
    assert len(plan["candidates"][0]["source_versions"]) == 3
    assert len(joint["source_versions"]) == 2
    assert len(joint["excluded_source_versions"]) == 1
    assert joint["holds"] == []
    combination = build_splat_combination_requests(plan, reconstruction)
    assert len(combination["requests"][0]["baseline_request_ids"]) == 2


def test_repeated_sorted_views_preserve_conservative_incoming_review_holds():
    sorted_report = report(video_set())
    incoming = deepcopy(sorted_report)
    incoming["sets"][0]["files"][0]["key"] = "IHV_UPLOAD/_unsorted/mini/a.mp4"
    incoming["sets"][0]["sorting_candidate"]["status"] = "needs_review"
    expected = build_splat_capture_plan([sorted_report, incoming])
    assert expected["sources"][0]["holds"] == ["source_review_required"]
    assert build_splat_capture_plan([incoming, sorted_report, sorted_report]) == expected


def test_report_reconciliation_preserves_gates_for_all_view_orders():
    sorted_report = report(video_set())
    pending = deepcopy(sorted_report)
    pending["sets"][0]["files"][0]["key"] = "IHV_UPLOAD/_unsorted/mini/a.mp4"
    reviewed = deepcopy(pending)
    reviewed["sets"][0]["sorting_candidate"]["status"] = "needs_review"
    views = [sorted_report, pending, reviewed]
    for indexes in product(range(3), repeat=3):
        expected_holds = []
        if 0 not in indexes:
            expected_holds.append("sorted_object_readback_required")
        if 2 in indexes:
            expected_holds.append("source_review_required")
        plans = [
            build_splat_capture_plan([views[i] for i in order])
            for order in set(permutations(indexes))
        ]
        assert all(plan == plans[0] for plan in plans)
        assert plans[0]["sources"][0]["holds"] == sorted(expected_holds)
