"""Run the Dagster jobs that rerun a published direct-ODM set and promote its map."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from dagster._core.storage.dagster_run import DagsterRun
from dagster._utils.tags import TagConcurrencyLimitsCounter

from dagster import DagsterInstance, DagsterRunStatus
from ingestion.dagster.dagster_report_queue import MediaReportRunCoordinator
from ingestion.dagster.direct_odm import rerun_jobs
from ingestion.dagster.direct_odm.run_tags import MANIFEST_RUN_TAG
from ingestion.odm.direct import batch_reruns, rerun_promotion
from tests.support.direct_odm_rerun_test_support import (
    PUBLISHED_ID,
    RERUN_ID,
    RERUN_PRODUCT_ID,
    SORTED_SET,
    SOURCE_ID,
    TOKEN,
    completed_rerun,
    manifest_entries,
    published_store,
    report_file,
    write_manifest,
)
from tests.support.map_ingestion_dagster_test_support import (
    dagster_instance_config,
    load_optional_dagster_definitions,
)

LIMIT = {"key": MANIFEST_RUN_TAG, "limit": 1}


def test_each_manifest_job_carries_the_manifest_tag() -> None:
    """The batch, rerun, and promote jobs share the tag of the concurrency limit."""
    definitions = load_optional_dagster_definitions()
    assert definitions is not None
    for name in (
        "map_direct_odm_batch_job",
        "map_direct_odm_rerun_job",
        "map_direct_odm_promote_job",
    ):
        assert definitions.resolve_job_def(name).tags[MANIFEST_RUN_TAG] == "true"


def test_the_instance_admits_one_manifest_run_at_a_time() -> None:
    """A queued manifest run waits while another one runs, and other runs do not."""
    config = dagster_instance_config()["run_coordinator"]["config"]
    assert LIMIT in config["tag_concurrency_limits"]
    limits = MediaReportRunCoordinator(**config).get_run_queue_config().tag_concurrency_limits
    assert LIMIT in limits
    tagged = {MANIFEST_RUN_TAG: "true"}
    running = DagsterRun(job_name="map_direct_odm_batch_job", run_id="batch", tags=tagged)
    rerun = DagsterRun(job_name="map_direct_odm_rerun_job", run_id="rerun", tags=tagged)
    other = DagsterRun(job_name="standalone_cluster_smoke_job", run_id="smoke", tags={})
    assert TagConcurrencyLimitsCounter(limits, [running]).is_blocked(rerun)
    assert not TagConcurrencyLimitsCounter(limits, [running]).is_blocked(other)
    assert not TagConcurrencyLimitsCounter(limits, []).is_blocked(rerun)


def test_auto_promotion_is_on_in_the_run_pods() -> None:
    """The batch tick promotes clean reruns, since the frontend hides superseded items."""
    env_vars = dagster_instance_config()["run_launcher"]["config"]["env_vars"]
    assert f"{rerun_promotion.AUTO_PROMOTE_ENV}=true" in env_vars


def _rerun_config(tmp_path: Path, manifest: Path, requests: list[dict[str, Any]]) -> dict:
    """Return the run config of the rerun job for the local catalog of the set."""
    published_store(tmp_path)
    config = {
        "approved_by": "operator",
        "requests": requests,
        "approval_manifest_path": str(manifest),
        "report_root": str(tmp_path),
        "metadata_report": str(report_file(tmp_path)),
        "store_kind": "local",
        "store_root": str(tmp_path / "catalog"),
    }
    return {"ops": {"add_direct_odm_reruns": {"config": config}}}


@pytest.fixture
def s3_doubles(monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer the S3 folder check and the published COG probe of an add."""
    monkeypatch.setattr(batch_reruns, "s3_prefix_is_empty", lambda _prefix: True)
    monkeypatch.setattr(batch_reruns, "public_asset_is_available", lambda _uri: True)


@pytest.mark.usefixtures("s3_doubles")
def test_the_rerun_job_adds_each_request_and_fails_on_a_refusal(tmp_path: Path) -> None:
    """Each good request is added, and the run fails with each refusal in its metadata."""
    manifest = write_manifest(tmp_path)
    requests = [
        {"dataset_id": SOURCE_ID, "run_token": TOKEN, "reason": "a", "auto_promote": True},
        {"dataset_id": SOURCE_ID, "run_token": "Bad Token", "reason": "b"},
        {
            "dataset_id": SOURCE_ID,
            "run_token": "pose-1224",
            "reason": "c",
            "allow_oblique": True,
            "pose_recipe": "on",
            "heading_offset": -2.5,
            "keep_workspace": True,
        },
    ]

    with DagsterInstance.ephemeral() as instance:
        result = rerun_jobs.map_direct_odm_rerun_job.execute_in_process(
            run_config=_rerun_config(tmp_path, manifest, requests),
            instance=instance,
            raise_on_error=False,
        )

    assert not result.success
    failure = result.failure_data_for_node("add_direct_odm_reruns")
    assert "1 of 3 rerun requests were refused" in failure.user_failure_data.description
    metadata = failure.user_failure_data.metadata
    refused = metadata["refused"].data
    assert [(item["run_token"], item["reason"][:11]) for item in refused] == [
        ("Bad Token", "ValueError:")
    ]
    assert [item["dataset_id"] for item in metadata["added"].data] == [
        RERUN_ID,
        f"{SOURCE_ID}-pose-1224",
    ]
    entries = manifest_entries(manifest)
    assert entries[RERUN_ID]["auto_promote"] is True
    oblique = entries[f"{SOURCE_ID}-pose-1224"]
    assert (oblique["allow_oblique"], oblique["heading_offset"]) == (True, -2.5)
    assert (oblique["pose_recipe"], oblique["keep_workspace"]) == ("on", True)


@pytest.mark.usefixtures("s3_doubles")
def test_the_rerun_job_succeeds_when_each_request_is_added(tmp_path: Path) -> None:
    """The run output lists the added entries, each read from its current sorted folder."""
    manifest = write_manifest(tmp_path)
    requests = [{"dataset_id": SOURCE_ID, "run_token": TOKEN, "reason": "recipe rerun"}]

    with DagsterInstance.ephemeral() as instance:
        result = rerun_jobs.map_direct_odm_rerun_job.execute_in_process(
            run_config=_rerun_config(tmp_path, manifest, requests), instance=instance
        )

    summary = result.output_for_node("add_direct_odm_reruns")
    assert [item["dataset_id"] for item in summary["added"]] == [RERUN_ID]
    assert summary["added"][0]["set_prefix"] == SORTED_SET
    assert summary["added"][0]["published_map"] == PUBLISHED_ID
    assert (summary["refused"], summary["overlapping"]) == ([], [])
    assert result.dagster_run.tags[MANIFEST_RUN_TAG] == "true"


def _promote_config(tmp_path: Path, manifest: Path, **changes: Any) -> dict:
    """Return the run config of the promote job for a local catalog."""
    config = {
        "dataset_id": RERUN_ID,
        "reason": "we reviewed the flagged map",
        "accept_flagged": True,
        "store_kind": "local",
        "store_root": str(tmp_path / "catalog"),
        "approval_manifest_path": str(manifest),
        "report_root": str(tmp_path),
    } | changes
    return {"ops": {"promote_direct_odm_rerun": {"config": config}}}


def test_the_promote_job_promotes_a_held_rerun_and_records_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A flagged review needs ``accept_flagged``. Then the rerun is listed and recorded."""
    manifest, store = completed_rerun(tmp_path, auto_promote=True)
    monkeypatch.setattr(rerun_promotion, "public_asset_is_available", lambda _uri: True)
    monkeypatch.setattr(rerun_promotion, "read_review", lambda _cog: {"status": "flagged"})
    job = rerun_jobs.map_direct_odm_promote_job

    with DagsterInstance.ephemeral() as instance:
        held = job.execute_in_process(
            run_config=_promote_config(tmp_path, manifest, accept_flagged=False),
            instance=instance,
            raise_on_error=False,
        )
        result = job.execute_in_process(
            run_config=_promote_config(tmp_path, manifest), instance=instance
        )

    assert not held.success
    output = result.output_for_node("promote_direct_odm_rerun")
    assert (output["dataset_id"], output["archived"]) == (RERUN_PRODUCT_ID, [PUBLISHED_ID])
    entry = manifest_entries(manifest)[RERUN_ID]
    assert entry["promotion"] == "promoted"
    assert entry["promotion_evidence"]["by"] == "map_direct_odm_promote_job"
    assert store.dataset_queries.load(RERUN_PRODUCT_ID).stac_listed is True
    assert store.dataset_queries.load(PUBLISHED_ID).stac_listed is False


def test_the_promote_job_waits_for_a_started_manifest_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A started batch run fails the promote run before it reads the catalog."""
    manifest, store = completed_rerun(tmp_path, auto_promote=True)
    before = manifest.read_text()
    monkeypatch.setattr(
        rerun_promotion, "read_review", lambda _cog: pytest.fail("the job read the review")
    )

    with DagsterInstance.ephemeral() as instance:
        instance.add_run(
            DagsterRun(
                job_name="map_direct_odm_batch_job",
                run_id="batch-run",
                status=DagsterRunStatus.STARTED,
                tags={MANIFEST_RUN_TAG: "true"},
            )
        )
        result = rerun_jobs.map_direct_odm_promote_job.execute_in_process(
            run_config=_promote_config(tmp_path, manifest),
            instance=instance,
            raise_on_error=False,
        )

    assert not result.success
    failure = result.failure_data_for_node("promote_direct_odm_rerun")
    assert "batch-run" in failure.user_failure_data.description
    assert manifest.read_text() == before
    assert json.loads(before)["candidates"]
    assert store.dataset_queries.load(PUBLISHED_ID).stac_listed is True
