"""Tests for direct ODM batch Kubernetes Job rendering."""

from __future__ import annotations

from map.ingestion.direct_odm_batch_jobs import (
    build_direct_odm_job,
    build_fullres_cog_job,
    direct_odm_job_name,
    fullres_cog_job_name,
)


def test_batch_jobs_preserve_full_resolution_resources_and_paths() -> None:
    """The rendered direct and COG Jobs keep the proven production profile."""

    entry = _entry()
    direct = build_direct_odm_job(entry, batch_id="20260717-45-image-sets")
    cog = build_fullres_cog_job(entry, _product(), batch_id="20260717-45-image-sets")

    process = direct["spec"]["template"]["spec"]["containers"][0]
    assert process["resources"]["limits"]["nvidia.com/gpu"] == "1"
    assert process["resources"]["requests"] == {
        "cpu": "32",
        "memory": "160Gi",
        "ephemeral-storage": "100Gi",
    }
    assert "--radiometric-calibration camera" in process["args"][0]
    source_uri = (
        "s3:ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-01-08/m3m/"
        "DJI_202601081557_002/"
    )
    assert source_uri in direct["spec"]["template"]["spec"]["initContainers"][0]["args"][0]
    assert cog["metadata"]["name"] == fullres_cog_job_name(entry["dataset_id"])
    assert "IHV/PUBLISHED/COG/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002" in (
        cog["spec"]["template"]["spec"]["containers"][1]["args"][0]
    )


def test_batch_job_names_are_stable_kubernetes_names() -> None:
    """Dataset-derived names remain bounded and distinct across job stages."""

    dataset_id = "drone-multispectral-20260108-h4-dji-202601081557-002"
    direct = direct_odm_job_name(dataset_id)
    cog = fullres_cog_job_name(dataset_id)

    assert len(direct) <= 63
    assert len(cog) <= 63
    assert direct != cog


def _entry() -> dict[str, str]:
    """Return a representative approved multispectral entry."""

    return {
        "asset_class": "drone_multispectral",
        "dataset_id": "drone-multispectral-20260108-h4-dji-202601081557-002",
        "set_prefix": "IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002",
    }


def _product() -> dict[str, str]:
    """Return the corresponding planned direct and published output locations."""

    return {
        "odm_orthophoto_uri": (
            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-01-08/m3m/"
            "DJI_202601081557_002/derivatives/odm/odm_orthophoto/odm_orthophoto.tif"
        ),
        "storage_uri": (
            "s3://ihv-cenic/IHV/PUBLISHED/COG/BLOCKS/H4/2026-01-08/m3m/"
            "DJI_202601081557_002/odm_orthophoto.cog.tif"
        ),
    }
