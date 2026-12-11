"""Tests for full-resolution COG Kubernetes Job rendering and ownership."""

from __future__ import annotations

from pathlib import Path

import pytest

import ingestion.odm.direct_odm_batch_process_job as direct_odm_batch_process_job
import ingestion.odm.direct_odm_batch_publication as direct_odm_batch_publication
import ingestion.odm.direct_odm_batch_transitions as direct_odm_batch_transitions
import ingestion.odm.fullres_cog_jobs as fullres_cog_jobs
from ingestion.odm.direct_odm_batch_job_support import direct_odm_job_name
from ingestion.odm.fullres_cog_jobs import (
    FULLRES_COG_JOB_NAMESPACE,
    FULLRES_COG_PROCESS_IMAGE,
    build_fullres_cog_job,
    fullres_cog_job_name,
)
from tests.support.k8s_manifest_support import pod_spec_of


def test_fullres_cog_job_preserves_resources_paths_and_fail_fast_stages() -> None:
    """Render the proven download, conversion, and verified publication contract."""

    entry = _entry()
    cog = build_fullres_cog_job(
        entry,
        _product(),
        batch_id="20260717-45-image-sets",
    )

    assert cog["metadata"]["namespace"] == FULLRES_COG_JOB_NAMESPACE
    assert cog["metadata"]["name"] == fullres_cog_job_name(entry["dataset_id"])
    pod_spec = pod_spec_of(cog)
    assert [container["name"] for container in pod_spec["initContainers"]] == [
        "download",
        "cog",
    ]
    assert [container["name"] for container in pod_spec["containers"]] == ["upload"]

    download, worker = pod_spec["initContainers"]
    upload = pod_spec["containers"][0]
    assert worker["image"] == FULLRES_COG_PROCESS_IMAGE
    assert worker["env"] == [{"name": "GDAL_CACHEMAX", "value": "8192"}]
    assert worker["resources"]["requests"]["memory"] == "64Gi"
    assert "NUM_THREADS=8" in worker["args"][0]
    assert ".cog-status" not in worker["args"][0]
    assert ".cog-status" not in upload["args"][0]
    assert upload["resources"] == {
        "requests": {
            "cpu": "1",
            "memory": "2Gi",
            "ephemeral-storage": "2Gi",
        },
        "limits": {
            "cpu": "1",
            "memory": "2Gi",
            "ephemeral-storage": "10Gi",
        },
    }
    assert "IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002" in upload["args"][0]
    for container in (download, worker, upload):
        assert "\n+  " not in container["args"][0]


def test_fullres_cog_job_name_is_bounded_and_distinct_from_direct_odm() -> None:
    """Keep the COG publication stage addressable independently from ODM processing."""

    dataset_id = "drone-multispectral-20260108-h4-dji-202601081557-002"
    cog_name = fullres_cog_job_name(dataset_id)
    direct_name = direct_odm_job_name(dataset_id)

    assert len(cog_name) <= 63
    assert cog_name != direct_name


def test_fullres_cog_job_rejects_noncanonical_s3_locations() -> None:
    """Fail before rendering a publication Job for an unexpected S3 authority."""

    with pytest.raises(ValueError, match="expected ihv-cenic S3 URI"):
        build_fullres_cog_job(
            _entry(),
            _product() | {"storage_uri": "s3://unexpected-bucket/orthomosaic.cog.tif"},
            batch_id="invalid-location",
        )


def test_fullres_cog_job_reuses_canonical_s3_normalization() -> None:
    """Normalize scheme and key separators before rendering rclone commands."""

    product = _product()
    product["odm_orthophoto_uri"] = "S3://ihv-cenic//IHV/SORTED/source.tif"

    cog = build_fullres_cog_job(
        _entry(),
        product,
        batch_id="normalized-location",
    )

    download = pod_spec_of(cog)["initContainers"][0]
    assert "'s3:ihv-cenic/IHV/SORTED/source.tif'" in download["args"][0]
    source = Path(fullres_cog_jobs.__file__).read_text(encoding="utf-8")
    assert 'removeprefix("s3://ihv-cenic/")' not in source
    assert "_parse_s3_uri" in source


def test_fullres_cog_rendering_stays_on_its_direct_owner() -> None:
    """Keep COG rendering out of direct-ODM workspace Jobs and facade exports."""

    direct_source = Path(direct_odm_batch_process_job.__file__).read_text(encoding="utf-8")
    publication_source = Path(direct_odm_batch_publication.__file__).read_text(
        encoding="utf-8"
    )
    transition_source = Path(direct_odm_batch_transitions.__file__).read_text(encoding="utf-8")

    assert fullres_cog_jobs.__all__ == [
        "FULLRES_COG_JOB_NAMESPACE",
        "FULLRES_COG_PROCESS_IMAGE",
        "build_fullres_cog_job",
        "fullres_cog_job_name",
    ]
    assert not hasattr(direct_odm_batch_process_job, "build_fullres_cog_job")
    assert not hasattr(direct_odm_batch_process_job, "fullres_cog_job_name")
    assert "def build_fullres_cog_job" not in direct_source
    assert "def _cog_container" not in direct_source
    assert "from ingestion.odm.fullres_cog_jobs import" in publication_source
    assert "from ingestion.odm.fullres_cog_jobs import" not in transition_source


def _entry() -> dict[str, str]:
    """Return one representative approved multispectral entry."""

    return {
        "dataset_id": "drone-multispectral-20260108-h4-dji-202601081557-002",
    }


def _product() -> dict[str, str]:
    """Return the planned ODM source and public COG destinations."""

    return {
        "odm_orthophoto_uri": (
            "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/"
            "DJI_202601081557_002/derivatives/odm/odm_orthophoto/odm_orthophoto.tif"
        ),
        "storage_uri": (
            "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/"
            "DJI_202601081557_002/odm_orthophoto.cog.tif"
        ),
    }
