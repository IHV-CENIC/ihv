"""Run the Dagster jobs that rerun a published direct-ODM set, promote its map, and requeue."""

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
    """The batch, rerun, retry, promote, and requeue jobs share the tag of the limit."""
    definitions = load_optional_dagster_definitions()
    assert definitions is not None
    for name in (
        "map_direct_odm_batch_job",
        "map_direct_odm_rerun_job",
        "map_direct_odm_retry_job",
        "map_direct_odm_promote_job",
        "map_direct_odm_requeue_publication_job",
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
            "accept_heading_scatter": True,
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
    assert oblique["accept_heading_scatter"] is True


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


@pytest.mark.usefixtures("s3_doubles")
def test_the_rerun_job_takes_a_mesh_size_and_a_workspace_to_reuse(tmp_path: Path) -> None:
    """A finer-mesh rerun can start at products from the upload of a completed run."""
    from ingestion.odm.direct.metadata_job import ORIENTATION_PREFLIGHT_VERSION

    manifest = write_manifest(tmp_path)
    first = [{"dataset_id": SOURCE_ID, "run_token": "pose-1224", "reason": "pose rerun"}]
    with DagsterInstance.ephemeral() as instance:
        rerun_jobs.map_direct_odm_rerun_job.execute_in_process(
            run_config=_rerun_config(tmp_path, manifest, first), instance=instance
        )
    data = json.loads(manifest.read_text())
    for entry in data["candidates"]:
        if entry["dataset_id"] == f"{SOURCE_ID}-pose-1224":
            entry["execution"] = {
                "state": "completed",
                "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
            }
    manifest.write_text(json.dumps(data))
    requests = [
        {
            "dataset_id": SOURCE_ID,
            "run_token": "mesh-0101",
            "reason": "finer mesh",
            "odm_mesh_size": 1_000_000,
            "reuse_workspace_of": f"{SOURCE_ID}-pose-1224",
        }
    ]

    with DagsterInstance.ephemeral() as instance:
        result = rerun_jobs.map_direct_odm_rerun_job.execute_in_process(
            run_config=_rerun_config(tmp_path, manifest, requests), instance=instance
        )

    assert result.success
    entry = manifest_entries(manifest)[f"{SOURCE_ID}-mesh-0101"]
    assert entry["odm_mesh_size"] == 1_000_000
    assert entry["reuse_workspace_of"] == f"{SOURCE_ID}-pose-1224"
    assert entry["workspace_mode"] == "cephfs_staged"


@pytest.mark.usefixtures("s3_doubles")
def test_the_rerun_job_takes_a_map_of_several_sets_in_place_of_a_set(tmp_path: Path) -> None:
    """map_id names a map of several sets. A map of one set and a request of neither fail."""
    manifest = write_manifest(tmp_path)
    requests = [
        {"map_id": PUBLISHED_ID, "run_token": TOKEN, "reason": "group rerun"},
        {"run_token": TOKEN, "reason": "no source"},
    ]

    with DagsterInstance.ephemeral() as instance:
        result = rerun_jobs.map_direct_odm_rerun_job.execute_in_process(
            run_config=_rerun_config(tmp_path, manifest, requests),
            instance=instance,
            raise_on_error=False,
        )

    failure = result.failure_data_for_node("add_direct_odm_reruns")
    refused = failure.user_failure_data.metadata["refused"].data
    assert [item["dataset_id"] for item in refused] == [PUBLISHED_ID, ""]
    assert "a map of several sets" in refused[0]["reason"]
    assert "not both" in refused[1]["reason"]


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


def _requeue_case(tmp_path: Path) -> tuple[Path, dict]:
    """Write a manifest with one rerun that the coverage review failed, and its run config."""
    review = tmp_path / "direct-odm-batch" / f"{RERUN_ID}-cog-coverage-review.json"
    review.parent.mkdir(parents=True)
    review.write_text(
        json.dumps({"status": "failed", "reason": "cog_boundary_coverage_incomplete"})
    )
    execution = {
        "state": "failed",
        "reason": "cog_boundary_coverage_incomplete",
        "report_paths": {"cog_coverage_review": str(review)},
    }
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"candidates": [{"dataset_id": RERUN_ID, "execution": execution}]})
    )
    config = {
        "dataset_ids": [RERUN_ID, "missing"],
        "approved_by": "operator",
        "reason": "the review now holds a rerun to its published map",
        "approval_manifest_path": str(manifest),
        "report_root": str(tmp_path),
    }
    return manifest, {"ops": {"requeue_direct_odm_publications": {"config": config}}}


def test_the_requeue_job_sends_a_failed_publication_back_and_fails_on_a_refusal(
    tmp_path: Path,
) -> None:
    """The failed rerun waits for registration, and the unknown ID fails the run."""
    manifest, run_config = _requeue_case(tmp_path)

    with DagsterInstance.ephemeral() as instance:
        result = rerun_jobs.map_direct_odm_requeue_publication_job.execute_in_process(
            run_config=run_config, instance=instance, raise_on_error=False
        )

    assert not result.success
    failure = result.failure_data_for_node("requeue_direct_odm_publications")
    assert "1 of 2 refused" in failure.user_failure_data.description
    metadata = failure.user_failure_data.metadata
    assert [item["dataset_id"] for item in metadata["requeued"].data] == [RERUN_ID]
    assert manifest_entries(manifest)[RERUN_ID]["execution"]["state"] == "awaiting_public_cog"
    assert result.dagster_run.tags[MANIFEST_RUN_TAG] == "true"


def test_the_requeue_job_waits_for_a_started_manifest_run(tmp_path: Path) -> None:
    """A started batch run fails the requeue run before it writes the manifest."""
    manifest, run_config = _requeue_case(tmp_path)
    before = manifest.read_text()

    with DagsterInstance.ephemeral() as instance:
        instance.add_run(
            DagsterRun(
                job_name="map_direct_odm_batch_job",
                run_id="batch-run",
                status=DagsterRunStatus.STARTED,
                tags={MANIFEST_RUN_TAG: "true"},
            )
        )
        result = rerun_jobs.map_direct_odm_requeue_publication_job.execute_in_process(
            run_config=run_config, instance=instance, raise_on_error=False
        )

    assert not result.success
    failure = result.failure_data_for_node("requeue_direct_odm_publications")
    assert "batch-run" in failure.user_failure_data.description
    assert manifest.read_text() == before


REVIEWED = "odm_heading_check_triangulation.json"


def _retry_config(tmp_path: Path, **changes: Any) -> dict:
    """Return the run config of the retry job for one failed entry."""
    config = {
        "dataset_id": RERUN_ID,
        "retry_token": "reviewed-1229",
        "reason": "we accept the drift of flight 1",
        "approval_manifest_path": str(tmp_path / "manifest.json"),
        "report_root": str(tmp_path),
    } | changes
    return {"ops": {"retry_direct_odm_entry": {"config": config}}}


def _retry_double(calls: list[dict[str, Any]], error: str | None = None) -> Any:
    """Return a stand-in for the targeted retry that records each call."""

    def retry(**kwargs: Any) -> dict[str, str]:
        calls.append(kwargs)
        if error is not None:
            raise ValueError(error)
        return {
            "dataset_id": kwargs["dataset_id"],
            "job_name": "map-odm-retry-x",
            "state": "x",
        }

    return retry


def test_the_retry_job_gives_the_retry_its_recipe_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the recipe choices of the config reach the retry, which submits the Job."""
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(rerun_jobs, "retry_failed_direct_odm_entry", _retry_double(calls))
    run_config = _retry_config(
        tmp_path, reviewed_heading_check=REVIEWED, accept_heading_scatter=True
    )

    with DagsterInstance.ephemeral() as instance:
        result = rerun_jobs.map_direct_odm_retry_job.execute_in_process(
            run_config=run_config, instance=instance
        )

    (call,) = calls
    assert call["recipe_changes"] == {
        "reviewed_heading_check": REVIEWED,
        "accept_heading_scatter": True,
    }
    assert (call["dataset_id"], call["retry_token"]) == (RERUN_ID, "reviewed-1229")
    assert call["approval_manifest_path"] == str(tmp_path / "manifest.json")
    assert result.output_for_node("retry_direct_odm_entry")["job_name"] == "map-odm-retry-x"
    assert result.dagster_run.tags[MANIFEST_RUN_TAG] == "true"


def test_the_retry_job_fails_with_the_reason_of_a_refused_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A retry that the owner refuses fails the run with its reason."""
    calls: list[dict[str, Any]] = []
    error = "direct ODM retry requires a failed entry"
    monkeypatch.setattr(
        rerun_jobs, "retry_failed_direct_odm_entry", _retry_double(calls, error)
    )

    with DagsterInstance.ephemeral() as instance:
        result = rerun_jobs.map_direct_odm_retry_job.execute_in_process(
            run_config=_retry_config(tmp_path), instance=instance, raise_on_error=False
        )

    assert not result.success
    assert calls[0]["recipe_changes"] == {}
    failure = result.failure_data_for_node("retry_direct_odm_entry")
    assert error in failure.user_failure_data.description


def test_the_retry_job_waits_for_a_started_manifest_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A started batch run fails the retry run before the retry reads the manifest."""
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(rerun_jobs, "retry_failed_direct_odm_entry", _retry_double(calls))

    with DagsterInstance.ephemeral() as instance:
        instance.add_run(
            DagsterRun(
                job_name="map_direct_odm_batch_job",
                run_id="batch-run",
                status=DagsterRunStatus.STARTED,
                tags={MANIFEST_RUN_TAG: "true"},
            )
        )
        result = rerun_jobs.map_direct_odm_retry_job.execute_in_process(
            run_config=_retry_config(tmp_path), instance=instance, raise_on_error=False
        )

    assert not result.success
    failure = result.failure_data_for_node("retry_direct_odm_entry")
    assert "batch-run" in failure.user_failure_data.description
    assert calls == []
