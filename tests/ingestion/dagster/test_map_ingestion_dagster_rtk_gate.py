"""Check the source RTK guard in the required isolated Dagster runtime."""

from types import SimpleNamespace

import pytest

from ingestion.odm.direct_odm_rtk_summary import SourceRtkSummaryError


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
