"""Rerun a published direct-ODM set beside its map.

The promotion of a reviewed rerun has its tests in ``test_rerun_promotion.py``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ingestion.odm.direct import batch_reruns, rerun_batch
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
from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from tests.support.direct_odm_rerun_test_support import (
    PUBLIC,
    PUBLISHED_ID,
    RERUN_ID,
    SET,
    SOURCE_ID,
    TOKEN,
    add_rerun,
    manifest_entries,
    node_local_rerun_entry,
    register_products,
    stac_item_path,
    write_manifest,
)
from tests.support.sorted_odm_pipeline_test_support import _metadata_report


def test_add_appends_a_queued_rerun_and_keeps_the_completed_source(tmp_path: Path) -> None:
    """The rerun takes the source fields, a new ID and approval, and its own output folder."""
    manifest = write_manifest(tmp_path)
    source_before = manifest_entries(manifest)[SOURCE_ID]

    result = add_rerun(
        tmp_path, manifest, overrides={"pose_recipe": "on", "keep_workspace": True}
    )

    entries = manifest_entries(manifest)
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
    manifest = write_manifest(tmp_path, state)
    before = manifest.read_text()
    with pytest.raises(ValueError, match="not completed|no completed entry"):
        add_rerun(tmp_path, manifest)
    assert manifest.read_text() == before


def test_add_refuses_a_duplicate_rerun_and_a_rerun_of_a_rerun(tmp_path: Path) -> None:
    """One token gives one rerun, and a rerun starts from its source entry."""
    manifest = write_manifest(tmp_path)
    add_rerun(tmp_path, manifest)
    entries = manifest_entries(manifest)
    entries[RERUN_ID]["execution"]["state"] = "completed"
    manifest.write_text(json.dumps({"candidates": list(entries.values())}))
    with pytest.raises(ValueError, match="already has the rerun entry"):
        add_rerun(tmp_path, manifest)
    with pytest.raises(ValueError, match="not a rerun"):
        add_rerun(tmp_path, manifest, dataset_id=RERUN_ID, run_token="second")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"active_runs": lambda: ["run-1"]}, "run is active"),
        ({"prefix_is_empty": lambda _prefix: False}, "already holds objects"),
        ({"run_token": "checkpoints"}, "short lowercase slug"),
        ({"run_token": "Has Space"}, "short lowercase slug"),
        ({"overrides": {"odm_stage_memory_gib": "64"}}, "must be a int"),
        ({"overrides": {"workspace_mode": "cephfs"}}, "node_local or cephfs_staged"),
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
    manifest = write_manifest(tmp_path)
    before = manifest.read_text()
    with pytest.raises(ValueError, match=message):
        add_rerun(tmp_path, manifest, **changes)
    assert manifest.read_text() == before


def test_add_reports_a_run_that_started_during_the_write(tmp_path: Path) -> None:
    """A run seen after the write is reported, so we check the entry after that run."""
    answers = iter([[], ["run-2"]])
    result = add_rerun(tmp_path, write_manifest(tmp_path), active_runs=lambda: next(answers))
    assert result["active_runs_after_write"] == ["run-2"]


@pytest.mark.parametrize("state", ["failed", None])
def test_add_reruns_a_published_set_with_no_completed_entry_from_the_report(
    tmp_path: Path, state: str | None
) -> None:
    """A failed or missing entry needs the metadata report and a published COG that answers."""
    report = tmp_path / "sorted-media-metadata-report.json"
    report.write_text(json.dumps(_metadata_report()))
    manifest = write_manifest(tmp_path, state)
    probed: list[str] = []
    with pytest.raises(ValueError, match="no published COG"):
        add_rerun(
            tmp_path, manifest, metadata_report_path=report, public_asset_probe=lambda _: False
        )

    result = add_rerun(
        tmp_path,
        manifest,
        metadata_report_path=report,
        public_asset_probe=lambda uri: probed.append(uri) or True,
    )

    assert probed == [f"{PUBLIC}{SET}/odm_orthophoto.cog.tif"]
    expected = "published_cog_failed_entry" if state else "published_cog_metadata_report"
    assert result["source_basis"] == expected
    rerun = manifest_entries(manifest)[RERUN_ID]
    assert rerun["set_prefix"] == "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002"
    assert rerun["workspace_mode"] == "node_local"
    assert rerun["execution"]["state"] == "queued"


def test_a_rerun_gets_new_job_names_and_writes_only_its_own_folder(tmp_path: Path) -> None:
    """Each Job of a rerun has a new name, and no rendered Job writes the published outputs."""
    rerun = node_local_rerun_entry(tmp_path)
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
    review = geometry_review.review_odm_geometry(node_local_rerun_entry(tmp_path))
    assert keys == [f"{SET}/derivatives/odm-{TOKEN}/derivatives/odm/odm_report/stats.json"]
    assert review["status"] == "unavailable"


def test_the_tick_tests_the_rerun_cog_and_not_the_published_map(
    tmp_path: Path, monkeypatch
) -> None:
    """A published COG of the set does not skip the rerun to registration."""
    report = tmp_path / "sorted-media-metadata-report.json"
    report.write_text(json.dumps(_metadata_report()))
    manifest = write_manifest(tmp_path)
    add_rerun(tmp_path, manifest)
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


def test_registration_adds_a_new_unlisted_record_beside_the_published_one(
    tmp_path: Path,
) -> None:
    """The rerun product gets its own record with no STAC item, and the old one stays."""
    store, _ = register_products(tmp_path)
    published = store.dataset_queries.load(PUBLISHED_ID)
    rerun = store.dataset_queries.load(f"{PUBLISHED_ID}-{TOKEN}")
    assert published.stac_listed is True
    assert published.data["storage_uri"] == f"s3://ihv-cenic/{SET}/odm_orthophoto.cog.tif"
    assert rerun.stac_listed is False
    assert rerun.data["ihv_storage_prefix"] == f"{SET}/derivatives/odm-{TOKEN}/"
    assert rerun.data["processing_metadata"]["odm_run"]["rerun_of"] == PUBLISHED_ID
    assert stac_item_path(tmp_path, PUBLISHED_ID).exists()
    assert not stac_item_path(tmp_path, f"{PUBLISHED_ID}-{TOKEN}").exists()


def test_the_command_line_reports_a_run_that_started_duringadd_rerun(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """``add`` exits 3 when a batch run became active during its write."""
    manifest = write_manifest(tmp_path)
    answers = iter([[], ["run-3"]])
    monkeypatch.setattr(
        rerun_batch, "dagster_active_manifest_runs", lambda _url: next(answers)
    )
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
    assert manifest_entries(manifest)[RERUN_ID]["odm_stage_memory_gib"] == 96


def test_the_command_line_sets_the_oblique_fields_of_a_rerun(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """``--allow-oblique`` and ``--heading-offset`` go into the rerun entry."""
    manifest = write_manifest(tmp_path)
    monkeypatch.setattr(rerun_batch, "dagster_active_manifest_runs", lambda _url: [])
    monkeypatch.setattr(batch_reruns, "s3_prefix_is_empty", lambda _prefix: True)
    arguments = ["--manifest", str(manifest), "--report-root", str(tmp_path)]
    arguments += ["--dataset-id", SOURCE_ID, "--run-token", TOKEN, "--approved-by", "operator"]
    arguments += ["--reason", "oblique rerun", "--allow-oblique", "--heading-offset", "-2.5"]
    assert rerun_batch.main(["add", *arguments]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "queued"
    rerun = manifest_entries(manifest)[RERUN_ID]
    assert (rerun["allow_oblique"], rerun["heading_offset"]) == (True, -2.5)


def test_add_requests_adds_each_request_and_reports_each_refusal(tmp_path: Path) -> None:
    """A refused request leaves the manifest as it was, and the next request still runs."""
    manifest = write_manifest(tmp_path)
    requests = [
        {"dataset_id": SOURCE_ID, "run_token": TOKEN, "reason": "a", "auto_promote": True},
        {"dataset_id": SOURCE_ID, "run_token": TOKEN, "reason": "again"},
        {"dataset_id": SOURCE_ID, "run_token": "Bad Token", "reason": "b"},
        {"dataset_id": "missing-set", "run_token": "pose-1224", "reason": "c"},
        {
            "dataset_id": SOURCE_ID,
            "run_token": "pose-1224",
            "reason": "oblique rerun",
            "allow_oblique": True,
            "pose_recipe": "on",
            "heading_offset": None,
            "metadata_report": "",
        },
    ]

    summary = batch_reruns.add_rerun_requests(
        requests,
        approval_manifest_path=manifest,
        report_root=tmp_path,
        approved_by="operator",
        active_runs=lambda: [],
        prefix_is_empty=lambda _prefix: True,
        public_asset_probe=lambda _uri: True,
    )

    assert [item["dataset_id"] for item in summary["added"]] == [
        RERUN_ID,
        f"{SOURCE_ID}-pose-1224",
    ]
    refused = {(item["run_token"], item["dataset_id"]): item for item in summary["refused"]}
    assert list(refused) == [
        (TOKEN, SOURCE_ID),
        ("Bad Token", SOURCE_ID),
        ("pose-1224", "missing-set"),
    ]
    assert "already has the rerun entry" in refused[(TOKEN, SOURCE_ID)]["reason"]
    assert refused[("Bad Token", SOURCE_ID)]["reason"].startswith("ValueError: ")
    assert summary["overlapping"] == []
    entries = manifest_entries(manifest)
    assert entries[RERUN_ID]["auto_promote"] is True
    oblique = entries[f"{SOURCE_ID}-pose-1224"]
    assert (oblique["allow_oblique"], oblique["pose_recipe"]) == (True, "on")
    assert "auto_promote" not in oblique and "heading_offset" not in oblique


def test_the_command_line_sets_auto_promote(tmp_path: Path, monkeypatch, capsys) -> None:
    """``--auto-promote`` lets the batch tick promote the rerun after a clean review."""
    manifest = write_manifest(tmp_path)
    monkeypatch.setattr(rerun_batch, "dagster_active_manifest_runs", lambda _url: [])
    monkeypatch.setattr(batch_reruns, "s3_prefix_is_empty", lambda _prefix: True)
    arguments = ["--manifest", str(manifest), "--report-root", str(tmp_path)]
    arguments += ["--dataset-id", SOURCE_ID, "--run-token", TOKEN, "--approved-by", "operator"]
    assert rerun_batch.main(["add", *arguments, "--reason", "rerun", "--auto-promote"]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "queued"
    assert manifest_entries(manifest)[RERUN_ID]["auto_promote"] is True


def test_the_dagster_guard_asks_for_each_active_manifest_run(monkeypatch) -> None:
    """The command line guard reads the queued and running runs with the manifest tag."""
    sent: list[bytes] = []
    answer = {"data": {"runsOrError": {"__typename": "Runs", "results": [{"runId": "run-4"}]}}}

    class _Response:
        def __enter__(self) -> _Response:
            return self

        def __exit__(self, *_exc: object) -> None:
            return None

        def read(self, _limit: int) -> bytes:
            return json.dumps(answer).encode()

    class _Opener:
        def open(self, request: Any, timeout: float) -> _Response:
            sent.append(request.data)
            return _Response()

    monkeypatch.setattr(batch_reruns.urllib.request, "build_opener", lambda *_: _Opener())
    assert batch_reruns.dagster_active_manifest_runs("http://dagster/graphql") == ["run-4"]
    query = json.loads(sent[0])["query"]
    assert f'key:"{batch_reruns.MANIFEST_RUN_TAG}",value:"true"' in query
    assert "QUEUED" in query and "STARTED" in query


def test_a_staged_rerun_runs_beside_a_plain_rerun_of_the_same_set(tmp_path: Path) -> None:
    """A trial rerun asks for stage Jobs, and the plain rerun keeps the mode of its source."""
    manifest = write_manifest(tmp_path)
    requests = [
        {"dataset_id": SOURCE_ID, "run_token": "pose-1224", "reason": "rerun"},
        {
            "dataset_id": SOURCE_ID,
            "run_token": "staged-1224",
            "reason": "staged trial",
            "workspace_mode": "cephfs_staged",
            "auto_promote": False,
        },
    ]

    summary = batch_reruns.add_rerun_requests(
        requests,
        approval_manifest_path=manifest,
        report_root=tmp_path,
        approved_by="operator",
        active_runs=lambda: [],
        prefix_is_empty=lambda _prefix: True,
        public_asset_probe=lambda _uri: True,
    )

    assert summary["refused"] == []
    entries = manifest_entries(manifest)
    assert entries[f"{SOURCE_ID}-staged-1224"]["workspace_mode"] == "cephfs_staged"
    assert entries[f"{SOURCE_ID}-pose-1224"].get("workspace_mode") == entries[SOURCE_ID].get(
        "workspace_mode"
    )
