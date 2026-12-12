"""Exercise same-day video discovery and withheld 3DGS worker requests."""

from copy import deepcopy
from itertools import permutations, product

import pytest

from ingestion.workflows.derivative_planning import plan_derivatives_for_report
from ingestion.workflows.splat_capture_planning import build_splat_capture_plan
from ingestion.workflows.splat_workflow import (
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
    """Add same-day splat candidate discovery to the incoming derivative plan."""
    result = plan_derivatives_for_report(report(video_set(), video_set("i360")))
    assert result["splat_workflow"]["summary"]["candidate_count"] == 1
    assert result["splat_workflow"]["policy"]["max_timing_delta_days"] == 0


def test_sorted_and_incoming_report_shapes_select_the_same_objects():
    """Plan the same sources from either report shape, and merge them when both are given."""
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
    """Never pair across days, label disjoint extents, and hold ineligible drone altitudes."""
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
    """Treat a source with no geometry as a same-block candidate awaiting visual alignment."""
    drone, ground = video_set(), video_set("i360")
    ground["extracted_metadata"].pop("capture_geometry")
    plan = build_splat_capture_plan([report(drone, ground)])
    assert plan["candidates"][0]["spatial_basis"] == "same_block_only"
    assert plan["candidates"][0]["status"] == "awaiting_visual_alignment"


def test_identity_is_stable_for_reordering_and_changes_with_video_replacement():
    """Keep the plan ID across set order and change it when a video's bytes change."""
    a, b = video_set(), video_set("i360")
    first = build_splat_capture_plan([report(a, b)])
    assert build_splat_capture_plan([report(b, a)]) == first
    a["files"][0]["etag"] = "replacement"
    assert build_splat_capture_plan([report(a, b)])["plan_id"] != first["plan_id"]


def test_conflicting_same_source_inventories_fail_instead_of_choosing_stale_input():
    """Fail on two inventories of one source that disagree instead of picking one."""
    a = report(video_set())
    b = deepcopy(a)
    b["sets"][0]["files"][0]["etag"] = "replacement"
    with pytest.raises(ValueError, match="Conflicting"):
        build_splat_capture_plan([a, b])


def test_source_date_conflict_and_stills_are_not_admitted():
    """Admit no video with conflicting capture days and no multispectral stills set."""
    a = video_set()
    a["extracted_metadata"]["capture_date"] = "2026-06-02"
    b = video_set(name="stills")
    b["asset_class"] = "drone_multispectral"
    plan = build_splat_capture_plan([report(a, b)])
    assert plan["sources"] == []
    assert plan["skipped_sets"][0]["reason"] == "missing_or_conflicting_capture_day"


@pytest.mark.parametrize("backend", ["splatfacto", "odm_opensplat", "infinisplat_v3"])
def test_worker_requests_keep_baselines_joint_trial_and_merge_gates(backend):
    """Plan two withheld baselines and one joint trial per pair, and merge nothing yet."""
    plan = build_splat_capture_plan([report(video_set(), video_set("i360"))])
    reconstruction = build_splat_reconstruction_requests(plan, backend=backend)
    assert [r["mode"] for r in reconstruction["requests"]] == ["baseline", "baseline", "joint"]
    assert reconstruction["summary"]["submitted_count"] == 0
    assert all(r["publication_status"] == "withheld" for r in reconstruction["requests"])
    combined = build_splat_combination_requests(plan, reconstruction)
    assert combined["summary"] == {"combination_count": 1, "merged_count": 0}
    assert combined["requests"][0]["status"] == (
        "blocked"
        if backend == "odm_opensplat"
        else "awaiting_verified_source_splats_and_alignment"
    )
    assert len(combined["requests"][0]["baseline_request_ids"]) == 2


def test_frame_cap_override_keeps_the_two_fps_target_and_changes_request_identity():
    """Keep the two fps target under a frame cap and give the capped request a new identity."""
    plan = build_splat_capture_plan([report(video_set())])
    uncapped = build_splat_reconstruction_requests(plan)["requests"][0]
    capped = build_splat_reconstruction_requests(plan, max_frames_per_video=500)["requests"][0]
    assert uncapped["frame_policy"]["max_frames_per_video"] is None
    assert capped["frame_policy"]["max_frames_per_video"] == 500
    assert uncapped["frame_policy"]["sample_fps"] == capped["frame_policy"]["sample_fps"] == 2
    assert uncapped["output_relative_prefix"] != capped["output_relative_prefix"]


def test_backend_and_stale_plan_cannot_pass_combination():
    """Reject an unknown backend and reconstruction requests built from another plan."""
    plan = build_splat_capture_plan([report(video_set())])
    with pytest.raises(ValueError, match="Unknown"):
        build_splat_reconstruction_requests(plan, backend="invented")
    reconstruction = build_splat_reconstruction_requests(plan)
    reconstruction["plan_id"] = "stale"
    with pytest.raises(ValueError, match="identity"):
        build_splat_combination_requests(plan, reconstruction)


def test_backups_are_excluded_and_negative_takeoff_relative_heights_are_retained():
    """Skip correction backups and keep drone sources with negative takeoff-relative height."""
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
    """Map an upload key under the sorted prefix and hold it until the sorted copy is read."""
    drone = video_set()
    drone["files"][0]["key"] = "IHV_UPLOAD/_unsorted/mini/a.mp4"
    plan = build_splat_capture_plan([report(drone)])
    source = plan["sources"][0]
    assert source["objects"][0]["key"].startswith(source["prefix"])
    assert "sorted_object_readback_required" in source["holds"]


def test_one_block_day_candidate_includes_all_recording_breaks():
    """Make one candidate per block and day that holds every recording in that block."""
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
    """Merge i360 lens pairs into clips and propose a join across a short nearby break."""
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
    """Place a route flight in field blocks by observed track points, not the route area."""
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
    """Reconcile upload and sorted views of the same bytes to the sorted plan in any order."""
    sorted_report = report(video_set())
    incoming = deepcopy(sorted_report)
    incoming["sets"][0]["files"][0]["key"] = "IHV_UPLOAD/_unsorted/mini/a.mp4"
    expected = build_splat_capture_plan([sorted_report])
    assert build_splat_capture_plan([incoming, sorted_report]) == expected
    assert build_splat_capture_plan([sorted_report, incoming]) == expected


def test_rejected_set_order_and_repeated_reports_do_not_change_plan_identity():
    """Keep the plan the same when rejected sets come in another order or repeat."""
    a, b = video_set(name="a"), video_set(name="b")
    a["extracted_metadata"]["capture_date"] = "wrong"
    b["extracted_metadata"]["capture_date"] = "wrong"
    assert build_splat_capture_plan([report(a), report(b)]) == build_splat_capture_plan(
        [report(b), report(a), report(b)]
    )


def test_held_archives_do_not_block_an_eligible_low_altitude_dual_trial():
    """Leave a held archive out of the joint trial so the eligible pair runs without holds."""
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
    """Keep a review hold from an incoming view even when sorted views repeat after it."""
    sorted_report = report(video_set())
    incoming = deepcopy(sorted_report)
    incoming["sets"][0]["files"][0]["key"] = "IHV_UPLOAD/_unsorted/mini/a.mp4"
    incoming["sets"][0]["sorting_candidate"]["status"] = "needs_review"
    expected = build_splat_capture_plan([sorted_report, incoming])
    assert expected["sources"][0]["holds"] == ["source_review_required"]
    assert build_splat_capture_plan([incoming, sorted_report, sorted_report]) == expected


def test_report_reconciliation_preserves_gates_for_all_view_orders():
    """Give the same plan and holds for every order and repeat of the report views."""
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


def variant_plan():
    return build_splat_capture_plan(
        [report(video_set(name="parallel"), video_set(name="cross-grid"), video_set("i360"))]
    )


def test_same_day_drone_variants_get_separate_joint_and_combination_requests():
    """Give each same-day drone variant its own joint and combination request."""
    plan = variant_plan()
    reconstruction = build_splat_reconstruction_requests(plan)
    joints = [r for r in reconstruction["requests"] if r["mode"] == "joint"]
    assert len(joints) == 2
    assert all(sum(s["kind"] == "drone" for s in r["inputs"]) == 1 for r in joints)
    combined = build_splat_combination_requests(plan, reconstruction)
    assert len(combined["requests"]) == 2
    assert len({r["request_id"] for r in combined["requests"]}) == 2
    assert {r["reconstruction_request_id"] for r in combined["requests"]} == {
        r["request_id"] for r in joints
    }


def complementary_evidence(plan):
    drones = sorted(s["source_version"] for s in plan["sources"] if s["kind"] == "drone")
    parameters = {
        "camera": "mini",
        "spectral_mode": "rgb",
        "track_pattern": "parallel",
        "gimbal_pitch_deg": -30,
        "height_reference": "takeoff_relative",
        "height_m": -15,
        "focal_length_mm": 24,
        "resolution": [3840, 2160],
        "fps": 30,
    }
    return {
        "source_versions": drones,
        "parameters_by_source": {v: deepcopy(parameters) for v in drones},
        "evidence_uri": "s3://bucket/audit/verified-footprints.json",
        "coverage_basis": "camera_footprints",
        "pair_overlaps": [{"source_versions": drones, "intersection_over_smaller": 0.1}],
        "individual_block_coverage": {v: 0.5 for v in drones},
        "combined_block_coverage": 0.9,
    }


@pytest.mark.parametrize(
    "change",
    [
        "none",
        "parameters",
        "high_overlap",
        "gps_only",
        "low_coverage",
        "stale",
        "missing_parameter",
    ],
)
def test_drone_grouping_requires_matching_settings_and_complementary_coverage(change):
    """Group drone variants only on current proof of equal settings and complementary cover."""
    plan = variant_plan()
    evidence = complementary_evidence(plan)
    if change == "parameters":
        evidence["parameters_by_source"][evidence["source_versions"][1]]["track_pattern"] = (
            "perpendicular"
        )
    elif change == "high_overlap":
        evidence["pair_overlaps"][0]["intersection_over_smaller"] = 0.95
    elif change == "gps_only":
        evidence["coverage_basis"] = "buffered_gps_track"
    elif change == "low_coverage":
        evidence["combined_block_coverage"] = 0.6
    elif change == "stale":
        evidence["source_versions"][1] = "old-source-version"
    elif change == "missing_parameter":
        for settings in evidence["parameters_by_source"].values():
            settings.pop("gimbal_pitch_deg")
    result = build_splat_reconstruction_requests(plan, drone_groupings=[evidence])
    joints = [r for r in result["requests"] if r["mode"] == "joint"]
    assert len(joints) == (1 if change == "none" else 2)
    if change == "none":
        assert len(joints[0]["drone_grouping_evidence"]) == 1
        assert sum(s["kind"] == "drone" for s in joints[0]["inputs"]) == 2
    else:
        assert result["drone_grouping_reviews"][0]["status"] == "keep_separate"


def test_multiple_drone_files_in_one_set_require_variant_review():
    """Hold every drone request when one drone set holds more than one video file."""
    drone = video_set()
    drone["files"].append({**drone["files"][0], "key": drone["set_prefix"] + "variant.mp4"})
    plan = build_splat_capture_plan([report(drone, video_set("i360"))])
    result = build_splat_reconstruction_requests(plan)
    assert all(
        "drone_video_variant_review_required" in r["holds"]
        for r in result["requests"]
        if any(s["kind"] == "drone" for s in r["inputs"])
    )


def test_rgb_selection_excludes_concurrent_m3m_false_color_video():
    """Use only the RGB file of an M3M set and list its false-color twin as excluded."""
    drone = video_set()
    drone["path_metadata"]["source"] = "m3m"
    drone["sorting_candidate"]["source"] = "m3m"
    drone["files"][0]["key"] = drone["set_prefix"] + "DJI_20260713123622_0001_D_point2.MP4"
    drone["files"].append(
        {
            **drone["files"][0],
            "key": drone["set_prefix"] + "DJI_20260713123622_0001_F_point2.MP4",
        }
    )
    plan = build_splat_capture_plan([report(drone, video_set("i360"))])
    source = next(s for s in plan["sources"] if s["kind"] == "drone")
    assert len(source["objects"]) == 1
    assert "_D_" in source["objects"][0]["key"]
    assert source["spectral_mode"] == "rgb"
    assert len(source["excluded_non_rgb_keys"]) == 1


def continuation_evidence(plan):
    record = complementary_evidence(plan)
    record["mode"] = "recording_continuation"
    record["flight_id"] = "same-cross-grid-mission"
    record["recording_links"] = [
        {
            "first_source_version": record["source_versions"][0],
            "second_source_version": record["source_versions"][1],
            "gap_seconds": 0.033,
            "endpoint_distance_m": 2.3,
        }
    ]
    # A cross-grid flight can span different legs and overlap heavily at file boundaries.
    record["pair_overlaps"][0]["intersection_over_smaller"] = 0.95
    record["parameters_by_source"][record["source_versions"][1]]["track_pattern"] = (
        "crosswise_leg"
    )
    record["parameters_by_source"][record["source_versions"][1]]["height_m"] = -18
    return record


@pytest.mark.parametrize("change", ["none", "gap", "distance", "camera", "missing_link"])
def test_recording_continuation_can_group_cross_grid_legs_but_requires_continuity(change):
    """Join cross-grid legs only through a link with a short gap, near ends, and one camera."""
    plan = variant_plan()
    evidence = continuation_evidence(plan)
    if change == "gap":
        evidence["recording_links"][0]["gap_seconds"] = 1800
    elif change == "distance":
        evidence["recording_links"][0]["endpoint_distance_m"] = 100
    elif change == "camera":
        evidence["parameters_by_source"][evidence["source_versions"][1]]["focal_length_mm"] = (
            48
        )
    elif change == "missing_link":
        evidence["recording_links"] = []
    result = build_splat_reconstruction_requests(plan, drone_groupings=[evidence])
    joints = [r for r in result["requests"] if r["mode"] == "joint"]
    assert len(joints) == (1 if change == "none" else 2)
    if change == "none":
        assert joints[0]["drone_recording_order"] == evidence["source_versions"]


def test_a_continuous_flight_has_one_drone_baseline_for_all_its_recordings():
    """Give a continuous flight one drone baseline over all its recordings."""
    plan = variant_plan()
    result = build_splat_reconstruction_requests(
        plan, drone_groupings=[continuation_evidence(plan)]
    )
    baselines = [r for r in result["requests"] if r["mode"] == "baseline"]
    assert len(baselines) == 2
    drone = next(r for r in baselines if r["inputs"][0]["kind"] == "drone")
    assert len(drone["source_versions"]) == 2
    combined = build_splat_combination_requests(plan, result)
    assert len(combined["requests"]) == 1
    assert len(combined["requests"][0]["baseline_request_ids"]) == 2


def test_false_color_only_set_is_excluded_from_rgb_splat_candidates():
    """Skip a drone set that has only false-color video, so it forms no RGB candidate."""
    drone = video_set()
    drone["path_metadata"]["source"] = "m3m"
    drone["sorting_candidate"]["source"] = "m3m"
    drone["files"][0]["key"] = drone["set_prefix"] + "DJI_20260713123622_0001_F_point2.MP4"
    plan = build_splat_capture_plan([report(drone, video_set("i360"))])
    assert plan["candidates"] == []
    assert plan["skipped_sets"][0]["reason"] == "non_rgb_drone_video"


def reviewed_flight_registry(plan):
    from ingestion.workflows.splat_drone_grouping import resolve_reviewed_drone_groupings

    evidence = continuation_evidence(plan)
    by_version = {s["source_version"]: s for s in plan["sources"]}
    registry = {
        "schema_version": 1,
        "flights": [
            {
                "flight_id": "cross-grid-mission",
                "evidence_uri": "repository:reviewed-flight.json",
                "recordings": [
                    {
                        "objects": by_version[v]["objects"],
                        "parameters": evidence["parameters_by_source"][v],
                    }
                    for v in evidence["source_versions"]
                ],
                "recording_links": [
                    {
                        "first_recording_index": 0,
                        "second_recording_index": 1,
                        "gap_seconds": 0.033,
                        "endpoint_distance_m": 0.5,
                    }
                ],
            }
        ],
    }
    assert (
        resolve_reviewed_drone_groupings(plan, registry)["findings"][0]["status"]
        == "bound_to_current_objects"
    )
    return registry


def test_reviewed_flights_bind_current_versions_and_block_replaced_rgb_bytes():
    """Bind a reviewed flight to current objects and hold drone requests when bytes change."""
    from ingestion.workflows.splat_drone_grouping import resolve_reviewed_drone_groupings

    plan = variant_plan()
    registry = reviewed_flight_registry(plan)
    resolved = resolve_reviewed_drone_groupings(plan, registry)
    result = build_splat_reconstruction_requests(plan, drone_groupings=resolved["groups"])
    assert len([r for r in result["requests"] if r["mode"] == "joint"]) == 1
    replaced = deepcopy(plan)
    next(s for s in replaced["sources"] if s["kind"] == "drone")["objects"][0]["etag"] = (
        "new-bytes"
    )
    resolved = resolve_reviewed_drone_groupings(replaced, registry)
    assert resolved["findings"][0]["status"] == "held"
    result = build_splat_reconstruction_requests(replaced, drone_groupings=resolved["groups"])
    assert all(
        "reviewed_flight_inventory_changed" in r["holds"]
        for r in result["requests"]
        if any(s["kind"] == "drone" for s in r["inputs"])
    )


def test_excluded_ms_object_does_not_require_rgb_source_readback():
    """Add no readback hold for an unsorted false-color file that the RGB plan excludes."""
    drone = video_set()
    drone["path_metadata"]["source"] = "m3m"
    drone["sorting_candidate"]["source"] = "m3m"
    drone["files"][0]["key"] = drone["set_prefix"] + "DJI_20260713123622_0001_D_point2.MP4"
    drone["files"].append(
        {
            **drone["files"][0],
            "key": "IHV_UPLOAD/_unsorted/M3M/DJI_20260713123622_0001_F_point2.MP4",
        }
    )
    source = build_splat_capture_plan([report(drone)])["sources"][0]
    assert source["holds"] == []
    assert len(source["objects"]) == 1


def test_every_splat_worker_request_requires_actual_phase_execution_qualification():
    """Carry the build, parallelism and measured-resource gate through both Dagster plans."""
    plan = build_splat_capture_plan([report(video_set(), video_set("i360"))])
    reconstruction = build_splat_reconstruction_requests(plan)
    combination = build_splat_combination_requests(plan, reconstruction)
    for request in reconstruction["requests"] + combination["requests"]:
        policy = request["execution_qualification"]
        assert policy["status"] == "required_before_worker_activation"
        assert policy["scope"] == "every_actual_worker_phase_including_nested_tools"
        assert "exact_image_binary_build_and_supported_backends" in policy["before_allocation"]
        assert "effective_command_and_all_thread_pools" in policy["before_allocation"]
        assert "cpu_gpu_memory_io_and_throughput_by_phase" in policy["before_completion"]
        assert "unchanged_source_and_quality_acceptance" in policy["before_completion"]
        assert policy["requalify_on"] == ["build", "command", "resources", "data_scale"]
    assert reconstruction["summary"]["submitted_count"] == 0
    assert combination["summary"]["merged_count"] == 0
