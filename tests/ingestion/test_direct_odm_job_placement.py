"""Direct-ODM stage Jobs avoid the `dagster-runs` exclusion profile and prefer us-west."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from ingestion.odm.direct_odm_batch_process_job import build_direct_odm_job
from ingestion.odm.direct_odm_batch_transfer_jobs import build_direct_odm_transfer_job
from ingestion.odm.direct_odm_local_job import (
    build_local_odm_job,
    build_local_odm_metadata_job,
)
from ingestion.odm.direct_odm_metadata_job import build_odm_metadata_job
from ingestion.odm.direct_odm_retry_jobs import (
    build_retry_metadata_job,
    build_retry_processor,
)
from ingestion.odm.fullres_cog_jobs import build_fullres_cog_job
from tests.support.direct_odm_job_test_support import (
    direct_odm_entry,
    local_rgb_entry,
    stage_node_affinity,
)
from tests.support.k8s_manifest_support import pod_spec_of

COG_PRODUCT = {
    "odm_orthophoto_uri": "s3://ihv-cenic/IHV/PUBLISHED/example/odm_orthophoto.tif",
    "storage_uri": "s3://ihv-cenic/IHV/PUBLISHED/example/odm_orthophoto.cog.tif",
}
STAGE_JOBS: dict[str, Callable[[], dict[str, Any]]] = {
    "metadata": lambda: build_odm_metadata_job(direct_odm_entry(), batch_id="placement"),
    "processor": lambda: build_direct_odm_job(direct_odm_entry(), batch_id="placement"),
    "download": lambda: build_direct_odm_transfer_job(
        direct_odm_entry(), stage="source-download", batch_id="placement"
    ),
    "upload": lambda: build_direct_odm_transfer_job(
        direct_odm_entry(), stage="workspace-upload", batch_id="placement"
    ),
    "local metadata": lambda: build_local_odm_metadata_job(
        {**local_rgb_entry(), "workspace_mode": "node_local"},
        batch_id="placement",
        job_name="map-odm-metadata-rgb-example-placement",
    ),
    "local processor": lambda: build_local_odm_job(local_rgb_entry(), batch_id="placement"),
    "cog": lambda: build_fullres_cog_job(
        direct_odm_entry(), COG_PRODUCT, batch_id="placement"
    ),
}


RETRY_JOBS: dict[str, Callable[[str], dict[str, Any]]] = {
    "processor": lambda node: build_retry_processor(
        direct_odm_entry(),
        retry_token="placement",
        previous_job_name="map-odm-placement",
        excluded_node=node,
    ),
    "local processor": lambda node: build_retry_processor(
        {**local_rgb_entry(), "workspace_mode": "node_local"},
        retry_token="placement",
        previous_job_name="map-local-odm-placement",
        excluded_node=node,
    ),
    "metadata": lambda node: build_retry_metadata_job(
        direct_odm_entry(), job_name="map-odm-metadata-placement-retry", excluded_node=node
    ),
    "local metadata": lambda node: build_retry_metadata_job(
        {**local_rgb_entry(), "workspace_mode": "node_local"},
        job_name="map-odm-metadata-rgb-example-retry",
        excluded_node=node,
    ),
}


@pytest.mark.parametrize("stage", STAGE_JOBS)
def test_stage_job_avoids_the_exclusion_profile_and_prefers_us_west(stage: str) -> None:
    """A stage Job must avoid the `dagster-runs` exclusion profile and prefer us-west."""
    pod = pod_spec_of(STAGE_JOBS[stage]())

    assert pod["affinity"]["nodeAffinity"] == stage_node_affinity()


@pytest.mark.parametrize("stage", RETRY_JOBS)
def test_retry_job_keeps_the_stage_rules_and_avoids_the_failed_node(stage: str) -> None:
    """A retry Job must keep the stage rules and also avoid the node of the failed attempt."""
    pod = pod_spec_of(RETRY_JOBS[stage]("failed.example.org"))

    assert pod["affinity"]["nodeAffinity"] == stage_node_affinity("failed.example.org")
