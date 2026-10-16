"""Standalone sorted ODM registration must use source-bound RTK evidence."""

from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import pytest

from ingestion.direct_odm_rtk_summary import SourceRtkSummaryError
from ingestion.sorted_odm_rtk_gate import prepare_verified_sorted_odm_plan


def _planned_product(
    tmp_path, *, asset_class: str, flag: int, age: float, legacy_review: bool = True
):
    prefix = "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/example"
    summary = {
        "schema": 1,
        "asset_class": asset_class,
        "photo_count": 1,
        "header_read_limit_bytes": 1024 * 1024,
        "xmp_header_count": 1,
        "rtk_flag_counts": {str(flag): 1},
        "solution_counts": {
            "fixed": int(flag == 50),
            "float": int(flag == 34),
            "unknown": int(flag not in (34, 50)),
        },
        "correction_age_seconds": {
            "known_count": 1,
            "unknown_count": 0,
            "above_10_count": int(age > 10),
            "min": age,
            "max": age,
        },
        "position_review_required": legacy_review and (flag != 50 or age > 10),
    }
    summary_raw = json.dumps(summary).encode()
    manifest = {
        "schema": 1,
        "photos": 1,
        "cache_sha256": "a" * 64,
        "rtk_summary_sha256": hashlib.sha256(summary_raw).hexdigest(),
    }
    manifest_raw = json.dumps(manifest).encode()
    artifacts = {
        prefix + "/derivatives/odm/odm-source-rtk-summary.json": summary_raw,
        prefix + "/derivatives/odm/odm-metadata-source-sha256.json": manifest_raw,
    }
    plan = {
        "orthomosaic_products": [
            {
                "source_asset_class": asset_class,
                "source_set_id": "source-example",
                "storage_uri": prefix + "/odm_orthophoto.cog.tif",
                "processing_metadata": {"absolute_accuracy_status": "unverified"},
            }
        ]
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    return path, artifacts, hashlib.sha256(manifest_raw).hexdigest()


def test_standalone_registration_plan_requires_uploaded_source_evidence(tmp_path) -> None:
    """A planned derived COG cannot register from the unbound catalog plan."""

    path, _artifacts, _digest = _planned_product(
        tmp_path, asset_class="drone_rgb_image", flag=50, age=2.4
    )
    before = path.read_bytes()

    with pytest.raises(SourceRtkSummaryError, match="unavailable"):
        prepare_verified_sorted_odm_plan(path, bytes_loader={}.__getitem__)

    assert path.read_bytes() == before


def test_standalone_fixed_rgb_plan_binds_verified_summary(tmp_path) -> None:
    """A fixed RGB source can proceed with its manifest-bound summary."""

    path, artifacts, digest = _planned_product(
        tmp_path, asset_class="drone_rgb_image", flag=50, age=2.4
    )

    prepared = prepare_verified_sorted_odm_plan(path, bytes_loader=artifacts.__getitem__)

    evidence = prepared["orthomosaic_products"][0]["processing_metadata"]["source_rtk_summary"]
    assert evidence["solution_counts"] == {"fixed": 1, "float": 0, "unknown": 0}
    assert evidence["source_manifest_sha256"] == digest
    assert json.loads(path.read_text()) == prepared


@pytest.mark.parametrize("asset_class", ["drone_rgb_image", "drone_multispectral"])
@pytest.mark.parametrize("legacy_review", [False, True])
@pytest.mark.parametrize("flag", [50, 34, 0])
def test_rtk_status_and_old_corrections_register_without_review_and_keep_bound_evidence(
    tmp_path, asset_class: str, legacy_review: bool, flag: int
) -> None:
    """Old and new source reports apply the same current correction-age policy."""

    path, artifacts, digest = _planned_product(
        tmp_path,
        asset_class=asset_class,
        flag=flag,
        age=64.4,
        legacy_review=legacy_review,
    )
    original_artifacts = dict(artifacts)

    prepared = prepare_verified_sorted_odm_plan(
        path,
        bytes_loader=artifacts.__getitem__,
    )

    evidence = prepared["orthomosaic_products"][0]["processing_metadata"]["source_rtk_summary"]
    assert evidence["position_review_required"] is False
    assert evidence["source_manifest_sha256"] == digest
    assert evidence["correction_age_seconds"]["above_10_count"] == 1
    assert evidence["correction_age_seconds"]["max"] == 64.4
    assert artifacts == original_artifacts
    assert (
        prepared["orthomosaic_products"][0]["processing_metadata"]["absolute_accuracy_status"]
        == "unverified"
    )
    assert json.loads(path.read_text()) == prepared


@pytest.mark.parametrize("flag", [34, 0])
def test_standalone_optional_review_keeps_source_binding_and_conflict_hold(
    tmp_path, flag: int
) -> None:
    """Optional reviews retain source identity and explicit conflict checks."""

    path, artifacts, digest = _planned_product(
        tmp_path, asset_class="drone_multispectral", flag=flag, age=23.8
    )
    before = path.read_bytes()
    loader = artifacts.__getitem__

    prepared = prepare_verified_sorted_odm_plan(path, bytes_loader=loader)
    assert (
        prepared["orthomosaic_products"][0]["processing_metadata"]["source_rtk_summary"][
            "position_review_required"
        ]
        is False
    )
    path.write_bytes(before)

    review_path = tmp_path / "review.json"
    review = {
        "schema_version": 1,
        "source_set_id": "source-example",
        "position_review": {
            "status": "approved_for_visual_publication",
            "intended_use": "visual",
            "position_conflict_observed": False,
            "source_manifest_sha256": digest,
            "reviewed_by": "operator@example.test",
            "reviewed_at": "2026-09-27T12:00:00Z",
            "note": "Source position matches the reviewed rows and boundary.",
        },
    }
    review_path.write_text(json.dumps({**review, "source_set_id": "other-source"}))
    with pytest.raises(SourceRtkSummaryError, match="source_position_review_stale"):
        prepare_verified_sorted_odm_plan(
            path, position_review_path=review_path, bytes_loader=loader
        )
    review_path.write_text(json.dumps(review))

    prepared = prepare_verified_sorted_odm_plan(
        path, position_review_path=review_path, bytes_loader=loader
    )

    evidence = prepared["orthomosaic_products"][0]["processing_metadata"]["source_rtk_summary"]
    assert evidence["position_review_required"] is False
    assert evidence["source_manifest_sha256"] == digest
    assert prepared["source_position_review"] == review
    assert json.loads(path.read_text()) == prepared

    review["position_review"]["position_conflict_observed"] = True
    review_path.write_text(json.dumps(review))
    before = path.read_bytes()
    with pytest.raises(SourceRtkSummaryError, match="source_position_conflict_hold"):
        prepare_verified_sorted_odm_plan(
            path, position_review_path=review_path, bytes_loader=loader
        )
    assert path.read_bytes() == before


def test_standalone_source_only_plan_does_not_require_orthomosaic_evidence(tmp_path) -> None:
    """Source-only registration still works when the plan has no derived raster."""

    path = tmp_path / "source-only.json"
    path.write_text(
        json.dumps({"sets": [{"set_id": "source-example"}], "orthomosaic_products": []})
    )

    result = prepare_verified_sorted_odm_plan(path)

    assert result["orthomosaic_products"] == []


def test_dagster_registration_stage_holds_before_catalog_write(monkeypatch, tmp_path) -> None:
    """The standalone asset must run the source gate before opening its catalog."""

    pytest.importorskip("dagster")
    import ingestion.dagster.dagster_sorted_odm_assets as assets

    def missing_summary(_path, *, position_review_path):
        assert position_review_path == ""
        raise SourceRtkSummaryError("ODM source RTK artifacts are unavailable")

    monkeypatch.setattr(assets, "_prepare_verified_plan", missing_summary)
    monkeypatch.setattr(
        assets,
        "_catalog_store",
        lambda **_kwargs: pytest.fail("catalog opened before source evidence"),
    )
    stage = assets.map_sorted_odm_02_stac_registration.op.compute_fn.decorated_fn

    with pytest.raises(SourceRtkSummaryError, match="unavailable"):
        list(
            stage(SimpleNamespace(op_config={}), {"output_path": str(tmp_path / "plan.json")})
        )
