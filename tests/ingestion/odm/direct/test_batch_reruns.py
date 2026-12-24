"""Rerun a published direct-ODM set beside its map, and promote it after review."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ingestion.catalog.local.store import CatalogStore
from ingestion.odm.direct import batch_reruns, rerun_batch
from ingestion.odm.direct.batch_approval import build_direct_odm_batch_approval_manifest
from ingestion.odm.direct.batch_job_support import direct_odm_job_name
from ingestion.odm.direct.batch_transfer_jobs import (
    build_direct_odm_transfer_job,
    direct_odm_transfer_job_name,
)
from ingestion.odm.direct.entry_outputs import apply_entry_outputs, entry_output_prefix
from ingestion.odm.direct.fullres_cog_jobs import build_fullres_cog_job, fullres_cog_job_name
from ingestion.odm.direct.local_job import build_local_odm_job, local_odm_job_name
from ingestion.odm.direct.metadata_job import build_odm_metadata_job, odm_metadata_job_name
from ingestion.odm.runner import advance_direct_odm_batch
from ingestion.odm.sorted.planning import build_sorted_odm_pipeline_report
from ingestion.odm.sorted.registration import register_published_sorted_odm_products
from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from tests.support.sorted_odm_pipeline_test_support import _metadata_report

SOURCE_ID = "drone-multispectral-20260108-h4-dji-202601081557-002"
PUBLISHED_ID = "derived-odm-h4-202601081557-002"
SET = "IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002"
TOKEN = "recipe-1223"
RERUN_ID = f"{SOURCE_ID}-{TOKEN}"
PUBLIC = "https://s3-west.nrp-nautilus.io/ihv-cenic/"
SPATIAL = {
    "bbox": [-122.899, 38.454, -122.897, 38.456],
    "footprint": {
        "type": "Polygon",
        "coordinates": [
            [[-122.899, 38.454], [-122.897, 38.454], [-122.897, 38.456], [-122.899, 38.454]]
        ],
    },
}


def _manifest(tmp_path: Path, state: str | None = "completed") -> Path:
    """Write an approval manifest whose one multispectral entry has the given state."""
    manifest = build_direct_odm_batch_approval_manifest(
        _metadata_report(), approved_by="operator", generated_at="2026-12-01T00:00:00Z"
    )
    if state is None:
        manifest["candidates"] = []
    else:
        manifest["candidates"][0]["execution"]["state"] = state
    path = tmp_path / "direct-odm-batch-approval.json"
    path.write_text(json.dumps(manifest))
    return path


def _add(tmp_path: Path, manifest: Path, **changes: Any) -> dict[str, Any]:
    """Add the rerun of the published set with test doubles for Dagster and S3."""
    arguments: dict[str, Any] = {
        "approval_manifest_path": manifest,
        "report_root": tmp_path,
        "dataset_id": SOURCE_ID,
        "run_token": TOKEN,
        "reason": "rerun with the pose recipe",
        "approved_by": "operator",
        "active_runs": lambda: [],
        "prefix_is_empty": lambda _prefix: True,
        "public_asset_probe": lambda _uri: True,
        "added_at": "2026-12-23T20:00:00Z",
    }
    return batch_reruns.add_rerun_entry(**(arguments | changes))


def _entries(manifest: Path) -> dict[str, dict[str, Any]]:
    """Return the manifest entries by dataset ID."""
    return {
        entry["dataset_id"]: entry for entry in json.loads(manifest.read_text())["candidates"]
    }


def test_add_appends_a_queued_rerun_and_keeps_the_completed_source(tmp_path: Path) -> None:
    """The rerun takes the source fields, a new ID and approval, and its own output folder."""
    manifest = _manifest(tmp_path)
    source_before = _entries(manifest)[SOURCE_ID]

    result = _add(tmp_path, manifest, overrides={"pose_recipe": "on", "keep_workspace": True})

    entries = _entries(manifest)
    rerun = entries[RERUN_ID]
    assert entries[SOURCE_ID] == source_before
    assert result == {
        "dataset_id": RERUN_ID,
        "output_prefix": f"{SET}/derivatives/odm-{TOKEN}",
        "rerun_of": SOURCE_ID,
        "run_token": TOKEN,
        "source_basis": "completed_entry",
        "state": "queued",
    }
    assert rerun["execution"] == {"state": "queued", "report_paths": {}}
    assert rerun["approval"]["approved_at"] == "2026-12-23T20:00:00Z"
    assert rerun["set_prefix"] == source_before["set_prefix"]
    assert (rerun["pose_recipe"], rerun["keep_workspace"]) == ("on", True)
    audits = list((tmp_path / "direct-odm-batch" / "rerun-audits").glob("*.json"))
    assert [json.loads(path.read_text())["operation"] for path in audits] == [
        "direct_odm_rerun_added"
    ]


@pytest.mark.parametrize("state", ["queued", "odm_submitted", "failed"])
def test_add_refuses_a_source_that_is_not_completed(tmp_path: Path, state: str) -> None:
    """An entry in flight, or a failed entry with no publication evidence, is not rerun."""
    manifest = _manifest(tmp_path, state)
    before = manifest.read_text()
    with pytest.raises(ValueError, match="not completed|no completed entry"):
        _add(tmp_path, manifest)
    assert manifest.read_text() == before


def test_add_refuses_a_duplicate_rerun_and_a_rerun_of_a_rerun(tmp_path: Path) -> None:
    """One token gives one rerun, and a rerun starts from its source entry."""
    manifest = _manifest(tmp_path)
    _add(tmp_path, manifest)
    entries = _entries(manifest)
    entries[RERUN_ID]["execution"]["state"] = "completed"
    manifest.write_text(json.dumps({"candidates": list(entries.values())}))
    with pytest.raises(ValueError, match="already has the rerun entry"):
        _add(tmp_path, manifest)
    with pytest.raises(ValueError, match="not a rerun"):
        _add(tmp_path, manifest, dataset_id=RERUN_ID, run_token="second")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"active_runs": lambda: ["run-1"]}, "run is active"),
        ({"prefix_is_empty": lambda _prefix: False}, "already holds objects"),
        ({"run_token": "checkpoints"}, "short lowercase slug"),
        ({"run_token": "Has Space"}, "short lowercase slug"),
        ({"overrides": {"odm_stage_memory_gib": "64"}}, "must be a int"),
        ({"overrides": {"workspace_mode": "cephfs"}}, "unsupported rerun override"),
        ({"overrides": {"allow_oblique": "yes"}}, "must be a bool"),
        ({"overrides": {"heading_offset": "4"}}, "must be a int or float"),
        ({"overrides": {"heading_offset": 200.0}}, "degrees from -180 to 180"),
        (
            {"overrides": {"pose_recipe": "off", "heading_offset": 2.0}},
            "heading_offset needs the pose recipe",
        ),
    ],
)
def test_add_refuses_unsafe_requests_without_a_write(
    tmp_path: Path, changes: dict[str, Any], message: str
) -> None:
    """An active run, a used folder, a bad token, or a bad override leaves the manifest."""
    manifest = _manifest(tmp_path)
    before = manifest.read_text()
    with pytest.raises(ValueError, match=message):
        _add(tmp_path, manifest, **changes)
    assert manifest.read_text() == before


def test_add_reports_a_run_that_started_during_the_write(tmp_path: Path) -> None:
    """A run seen after the write is reported, so we check the entry after that run."""
    answers = iter([[], ["run-2"]])
    result = _add(tmp_path, _manifest(tmp_path), active_runs=lambda: next(answers))
    assert result["active_runs_after_write"] == ["run-2"]


@pytest.mark.parametrize("state", ["failed", None])
def test_add_reruns_a_published_set_with_no_completed_entry_from_the_report(
    tmp_path: Path, state: str | None
) -> None:
    """A failed or missing entry needs the metadata report and a published COG that answers."""
    report = tmp_path / "sorted-media-metadata-report.json"
    report.write_text(json.dumps(_metadata_report()))
    manifest = _manifest(tmp_path, state)
    probed: list[str] = []
    with pytest.raises(ValueError, match="no published COG"):
        _add(
            tmp_path, manifest, metadata_report_path=report, public_asset_probe=lambda _: False
        )

    result = _add(
        tmp_path,
        manifest,
        metadata_report_path=report,
        public_asset_probe=lambda uri: probed.append(uri) or True,
    )

    assert probed == [f"{PUBLIC}{SET}/odm_orthophoto.cog.tif"]
    expected = "published_cog_failed_entry" if state else "published_cog_metadata_report"
    assert result["source_basis"] == expected
    rerun = _entries(manifest)[RERUN_ID]
    assert rerun["set_prefix"] == "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002"
    assert rerun["workspace_mode"] == "node_local"
    assert rerun["execution"]["state"] == "queued"


def _rerun_entry(tmp_path: Path) -> dict[str, Any]:
    """Return the rerun entry that ``add`` writes, as a node-local entry."""
    manifest = _manifest(tmp_path)
    _add(tmp_path, manifest)
    return _entries(manifest)[RERUN_ID] | {"workspace_mode": "node_local"}


def test_a_rerun_gets_new_job_names_and_writes_only_its_own_folder(tmp_path: Path) -> None:
    """Each Job of a rerun has a new name, and no rendered Job writes the published outputs."""
    rerun = _rerun_entry(tmp_path)
    for name in (
        lambda dataset: direct_odm_transfer_job_name(dataset, stage="source-download"),
        lambda dataset: direct_odm_transfer_job_name(dataset, stage="workspace-upload"),
        odm_metadata_job_name,
        direct_odm_job_name,
        local_odm_job_name,
        fullres_cog_job_name,
    ):
        assert name(RERUN_ID) != name(SOURCE_ID)
    plan = build_sorted_odm_pipeline_report(_metadata_report(), selected_set_id=SOURCE_ID)
    product = apply_entry_outputs(plan, rerun)["orthomosaic_products"][0]
    jobs = [
        build_direct_odm_transfer_job(rerun, stage="workspace-upload", batch_id="b"),
        build_local_odm_job(rerun, batch_id="b", require_metadata=True),
        build_odm_metadata_job(rerun, batch_id="b"),
        build_fullres_cog_job(rerun, product, batch_id="b"),
    ]
    rendered = json.dumps(jobs)
    folder = f"{SET}/derivatives/odm-{TOKEN}"
    assert entry_output_prefix(rerun) == folder
    assert f"s3:ihv-cenic/{folder}/derivatives/odm/" in rendered
    assert f"s3:ihv-cenic/{folder}/derivatives/odm-checkpoints/" in rendered
    assert f"s3:ihv-cenic/{folder}/odm_orthophoto.cog.tif" in rendered
    assert f"{SET}/derivatives/odm/" not in rendered
    assert f"{SET}/odm_orthophoto.cog.tif" not in rendered
    assert product["dataset_id"] == f"{PUBLISHED_ID}-{TOKEN}"
    assert product["public_asset_uri"] == f"{PUBLIC}{folder}/odm_orthophoto.cog.tif"
    assert product["stac_listed"] is False
    assert product["processing_metadata"]["odm_run"] == {
        "rerun_of": PUBLISHED_ID,
        "run_token": TOKEN,
    }


def test_the_geometry_review_reads_the_rerun_report(tmp_path: Path, monkeypatch) -> None:
    """The geometry screen of a rerun reads the ODM report in the rerun folder."""
    from ingestion.odm.direct import geometry_review

    keys: list[str] = []

    class _Client:
        def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
            keys.append(Key)
            raise OSError("stop after the key")

    monkeypatch.setattr(geometry_review, "s3_client", lambda _profile: _Client())
    review = geometry_review.review_odm_geometry(_rerun_entry(tmp_path))
    assert keys == [f"{SET}/derivatives/odm-{TOKEN}/derivatives/odm/odm_report/stats.json"]
    assert review["status"] == "unavailable"


def test_the_tick_tests_the_rerun_cog_and_not_the_published_map(
    tmp_path: Path, monkeypatch
) -> None:
    """A published COG of the set does not skip the rerun to registration."""
    report = tmp_path / "sorted-media-metadata-report.json"
    report.write_text(json.dumps(_metadata_report()))
    manifest = _manifest(tmp_path)
    _add(tmp_path, manifest)
    probed: list[str] = []
    monkeypatch.setattr(
        "ingestion.odm.direct.batch_transitions._public_asset_is_available",
        lambda uri: probed.append(uri) or uri.endswith(f"{SET}/odm_orthophoto.cog.tif"),
    )
    api = BatchApiDouble()

    result = advance_direct_odm_batch(
        metadata_report_path=report,
        approval_manifest_path=manifest,
        report_root=tmp_path,
        approved_by="operator",
        create_approval=False,
        submit=True,
        store_kind="local",
        store_root=tmp_path / "catalog",
        batch_api=api,
    )

    assert {"dataset_id": RERUN_ID, "state": "odm_download_submitted"} in result["entries"]
    assert probed == [f"{PUBLIC}{SET}/derivatives/odm-{TOKEN}/odm_orthophoto.cog.tif"]
    assert [job["metadata"]["name"] for job in api.created] == [
        direct_odm_transfer_job_name(RERUN_ID, stage="source-download")
    ]
    plan = json.loads((tmp_path / "direct-odm-batch" / f"{RERUN_ID}-plan.json").read_text())
    assert plan["orthomosaic_products"][0]["dataset_id"] == f"{PUBLISHED_ID}-{TOKEN}"


def _register(tmp_path: Path) -> tuple[CatalogStore, dict[str, Any]]:
    """Register the published product, then the rerun product of the same set."""
    store = CatalogStore.from_path(tmp_path / "catalog")
    plan = build_sorted_odm_pipeline_report(_metadata_report(), selected_set_id=SOURCE_ID)
    rerun_plan = apply_entry_outputs(plan, _rerun_entry(tmp_path))
    for item in (plan, rerun_plan):
        register_published_sorted_odm_products(
            item,
            store,
            public_asset_probe=lambda _uri: True,
            public_spatial_metadata_resolver=lambda _uri: SPATIAL,
        )
    return store, rerun_plan


ARCHIVE = "ihv-derived-rasters-superseded"


def _item(tmp_path: Path, dataset_id: str, collection: str = "ihv-derived-rasters") -> Path:
    """Return the local STAC item path of a derived raster."""
    return tmp_path / "catalog/catalog/stac/items" / collection / f"{dataset_id}.json"


def _audit(tmp_path: Path) -> list[dict[str, Any]]:
    """Return the rows of the local catalog audit, oldest first."""
    log = tmp_path / "catalog/logs/catalog_audit.jsonl"
    return [json.loads(line) for line in log.read_text().splitlines()]


def test_registration_adds_a_new_unlisted_record_beside_the_published_one(
    tmp_path: Path,
) -> None:
    """The rerun product gets its own record with no STAC item, and the old one stays."""
    store, _ = _register(tmp_path)
    published = store.dataset_queries.load(PUBLISHED_ID)
    rerun = store.dataset_queries.load(f"{PUBLISHED_ID}-{TOKEN}")
    assert published.stac_listed is True
    assert published.data["storage_uri"] == f"s3://ihv-cenic/{SET}/odm_orthophoto.cog.tif"
    assert rerun.stac_listed is False
    assert rerun.data["ihv_storage_prefix"] == f"{SET}/derivatives/odm-{TOKEN}/"
    assert rerun.data["processing_metadata"]["odm_run"]["rerun_of"] == PUBLISHED_ID
    assert _item(tmp_path, PUBLISHED_ID).exists()
    assert not _item(tmp_path, f"{PUBLISHED_ID}-{TOKEN}").exists()


def _completed_rerun(tmp_path: Path) -> tuple[Path, CatalogStore]:
    """Return a manifest with a completed rerun, and a catalog with both products."""
    store, rerun_plan = _register(tmp_path)
    plan_path = tmp_path / "rerun-plan.json"
    plan_path.write_text(json.dumps(rerun_plan))
    manifest = tmp_path / "direct-odm-batch-approval.json"
    entries = _entries(manifest)
    entries[RERUN_ID]["execution"] = {
        "state": "completed",
        "report_paths": {"plan": str(plan_path)},
    }
    manifest.write_text(json.dumps({"candidates": list(entries.values())}))
    return manifest, store


def _promote(tmp_path: Path, manifest: Path, store: CatalogStore, **changes: Any) -> Any:
    """Promote the rerun with a review reader and a COG probe."""
    review = changes.pop("review", {"status": "clean", "flags": []})
    reads: list[str] = []
    arguments: dict[str, Any] = {
        "approval_manifest_path": manifest,
        "report_root": tmp_path,
        "dataset_id": RERUN_ID,
        "reason": "the rerun review is clean",
        "store": store,
        "public_asset_probe": lambda _uri: True,
        "review_reader": lambda cog: reads.append(cog) or review,
        "promoted_at": "2026-12-24T01:00:00Z",
    }
    result = batch_reruns.promote_rerun(**(arguments | changes))
    assert reads == [f"s3://ihv-cenic/{SET}/derivatives/odm-{TOKEN}/odm_orthophoto.cog.tif"]
    return result


@pytest.mark.parametrize(
    ("review", "message"),
    [
        (None, "no quality review"),
        ({"status": "error"}, "did not finish"),
        ({"status": "flagged", "flags": [{"kind": "hole"}]}, "accept-flagged"),
    ],
)
def test_promote_refuses_a_missing_failed_or_flagged_review(
    tmp_path: Path, review: Any, message: str
) -> None:
    """Without a finished clean review, or our acceptance of its flags, nothing changes."""
    manifest, store = _completed_rerun(tmp_path)
    with pytest.raises(ValueError, match=message):
        _promote(tmp_path, manifest, store, review=review)
    assert store.dataset_queries.load(PUBLISHED_ID).stac_listed is True
    assert store.dataset_queries.load(f"{PUBLISHED_ID}-{TOKEN}").stac_listed is False


def test_promote_refuses_a_rerun_that_is_not_completed(tmp_path: Path) -> None:
    """A rerun still in the batch has no reviewed product to list."""
    manifest = _manifest(tmp_path)
    _add(tmp_path, manifest)
    with pytest.raises(ValueError, match="completed rerun"):
        batch_reruns.promote_rerun(
            approval_manifest_path=manifest,
            report_root=tmp_path,
            dataset_id=RERUN_ID,
            reason="early",
            store=CatalogStore.from_path(tmp_path / "catalog"),
        )


def test_promote_lists_the_rerun_and_retires_the_published_record(tmp_path: Path) -> None:
    """The rerun gets the public item. The old record stays, unlisted and superseded."""
    manifest, store = _completed_rerun(tmp_path)
    rerun_id = f"{PUBLISHED_ID}-{TOKEN}"
    dry = _promote(tmp_path, manifest, store, dry_run=True)
    assert dry["retired"] == [PUBLISHED_ID]
    assert store.dataset_queries.load(rerun_id).stac_listed is False

    result = _promote(
        tmp_path,
        manifest,
        store,
        review={"status": "flagged", "flags": [{"kind": "hole"}]},
        accept_flagged=True,
    )

    assert result["review"]["accepted_flagged"] is True
    assert result["archived"] == [PUBLISHED_ID]
    rerun = store.dataset_queries.load(rerun_id)
    published = store.dataset_queries.load(PUBLISHED_ID)
    assert (rerun.stac_listed, rerun.data["supersedes"]) == (True, [PUBLISHED_ID])
    assert (published.stac_listed, published.data["superseded_by"]) == (False, rerun_id)
    assert published.data["superseded_at"] == "2026-12-24T01:00:00Z"
    assert published.data["storage_uri"] == f"s3://ihv-cenic/{SET}/odm_orthophoto.cog.tif"
    assert _item(tmp_path, rerun_id).exists()
    assert not _item(tmp_path, PUBLISHED_ID).exists()
    archived = json.loads(_item(tmp_path, PUBLISHED_ID, ARCHIVE).read_text())
    assert archived["collection"] == ARCHIVE
    assert archived["properties"]["superseded_by"] == rerun_id
    assert archived["properties"]["superseded_at"] == "2026-12-24T01:00:00Z"
    collection = tmp_path / f"catalog/catalog/stac/collections/{ARCHIVE}.json"
    assert json.loads(collection.read_text())["id"] == ARCHIVE
    old_item = [
        (row["action"], row["previous_state"])
        for row in _audit(tmp_path)
        if row["record_type"] == "stac_item" and row["record_id"] == PUBLISHED_ID
    ]
    assert [action for action, _ in old_item[-2:]] == [
        "stac_item_archived",
        "stac_item_deleted",
    ]
    assert old_item[-1][1]["collection"] == "ihv-derived-rasters"
    audits = sorted((tmp_path / "direct-odm-batch" / "rerun-audits").glob("*promote.json"))
    assert json.loads(audits[0].read_text())["operation"] == "direct_odm_rerun_promoted"


def test_a_failed_archive_copy_leaves_every_listing_and_the_old_item(
    tmp_path: Path, monkeypatch
) -> None:
    """Promote stops before it lists the rerun when the old item does not archive."""
    manifest, store = _completed_rerun(tmp_path)
    rerun_id = f"{PUBLISHED_ID}-{TOKEN}"
    old_item = _item(tmp_path, PUBLISHED_ID).read_text()

    def fail(*_args: Any) -> bool:
        raise RuntimeError("the archive copy does not read back")

    monkeypatch.setattr(type(store.stac), "archive_item", fail)
    with pytest.raises(RuntimeError, match="does not read back"):
        _promote(tmp_path, manifest, store)

    published = store.dataset_queries.load(PUBLISHED_ID)
    assert (published.stac_listed, "superseded_by" in published.data) == (True, False)
    assert store.dataset_queries.load(rerun_id).stac_listed is False
    assert _item(tmp_path, PUBLISHED_ID).read_text() == old_item
    assert not _item(tmp_path, rerun_id).exists()
    assert not list((tmp_path / "direct-odm-batch" / "rerun-audits").glob("*promote.json"))


def test_a_live_item_with_no_archive_copy_is_not_removed(tmp_path: Path) -> None:
    """Unlisting without an archive copy keeps the live item."""
    _, store = _completed_rerun(tmp_path)
    with pytest.raises(RuntimeError, match="archive the STAC item before its removal"):
        store.stac.remove_item(PUBLISHED_ID, "ihv-derived-rasters")
    assert _item(tmp_path, PUBLISHED_ID).exists()


def test_the_command_line_reports_a_run_that_started_during_add(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """``add`` exits 3 when a batch run became active during its write."""
    manifest = _manifest(tmp_path)
    answers = iter([[], ["run-3"]])
    monkeypatch.setattr(rerun_batch, "dagster_active_batch_runs", lambda _url: next(answers))
    monkeypatch.setattr(batch_reruns, "s3_prefix_is_empty", lambda _prefix: True)
    code = rerun_batch.main(
        [
            "add",
            "--manifest",
            str(manifest),
            "--report-root",
            str(tmp_path),
            "--dataset-id",
            SOURCE_ID,
            "--run-token",
            TOKEN,
            "--approved-by",
            "operator",
            "--reason",
            "rerun",
            "--odm-stage-memory-gib",
            "96",
        ]
    )
    assert code == rerun_batch.ACTIVE_RUN_EXIT
    assert json.loads(capsys.readouterr().out)["active_runs_after_write"] == ["run-3"]
    assert _entries(manifest)[RERUN_ID]["odm_stage_memory_gib"] == 96


def test_the_command_line_sets_the_oblique_fields_of_a_rerun(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """``--allow-oblique`` and ``--heading-offset`` go into the rerun entry."""
    manifest = _manifest(tmp_path)
    monkeypatch.setattr(rerun_batch, "dagster_active_batch_runs", lambda _url: [])
    monkeypatch.setattr(batch_reruns, "s3_prefix_is_empty", lambda _prefix: True)
    arguments = ["--manifest", str(manifest), "--report-root", str(tmp_path)]
    arguments += ["--dataset-id", SOURCE_ID, "--run-token", TOKEN, "--approved-by", "operator"]
    arguments += ["--reason", "oblique rerun", "--allow-oblique", "--heading-offset", "-2.5"]
    assert rerun_batch.main(["add", *arguments]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "queued"
    rerun = _entries(manifest)[RERUN_ID]
    assert (rerun["allow_oblique"], rerun["heading_offset"]) == (True, -2.5)
