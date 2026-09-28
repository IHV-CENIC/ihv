"""RTK source-position publication gate regressions."""

import json
from types import SimpleNamespace

import pytest

import ingestion.direct_odm_batch_registration as direct_odm_batch_registration
from ingestion.direct_odm_metadata_job import ORIENTATION_PREFLIGHT_VERSION


@pytest.mark.parametrize(
    ("review", "expected_reason"),
    [
        (None, "source_position_review_required"),
        ({"status": "approved_for_visual_publication"}, "source_position_review_stale"),
        (
            {
                "status": "hold",
                "source_manifest_sha256": "a" * 64,
                "position_conflict_observed": True,
            },
            "source_position_conflict_hold",
        ),
    ],
)
def test_flagged_odm_product_waits_for_position_review(
    monkeypatch, tmp_path, review, expected_reason
) -> None:
    """A flagged source cannot reach catalog registration without a current review."""

    monkeypatch.setattr(
        direct_odm_batch_registration, "_public_asset_is_available", lambda _uri: True
    )
    monkeypatch.setattr(
        direct_odm_batch_registration, "_gate_odm_geometry", lambda *_args: True
    )
    monkeypatch.setattr(
        direct_odm_batch_registration,
        "_verify_public_cog",
        lambda *_args: {"status": "verified", "spatial_metadata": {}},
    )
    monkeypatch.setattr(
        direct_odm_batch_registration, "_gate_cog_coverage", lambda *_args: True
    )
    monkeypatch.setattr(
        direct_odm_batch_registration,
        "_catalog_store",
        lambda **_kwargs: pytest.fail("catalog opened before position review"),
    )
    product = {
        "processing_metadata": {
            "source_rtk_summary": {
                "position_review_required": True,
                "source_manifest_sha256": "a" * 64,
                "evidence_uri": "s3://ihv-cenic/example/odm-source-rtk-summary.json",
            }
        }
    }
    monkeypatch.setattr(
        direct_odm_batch_registration,
        "bind_published_rtk_summary",
        lambda _plan: {"orthomosaic_products": [product]},
    )
    execution = {
        "state": "awaiting_public_cog",
        "report_paths": {"plan": str(tmp_path / "plan.json")},
        "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
    }
    entry = {"dataset_id": "rgb-example"}
    if review is not None:
        entry["position_review"] = review
    transition = SimpleNamespace(
        entry=entry,
        execution=execution,
        plan={"orthomosaic_products": [product]},
        product={"public_asset_uri": "https://example.test/cog.tif"},
        context=SimpleNamespace(report_directory=tmp_path, titiler_url="https://example.test"),
        dataset_id="rgb-example",
        result=lambda: {"dataset_id": "rgb-example", "state": execution["state"]},
    )

    result = direct_odm_batch_registration.register_publication(transition)

    assert result["state"] == "awaiting_public_cog"
    assert execution["reason"] == expected_reason
    assert execution["source_manifest_sha256"] == "a" * 64
    assert json.loads((tmp_path / "plan.json").read_text()) == {
        "orthomosaic_products": [product]
    }
