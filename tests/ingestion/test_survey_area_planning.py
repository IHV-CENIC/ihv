"""Qualify separate immutable survey products through the maintained approval gate."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

from ingestion.workflows.survey_area_planning import build_survey_area_plan
from ingestion.odm.direct_odm_batch_approval import build_direct_odm_batch_approval_manifest


def _inputs(count: int = 2) -> dict:
    """Provide qualified whole families from consecutive physical captures."""
    sources, members, objects, families, quality = [], [], [], [], {}
    for n in range(1, count + 1):
        name = f"DJI_20260925120{n}_00{n}"
        prefix = f"IHV_UPLOAD/_unsorted/M3M/{name}/"
        uid, digest = str(n) * 32, str(n) * 64
        keys = []
        for band, suffix in [
            ("RGB", "D.JPG"),
            ("Green", "MS_G.TIF"),
            ("Red", "MS_R.TIF"),
            ("RedEdge", "MS_RE.TIF"),
            ("NIR", "MS_NIR.TIF"),
        ]:
            key = prefix + f"DJI_20260925120{n}00_0001_{suffix}"
            keys.append(key)
            objects.append(
                dict(
                    source_id=name,
                    key=key,
                    size=3,
                    etag='"' + hashlib.md5(b"abc").hexdigest() + '"',
                    band=band,
                    capture_uuid=uid,
                    header_sha256="a" * 64,
                )
            )
        sources.append(
            dict(
                source=name,
                set_prefix=prefix,
                capture_date="2026-09-25",
                source_manifest_sha256=digest,
                selected_native_images=5,
                source_native_image_count=5,
                dataset_id=f"physical-{n}",
            )
        )
        members.append(
            dict(source_id=name, source_prefix=prefix, source_inventory_sha256=digest)
        )
        families.append(dict(source_id=name, capture_uuid=uid, image_keys=keys))
        quality[name] = dict(
            source_manifest_sha256=digest,
            native_headers_checked=5,
            rgb_headers=1,
            missing_pitch=0,
            incomplete_families=0,
            non_nadir=[],
            models=["M3M"],
            dimensions=[[5280, 3956]],
            all_photo_clocks_match_names=True,
            capture_uuid_present=True,
            capture_uuids_unique=True,
            mrk_registration_samples=1,
            mrk_match_method="capture_id_timestamp",
            mrk_max_delta_m=0.01,
        )
    return dict(
        selection=dict(
            schema_version=1,
            capture_date="2026-09-25",
            area_name="Big 2/Still boundary",
            members=members,
            source_objects=objects,
            families=families,
            family_count=count,
            native_image_count=5 * count,
            spectral_image_count=4 * count,
            route_estimate={"union": {"ratio": 0.97}},
            eligible_block_estimates=[
                dict(boundary_type="vineyard_block", boundary_name="L", union={"ratio": 0.96})
            ],
        ),
        source_inputs=sources,
        header_sources=quality,
        boundary_revision="b" * 64,
        bucket="ihv-cenic",
        approved_by="Joseph Ording",
        header_review_uri="s3://ihv-cenic/reviews/native.json",
    )


@pytest.mark.parametrize("count", [1, 2])
def test_plan_accepts_qualified_families_and_keeps_physical_lineage(count: int) -> None:
    """One capture and complementary captures use the same strict native gate."""
    inputs = _inputs(count)
    before = deepcopy(inputs)
    result = build_survey_area_plan(**inputs)
    product = result["plan"]["orthomosaic_products"][0]
    assert set(product["derived_from"]) == {f"physical-{n}" for n in range(1, count + 1)}
    assert product["route_boundary_id"] == "Big 2/Still boundary"
    assert product["block_id"] is None
    assert product["processing_metadata"]["absolute_accuracy_status"] == "unverified"
    assert "-v1-" in product["dataset_id"]
    assert "-v1-" in product["storage_uri"]
    assert len(result["entry"]["source_family_selection"]["source_objects"]) == 5 * count
    assert inputs == before


def test_route_group_plans_one_product_under_each_of_its_routes() -> None:
    """A reviewed route group gets one folder and an association for each route."""
    inputs = _inputs()
    group = "Big 2/Still boundary+Big 3/Still boundary"
    inputs["selection"]["area_name"] = group
    result = build_survey_area_plan(**inputs)
    (record,) = result["metadata"]["set_validation"]["sets"]
    product = result["plan"]["orthomosaic_products"][0]
    set_name = record["path_metadata"]["set_name"]
    assert set_name.startswith("mission-big-2-big-3-20260925-v1-")
    assert record["relative_set_path"] == f"UGCS/Big-2+Big-3/2026-09-25/m3m/{set_name}"
    associations = record["extracted_metadata"]["coverage_evidence"]["associations"]
    assert [(a["boundary_type"], a["boundary_id"]) for a in associations] == [
        ("ugcs_route_boundary", "Big 2/Still boundary"),
        ("ugcs_route_boundary", "Big 3/Still boundary"),
    ]
    assert record["path_metadata"]["route_boundary_id"] is None
    assert "route_boundary_id" not in product
    assert (
        product["ihv_storage_prefix"]
        == f"IHV/PUBLISHED/UGCS/Big-2+Big-3/2026-09-25/m3m/{set_name}/"
    )
    assert product["processing_metadata"]["survey_area"]["route_boundary_id"] == group


@pytest.mark.parametrize(
    "area",
    [
        "Big 3/Still boundary+Big 2/Still boundary",
        "Big 2/Still boundary+Big 2/Still boundary",
        "Big 2/Still boundary+C High PG boundary",
    ],
)
def test_invalid_route_group_stays_out_of_processing(area: str) -> None:
    """A route group must name distinct Big routes in their sorted order."""
    inputs = _inputs()
    inputs["selection"]["area_name"] = area
    with pytest.raises(ValueError, match="Big route"):
        build_survey_area_plan(**inputs)


def test_identical_inputs_keep_one_product_version() -> None:
    """Repeated discovery produces the same product and object destination."""
    inputs = _inputs()
    first, second = build_survey_area_plan(**inputs), build_survey_area_plan(**inputs)
    assert first["plan"] == second["plan"]
    assert first["version"] == second["version"]
    assert first["header_review"] == second["header_review"]


@pytest.mark.parametrize("change", ["source", "boundary", "processing", "bucket"])
def test_changed_inputs_create_separate_destinations_without_mutating_old_plan(
    change: str,
) -> None:
    """Source, boundary and processing changes preserve earlier version identities."""
    inputs = _inputs()
    old = build_survey_area_plan(**inputs)
    old_bytes = json.dumps(old, sort_keys=True)
    if change == "source":
        inputs["selection"]["source_objects"][0]["header_sha256"] = "c" * 64
    elif change == "boundary":
        inputs["boundary_revision"] = "c" * 64
    elif change == "processing":
        inputs["processing_revision"] = "v2"
    else:
        inputs["bucket"] = "other-approved-bucket"
    new = build_survey_area_plan(**inputs)
    a, b = [p["plan"]["orthomosaic_products"][0] for p in [old, new]]
    assert a["dataset_id"] != b["dataset_id"]
    assert a["storage_uri"] != b["storage_uri"]
    assert json.dumps(old, sort_keys=True) == old_bytes


@pytest.mark.parametrize("ratio", [0.5, 0.95, True, float("nan"), float("inf")])
def test_only_strictly_above_95_percent_union_is_eligible(ratio: float) -> None:
    """Individual contributions cannot substitute for a qualifying measured union."""
    inputs = _inputs()
    target = inputs["selection"]["eligible_block_estimates"][0]
    target["union"]["ratio"] = ratio
    target["individual"] = [{"ratio": 0.5}, {"ratio": 0.45}]
    with pytest.raises(ValueError):
        build_survey_area_plan(**inputs)


@pytest.mark.parametrize(
    "change", ["date", "route", "family", "header", "evidence", "revision"]
)
def test_uncertain_inputs_stay_out_of_processing(change: str) -> None:
    """Date, route, family and native-review failures prevent admission."""
    inputs = _inputs()
    if change == "date":
        inputs["source_inputs"][1]["capture_date"] = "2026-09-26"
    elif change == "route":
        inputs["selection"]["area_name"] = "C High PG boundary"
    elif change == "family":
        inputs["selection"]["source_objects"].pop()
    elif change == "header":
        next(iter(inputs["header_sources"].values()))["non_nadir"] = [["oblique.JPG", -20]]
    elif change == "evidence":
        inputs["header_sources"].clear()
    else:
        inputs["processing_revision"] = "../escape"
    with pytest.raises(ValueError):
        build_survey_area_plan(**inputs)


def test_single_capture_keeps_the_full_source_quality_requirement() -> None:
    """A single selected capture still needs its complete native source review."""
    inputs = _inputs(1)
    inputs["source_inputs"][0]["source_native_image_count"] = 10
    with pytest.raises(ValueError, match="native_header_count_mismatch"):
        build_survey_area_plan(**inputs)


def test_native_review_survives_exact_disk_persistence(tmp_path: Path) -> None:
    """Persisted planner output passes a fresh native approval without re-encoding."""
    result = build_survey_area_plan(**_inputs())
    path = tmp_path / "native-review.json"
    path.write_bytes(result["header_review_json"].encode("utf-8"))
    assert (
        hashlib.sha256(path.read_bytes()).hexdigest()
        == result["entry"]["native_header_review"]["evidence_sha256"]
    )
    approval = build_direct_odm_batch_approval_manifest(
        result["metadata"],
        approved_by="operator",
        native_header_evidence_loader=lambda _: path.read_bytes(),
    )
    assert len(approval["candidates"]) == 1
    path.write_text(json.dumps(result["header_review"], indent=2) + "\n")
    changed = build_direct_odm_batch_approval_manifest(
        result["metadata"],
        approved_by="operator",
        native_header_evidence_loader=lambda _: path.read_bytes(),
    )
    assert not changed["candidates"]


def test_ordinary_replanning_retains_survey_version():
    """Scheduled ticks rebuild the same versioned publication contract."""
    from ingestion.sorting.sorted_odm_planning import build_sorted_odm_pipeline_report

    planned = build_survey_area_plan(**_inputs())
    rebuilt = build_sorted_odm_pipeline_report(
        planned["metadata"], selected_set_id=planned["entry"]["relative_set_path"]
    )
    assert (
        rebuilt["orthomosaic_products"][0]["processing_metadata"]["survey_area"]
        == planned["plan"]["orthomosaic_products"][0]["processing_metadata"]["survey_area"]
    )


@pytest.mark.parametrize("count", [1, 2])
@pytest.mark.parametrize("sorted_prefix", [False, True])
@pytest.mark.parametrize("inventory_refresh", [False, True])
def test_june22_processing_hold_survives_source_reconciliation(
    count, sorted_prefix, inventory_refresh
):
    """Known spectral quality holds survive prefix moves and incidental inventory changes."""
    inputs = _inputs(count)
    raw = (
        json.dumps(inputs).replace("2026-09-25", "2026-06-22").replace("20260925", "20260622")
    )
    raw = raw.replace("202606221201_001", "202606221324_003").replace(
        "202606221202_002", "202606221353_004"
    )
    raw = raw.replace("20260622120100", "20260622132400").replace(
        "20260622120200", "20260622135300"
    )
    inputs = json.loads(raw)
    for index, source in enumerate(inputs["source_inputs"], start=1):
        if sorted_prefix:
            old = source["set_prefix"]
            new = f"IHV/SORTED/UGCS/Big-2/2026-06-22/m3m/{source['source']}/"
            inputs = json.loads(json.dumps(inputs).replace(old, new))
        if inventory_refresh:
            old = str(index) * 64
            new = "f" * 64
            inputs = json.loads(json.dumps(inputs).replace(old, new))
    with pytest.raises(ValueError, match="joint_trial_excluded"):
        build_survey_area_plan(**inputs)


def test_june22_processing_hold_preserves_the_other_survey_area():
    """The Big2 review hold does not exclude the independently qualified Big1 capture."""
    raw = (
        json.dumps(_inputs(1))
        .replace("2026-09-25", "2026-06-22")
        .replace("20260925", "20260622")
    )
    raw = raw.replace("202606221201_001", "202606221224_001").replace(
        "20260622120100", "20260622122400"
    )
    inputs = json.loads(raw)
    inputs["selection"]["area_name"] = "Big 1/Still boundary"
    inputs["selection"]["eligible_block_estimates"][0]["boundary_name"] = "Train Barn"
    assert build_survey_area_plan(**inputs)["entry"]["approval"]["status"] == "approved"


def test_june22_short_capture_cannot_bypass_hold_as_a_single_area():
    """The shorter companion keeps its processing hold when selected independently."""
    raw = (
        json.dumps(_inputs(1))
        .replace("2026-09-25", "2026-06-22")
        .replace("20260925", "20260622")
    )
    raw = raw.replace("202606221201_001", "202606221353_004").replace(
        "20260622120100", "20260622135300"
    )
    with pytest.raises(ValueError, match="joint_trial_excluded"):
        build_survey_area_plan(**json.loads(raw))
