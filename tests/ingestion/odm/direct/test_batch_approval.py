"""Tests for the direct ODM batch approval boundary."""

from __future__ import annotations

import copy
import hashlib
import json

import pytest

from ingestion.odm.direct.batch_approval import (
    approval_entry_for_prefix,
    build_direct_odm_batch_approval_manifest,
)
from tests.support.sorted_odm_pipeline_test_support import m3m_file_rows


def test_batch_approval_queues_still_images_and_excludes_video_only_m3m() -> None:
    """Only direct-ODM-compatible still images enter the approved queue."""

    manifest = build_direct_odm_batch_approval_manifest(
        _report(),
        report_uri="/reports/sorted-media-metadata-report.json",
        approved_by="operator@example.com",
        generated_at="2026-07-17T20:00:00+00:00",
    )

    assert manifest["summary"] == {
        "approved_candidate_count": 2,
        "excluded_video_only_count": 1,
        "ready_m3m_group_count": 3,
        "skipped_candidate_count": 1,
    }
    assert manifest["policy"]["dispatch_mode"] == "capacity_driven"
    assert [item["asset_class"] for item in manifest["candidates"]] == [
        "drone_multispectral",
        "drone_rgb_image",
    ]
    assert {item["execution"]["state"] for item in manifest["candidates"]} == {"queued"}
    assert manifest["excluded_sets"] == [
        {
            "asset_class": "drone_rgb_video",
            "dataset_id": "drone-rgb-video-20260717-h4-dji-video",
            "file_count": 1,
            "modality": "rgb_video",
            "path_metadata": {
                "block_id": "H4",
                "capture_date": "2026-07-17",
                "set_name": "DJI_VIDEO",
                "source": "m3m",
            },
            "reason": "video_only_not_odm_source",
            "relative_set_path": "H4/2026-07-17/m3m/DJI_VIDEO",
            "required_follow_up": "frame_extraction_policy",
            "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-07-17/m3m/DJI_VIDEO",
            "total_size": 20,
            "source_inputs": [],
        }
    ]
    assert manifest["skipped_sets"][0]["reason"] == "status_needs_review"


@pytest.mark.parametrize(
    "setting,record_mode,expected",
    [
        (None, None, {"drone_multispectral": "node_local", "drone_rgb_image": "node_local"}),
        (
            "cephfs_staged",
            None,
            {"drone_multispectral": "cephfs_staged", "drone_rgb_image": "node_local"},
        ),
        (
            "cephfs_staged",
            "cephfs",
            {"drone_multispectral": "cephfs", "drone_rgb_image": "cephfs"},
        ),
    ],
    ids=["default", "staged-multispectral", "record-mode-wins"],
)
def test_batch_approval_reads_the_multispectral_workspace_setting(
    monkeypatch: pytest.MonkeyPatch,
    setting: str | None,
    record_mode: str | None,
    expected: dict[str, str],
) -> None:
    """The run launcher setting picks the mode of multispectral sets that name none."""

    if setting is None:
        monkeypatch.delenv("MAP_DIRECT_ODM_MULTISPECTRAL_WORKSPACE_MODE", raising=False)
    else:
        monkeypatch.setenv("MAP_DIRECT_ODM_MULTISPECTRAL_WORKSPACE_MODE", setting)
    report = _report()
    if record_mode is not None:
        for record in report["set_validation"]["sets"]:
            record["workspace_mode"] = record_mode
    manifest = build_direct_odm_batch_approval_manifest(
        report, approved_by="operator", generated_at="2026-07-17T20:00:00+00:00"
    )
    assert {
        item["asset_class"]: item["workspace_mode"] for item in manifest["candidates"]
    } == (expected)


@pytest.mark.parametrize("setting", ["cephfs", "local", "staged"])
def test_batch_approval_refuses_another_multispectral_workspace_setting(
    monkeypatch: pytest.MonkeyPatch, setting: str
) -> None:
    """Only node_local and cephfs_staged are valid defaults for multispectral sets."""

    monkeypatch.setenv("MAP_DIRECT_ODM_MULTISPECTRAL_WORKSPACE_MODE", setting)
    with pytest.raises(ValueError, match="must be node_local or cephfs_staged"):
        build_direct_odm_batch_approval_manifest(
            _report(), approved_by="operator", generated_at="2026-07-17T20:00:00+00:00"
        )


def _report() -> dict[str, object]:
    """Return compact M3M records spanning the direct-batch classification boundary."""

    return {
        "files": m3m_file_rows("H4/2026-07-17/m3m/DJI_MS", 1, sidecars=0),
        "set_validation": {
            "sets": [
                _set("drone_multispectral", "DJI_MS", "ready", file_count=5),
                _set("drone_rgb_image", "DJI_RGB", "ready"),
                _set("drone_rgb_video", "DJI_VIDEO", "ready"),
                _set("drone_multispectral", "DJI_REVIEW", "needs_review"),
                _set(
                    "derived_raster",
                    "odm_orthophoto",
                    "ready",
                    relative_suffix="/derivatives/odm/odm_orthophoto",
                ),
            ]
        },
    }


def _set(
    asset_class: str,
    set_name: str,
    status: str,
    *,
    relative_suffix: str = "",
    file_count: int = 1,
) -> dict[str, object]:
    """Return one compact sorted M3M validation record."""

    relative = f"H4/2026-07-17/m3m/{set_name}{relative_suffix}"
    return {
        "asset_class": asset_class,
        "file_count": file_count,
        "modality": asset_class.removeprefix("drone_"),
        "path_metadata": {
            "block_id": "H4",
            "capture_date": "2026-07-17",
            "set_name": set_name,
            "source": "m3m",
        },
        "relative_set_path": relative,
        "set_prefix": f"IHV/SORTED/BLOCKS/{relative}",
        "status": status,
        "total_size": 20,
    }


H2 = "H2/2025-08-28/M3M/DJI_202508281444_003"
H4_NO_RGB = "H4/2025-12-16/m3m/DJI_202512161357_008"


def _family_report() -> dict[str, object]:
    """Return the report of H2 2025-08-28 `_003` and of a set with no RGB photo.

    H2 `_003` has 107 captures, each with four band TIFFs and one RGB JPG, and 4 sidecars: 539
    files. The other set has 107 captures of four band TIFFs only.
    """

    h2 = _set("drone_multispectral", "DJI_202508281444_003", "ready", file_count=539)
    h2.update(relative_set_path=H2, set_prefix=f"IHV/SORTED/BLOCKS/{H2}")
    other = _set("drone_multispectral", "DJI_202512161357_008", "ready", file_count=432)
    other.update(relative_set_path=H4_NO_RGB, set_prefix=f"IHV/SORTED/BLOCKS/{H4_NO_RGB}")
    return {
        "files": m3m_file_rows(H2, 107) + m3m_file_rows(H4_NO_RGB, 107, rgb=False),
        "set_validation": {"sets": [h2, other, _set("drone_rgb_image", "DJI_RGB", "ready")]},
    }


FOUR_BAND = {
    "source_image_selection": "m3m_four_band",
    "source_image_scope": "root_native_only",
    "processing_file_count": 428,
}


def test_a_multispectral_set_downloads_its_four_bands_and_leaves_each_rgb_photo() -> None:
    """The four-band count comes from the file rows: 107 captures make 428 band TIFFs."""

    manifest = build_direct_odm_batch_approval_manifest(
        _family_report(), approved_by="operator", generated_at="2026-12-24T12:00:00+00:00"
    )

    by_path = {item["relative_set_path"]: item for item in manifest["candidates"]}
    for path in (H2, H4_NO_RGB):
        assert {key: by_path[path][key] for key in FOUR_BAND} == FOUR_BAND
    assert (by_path[H2]["file_count"], by_path[H4_NO_RGB]["file_count"]) == (539, 432)
    rgb = by_path["H4/2026-07-17/m3m/DJI_RGB"]
    assert not set(FOUR_BAND) & set(rgb)
    rerun = approval_entry_for_prefix(_family_report(), f"IHV/SORTED/BLOCKS/{H2}")
    assert {key: rerun[key] for key in FOUR_BAND} == FOUR_BAND


def test_a_set_whose_file_rows_are_not_all_in_the_report_gets_no_count() -> None:
    """A new approval skips the set, and a rerun refuses it, rather than guess a count."""

    report = _family_report()
    report["files"] = [row for row in report["files"] if "_0107_" not in row["key"]]

    manifest = build_direct_odm_batch_approval_manifest(
        report, approved_by="operator", generated_at="2026-12-24T12:00:00+00:00"
    )

    skipped = {item["relative_set_path"]: item["reason"] for item in manifest["skipped_sets"]}
    assert skipped == {
        H2: "report_file_rows_incomplete",
        H4_NO_RGB: "report_file_rows_incomplete",
    }
    with pytest.raises(ValueError, match="lists 534 of the 539 files"):
        approval_entry_for_prefix(report, f"IHV/SORTED/BLOCKS/{H2}")


@pytest.mark.parametrize(
    "names,duplicates",
    [
        (["DJI_A", "DJI_A"], "drone-rgb-image-20260717-h4-dji-a"),
        (
            ["DJI_B", "DJI_A", "DJI_A", "DJI_B", "DJI_A"],
            "drone-rgb-image-20260717-h4-dji-a, drone-rgb-image-20260717-h4-dji-b",
        ),
        (["DJI_A", "DJI-A"], "drone-rgb-image-20260717-h4-dji-a"),
    ],
    ids=["repeated", "sorted-unique", "normalized-collision"],
)
def test_batch_approval_reports_each_duplicate_id_once(
    names: list[str], duplicates: str
) -> None:
    """Refuse colliding source identities with one sorted list of duplicate IDs."""

    report = {
        "set_validation": {"sets": [_set("drone_rgb_image", name, "ready") for name in names]}
    }
    with pytest.raises(ValueError) as error:
        build_direct_odm_batch_approval_manifest(
            report, approved_by="operator", generated_at="2026-07-17T20:00:00+00:00"
        )
    assert str(error.value) == f"direct ODM batch has duplicate dataset IDs: {duplicates}"


def _joint_record() -> dict[str, object]:
    """Return two complete M3M sources with inventory-bound header evidence."""

    record = _set("drone_multispectral", "joint", "ready")
    record["file_count"] = 20
    names = ["DJI_202607171200_001", "DJI_202607171230_002"]
    record["source_inputs"] = [
        {
            "source": name,
            "capture_date": "2026-07-17",
            "selected_native_images": 10,
            "source_manifest_sha256": str(index) * 64,
        }
        for index, name in enumerate(names, start=1)
    ]
    record["_evidence"] = {
        "sources": {
            name: {
                "source_manifest_sha256": str(index) * 64,
                "native_headers_checked": 10,
                "rgb_headers": 2,
                "missing_pitch": 0,
                "incomplete_families": 0,
                "non_nadir": [],
                "models": ["M3M"],
                "dimensions": [[5280, 3956]],
                "all_photo_clocks_match_names": True,
                "capture_uuid_present": True,
                "capture_uuids_unique": True,
                "mrk_registration_samples": 2,
                "mrk_match_method": "capture_id_timestamp",
                "mrk_max_delta_m": 0.01,
            }
            for index, name in enumerate(names, start=1)
        },
    }
    raw = json.dumps(record["_evidence"], sort_keys=True).encode()
    record["native_header_review"] = {
        "evidence_uri": "s3://ihv-cenic/reviews/native-headers.json",
        "evidence_sha256": hashlib.sha256(raw).hexdigest(),
    }
    return record


def _joint_decision(record: dict[str, object]) -> dict[str, object]:
    """Build a new approval from one proposed joint set."""

    proposed = copy.deepcopy(record)
    evidence = proposed.pop("_evidence")
    raw = json.dumps(evidence, sort_keys=True).encode()
    if "native_header_review" in proposed:
        proposed["native_header_review"]["evidence_sha256"] = hashlib.sha256(raw).hexdigest()
    return build_direct_odm_batch_approval_manifest(
        {"set_validation": {"sets": [proposed]}},
        approved_by="operator",
        generated_at="2026-07-17T20:00:00+00:00",
        native_header_evidence_loader=lambda uri: raw,
    )


def test_joint_approval_requires_complete_header_review() -> None:
    """Accept complete reviewed sources and retain their evidence in approval."""

    record = _joint_record()
    decision = _joint_decision(record)
    assert len(decision["candidates"]) == 1
    assert decision["candidates"][0]["native_header_review"] == record["native_header_review"]
    assert decision["summary"]["skipped_candidate_count"] == 0


def test_joint_approval_requires_loaded_evidence() -> None:
    """A review pointer alone cannot authorize a grouped source."""

    record = _joint_record()
    record.pop("_evidence")
    decision = build_direct_odm_batch_approval_manifest(
        {"set_validation": {"sets": [record]}}, approved_by="operator"
    )
    assert decision["candidates"] == []
    assert decision["skipped_sets"][0]["reason"] == "joint_native_header_evidence_unavailable"


def test_joint_approval_rejects_changed_evidence_bytes() -> None:
    """Bind the inspected review bytes to the approved source manifest."""

    record = _joint_record()
    raw = json.dumps(record.pop("_evidence"), sort_keys=True).encode() + b" "
    decision = build_direct_odm_batch_approval_manifest(
        {"set_validation": {"sets": [record]}},
        approved_by="operator",
        native_header_evidence_loader=lambda uri: raw,
    )
    assert decision["candidates"] == []
    assert decision["skipped_sets"][0]["reason"] == "joint_native_header_evidence_unavailable"


@pytest.mark.parametrize(
    "change,reason",
    [
        ("missing_review", "joint_native_header_review_required"),
        ("missing_member", "joint_native_header_sources_incomplete"),
        ("wrong_inventory", "joint_native_header_inventory_mismatch"),
        ("partial_headers", "joint_native_header_count_mismatch"),
        ("partial_native", "joint_native_header_count_mismatch"),
        ("boolean_count", "joint_native_header_count_mismatch"),
        ("understated_group", "joint_native_header_count_mismatch"),
        ("oblique", "joint_native_header_quality_failed"),
        ("band_gap", "joint_native_header_quality_failed"),
        ("mrk_mismatch", "joint_native_header_quality_failed"),
        ("mrk_index_match", "joint_native_header_quality_failed"),
        ("boolean_delta", "joint_native_header_quality_failed"),
        ("drop_native", "joint_native_image_exclusions_forbidden"),
    ],
)
def test_joint_approval_holds_incomplete_or_bad_sources(change: str, reason: str) -> None:
    """Keep mixed-view groups out of new approvals without dropping native frames."""

    record = copy.deepcopy(_joint_record())
    if change == "missing_review":
        del record["native_header_review"]
    elif change == "drop_native":
        record["excluded_native_image_names"] = ["bad-native.JPG"]
    elif change == "understated_group":
        record["file_count"] = 25
    else:
        sources = record["_evidence"]["sources"]
        first = sources["DJI_202607171200_001"]
        if change == "missing_member":
            del sources["DJI_202607171230_002"]
        elif change == "wrong_inventory":
            first["source_manifest_sha256"] = "f" * 64
        elif change == "partial_headers":
            first["rgb_headers"] = 1
        elif change == "partial_native":
            first["native_headers_checked"] = 9
        elif change == "boolean_count":
            first["missing_pitch"] = False
        elif change == "oblique":
            first["non_nadir"] = [["DJI_202607171200_0001_D.JPG", -23]]
        elif change == "band_gap":
            first["incomplete_families"] = 9
        elif change == "mrk_mismatch":
            first["mrk_max_delta_m"] = 51.47
        elif change == "mrk_index_match":
            first["mrk_match_method"] = "array_index"
        elif change == "boolean_delta":
            first["mrk_max_delta_m"] = True
    decision = _joint_decision(record)
    assert decision["candidates"] == []
    assert decision["skipped_sets"][0]["reason"] == reason


@pytest.mark.parametrize(
    "names",
    [
        ("DJI_202606051257_004", "DJI_202606051315_005"),
        ("DJI_202510021615_001", "DJI_202510021649_002"),
    ],
)
def test_held_joint_trials_remain_excluded(names: tuple[str, str]) -> None:
    """Keep both reviewed pairs excluded even with a clean review artifact."""

    record = _joint_record()
    record["path_metadata"]["capture_date"] = (
        names[0][4:8] + "-" + names[0][8:10] + "-" + names[0][10:12]
    )
    sources = record["_evidence"]["sources"]
    for index, member in enumerate(record["source_inputs"]):
        old = member["source"]
        member["source"] = names[index]
        member["capture_date"] = record["path_metadata"]["capture_date"]
        sources[names[index]] = sources.pop(old)
    decision = _joint_decision(record)
    assert decision["candidates"] == []
    assert decision["skipped_sets"][0]["reason"] == "joint_trial_excluded"


@pytest.mark.parametrize("signal", ["mission_name", "coverage_members"])
def test_incomplete_joint_membership_cannot_bypass_review(signal: str) -> None:
    """A group marker requires at least two explicit source members."""

    record = _joint_record()
    record["source_inputs"] = record["source_inputs"][:1]
    if signal == "mission_name":
        record["path_metadata"]["set_name"] = "mission-2026-07-17-h4"
    else:
        record["extracted_metadata"] = {
            "coverage_evidence": {
                "contributing_sources": ["DJI_202607171200_001", "DJI_202607171230_002"]
            }
        }
    decision = _joint_decision(record)
    assert decision["candidates"] == []
    assert decision["skipped_sets"][0]["reason"] == "joint_native_header_sources_incomplete"
