"""Rerun published sets whose manifest entry or map predates the path update.

The records follow the production shapes of December 24. The December 12 entries name the
legacy folder ``IHV_UPLOAD/_sorted_data/BLOCKS/...`` and carry no ``workspace_mode``. The path
update moved each set to ``IHV/SORTED/BLOCKS/...`` and left strays out of some folders, so the
counts changed. E 2025-12-13 has a second folder whose name ends in " E". The Ca+Cb+Cc map of
2026-05-29 has no manifest entry and keeps the ID ``derived-odm-202605291431-007`` of its older
naming, while the current report gives the set the block ``Ca+Cb+Cc``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ingestion.catalog.local.store import CatalogStore
from ingestion.odm.direct import batch_reruns, rerun_promotion
from ingestion.odm.direct.batch_approval import build_direct_odm_batch_approval_manifest
from ingestion.odm.direct.batch_transfer_jobs import (
    direct_odm_transfer_job_name,
)
from ingestion.odm.direct.entry_outputs import apply_entry_outputs
from ingestion.odm.direct.local_job import build_local_odm_job
from ingestion.odm.direct.rerun_sources import RerunCatalog, current_rerun_source
from ingestion.odm.runner import advance_direct_odm_batch
from ingestion.odm.sorted.planning import build_sorted_odm_pipeline_report
from ingestion.workflows.pipeline import update_dataset_record
from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from tests.support.direct_odm_rerun_test_support import register_plan

LEGACY_ROOT = "IHV_UPLOAD/_sorted_data/BLOCKS"
SORTED_ROOT = "IHV/SORTED/BLOCKS"
BAND_BYTES = 10_087_424
CD = "Cd/2025-12-17/m3m/DJI_202512171409_015"
CD_ID = "drone-multispectral-20251217-cd-dji-202512171409-015"
CD_MAP = "derived-odm-cd-202512171409-015"
E_PLAIN = "E/2025-12-13/m3m/DJI_202512131430_001"
E_TWIN = "E/2025-12-13/m3m/DJI_202512131430_001 E"
E_ID = "drone-multispectral-20251213-e-dji-202512131430-001"
CACC = "Ca+Cb+Cc/2026-05-29/m3m/DJI_202605291431_007"
CACC_ID = "drone-multispectral-20260529-dji-202605291431-007"
CACC_MAP = "derived-odm-202605291431-007"
PUBLIC = "https://s3-west.nrp-nautilus.io/ihv-cenic/"


def _set_record(
    root: str, relative: str, captures: int, *, block: str | None = "", **fields: Any
) -> dict[str, Any]:
    """Return one ready multispectral set record of a sorted-media metadata report.

    Args:
        root: Report root, legacy or current.
        relative: Set path below the root.
        captures: Captures in the folder. Each has four single-band TIFFs and one JPEG.
        block: Block of the path metadata. The default takes it from the path, as the current
            parser does. None leaves it out, as the reports of September did for Ca+Cb+Cc.
        **fields: More fields of the record, such as a four-band selection.
    """

    block_id, date, source, name = relative.split("/")
    return {
        "asset_class": "drone_multispectral",
        "classification_confidence": "high",
        "extracted_metadata": {
            "capture_start": f"{date}T14:09:00Z",
            "capture_end": f"{date}T14:20:00Z",
            "capture_geometry": {"bbox": [-122.8944, 38.4598, -122.8939, 38.4602]},
        },
        "file_count": captures * 5,
        "modality": "multispectral",
        "path_metadata": {
            "block_id": block_id if block == "" else block,
            "capture_date": date,
            "review_notes": [],
            "set_name": name,
            "source": source,
        },
        "relative_set_path": relative,
        "set_prefix": f"{root}/{relative}",
        "status": "ready",
        "total_size": captures * 5 * BAND_BYTES,
        **fields,
    }


def _report(root: str, *records: dict[str, Any]) -> dict[str, Any]:
    """Return a sorted-media metadata report of the given set records."""

    return {
        "source": {"bucket": "ihv-cenic", "prefix": root, "uri": f"s3://ihv-cenic/{root}/"},
        "set_validation": {"sets": list(records)},
    }


def _four_band(root: str, relative: str, captures: int) -> dict[str, Any]:
    """Return a set record that ODM reads as four single-band TIFFs per capture."""

    return _set_record(
        root,
        relative,
        captures,
        source_image_selection="m3m_four_band",
        processing_file_count=captures * 4,
    )


def _december_12_manifest(tmp_path: Path, report: dict[str, Any], **states: str) -> Path:
    """Write the manifest that the approval of December 12 built from the legacy folders.

    Each entry has no ``workspace_mode``. ``states`` sets the execution state of an entry by
    its dataset ID. Every other entry is completed.
    """

    manifest = build_direct_odm_batch_approval_manifest(
        report, approved_by="josephording", generated_at="2025-12-12T09:00:00-08:00"
    )
    for entry in manifest["candidates"]:
        entry.pop("workspace_mode")
        state = states.get(entry["dataset_id"], "completed")
        entry["execution"]["state"] = state
        entry["execution"]["report_paths"]["plan"] = (
            f"/var/lib/map-ingestion/reports/direct-odm-batch/{entry['dataset_id']}-plan.json"
        )
        if state == "failed":
            entry["odm_orthophoto_strategy"] = "spatially-tiled-bands"
    path = tmp_path / "direct-odm-batch-approval.json"
    path.write_text(json.dumps(manifest))
    return path


def _catalog(tmp_path: Path, report: dict[str, Any], *relatives: str) -> CatalogStore:
    """Register the source record and published map of each set, from its sorted folder."""

    store = CatalogStore.from_path(tmp_path / "catalog")
    for relative in relatives:
        plan = build_sorted_odm_pipeline_report(
            report, selected_set_id=f"{report['source']['prefix']}/{relative}"
        )
        register_plan(store, plan)
    return store


def _relocate(store: CatalogStore, dataset_id: str, legacy: str) -> None:
    """Record the legacy folder of a source, as the path-update step does."""

    record = store.dataset_queries.load(dataset_id)
    current = str(record.data["storage_uri"])
    relocation = {
        "original_folders": [f"s3://ihv-cenic/{legacy}/"],
        "current_folders": [current],
    }
    update_dataset_record(
        store, record, record.data | {"relocation": relocation}, event="dataset_relocated"
    )


def _add(
    tmp_path: Path,
    manifest: Path,
    report: dict[str, Any],
    store: CatalogStore,
    dataset_id: str,
    token: str,
    **changes: Any,
) -> dict[str, Any]:
    """Add one rerun with doubles for Dagster and S3, and the published COGs answering."""

    arguments: dict[str, Any] = {
        "approval_manifest_path": manifest,
        "report_root": tmp_path,
        "dataset_id": dataset_id,
        "run_token": token,
        "reason": "oblique rerun with the full recipe",
        "approved_by": "josephording",
        "active_runs": lambda: [],
        "metadata_report": report,
        "catalog": RerunCatalog.from_store(store),
        "prefix_is_empty": lambda _prefix: True,
        "public_asset_probe": lambda _uri: True,
        "added_at": "2026-12-24T02:30:00Z",
    }
    return batch_reruns.add_rerun_entry(**(arguments | changes))


def _entries(manifest: Path) -> dict[str, dict[str, Any]]:
    """Return the manifest entries by dataset ID."""

    return {
        item["dataset_id"]: item for item in json.loads(manifest.read_text())["candidates"]
    }


def _cd_case(tmp_path: Path) -> tuple[Path, dict[str, Any], CatalogStore]:
    """Return the December 12 manifest, the current report, and the catalog of Cd `_015`."""

    legacy = _report(LEGACY_ROOT, _four_band(LEGACY_ROOT, CD, 289))
    current = _report(SORTED_ROOT, _four_band(SORTED_ROOT, CD, 285))
    store = _catalog(tmp_path, current, CD)
    _relocate(store, CD_ID, f"{LEGACY_ROOT}/{CD}")
    return _december_12_manifest(tmp_path, legacy), current, store


def test_a_december_12_entry_reruns_from_the_current_sorted_folder(tmp_path: Path) -> None:
    """The rerun takes the folder and counts of the set now, and keeps the source identity."""
    manifest, report, store = _cd_case(tmp_path)
    source = _entries(manifest)[CD_ID]
    assert source["set_prefix"] == f"{LEGACY_ROOT}/{CD}"

    result = _add(tmp_path, manifest, report, store, CD_ID, "pose-1224")

    rerun = _entries(manifest)[f"{CD_ID}-pose-1224"]
    folder = f"IHV/PUBLISHED/BLOCKS/{CD}"
    assert result["output_prefix"] == f"{folder}/derivatives/odm-pose-1224"
    assert (result["source_entry"], result["published_map"]) == ("completed", CD_MAP)
    assert rerun["set_prefix"] == f"{SORTED_ROOT}/{CD}"
    assert rerun["relative_set_path"] == CD
    assert (rerun["file_count"], rerun["processing_file_count"]) == (1425, 1140)
    assert (source["file_count"], source["processing_file_count"]) == (1445, 1156)
    assert rerun["workspace_mode"] == "node_local"
    assert rerun["rerun_of"] == CD_ID
    assert (
        rerun["published_map"]["storage_uri"]
        == f"s3://ihv-cenic/{folder}/odm_orthophoto.cog.tif"
    )
    assert "IHV_UPLOAD" not in json.dumps(rerun)


def test_the_tick_downloads_the_rerun_from_the_current_folder_with_its_counts(
    tmp_path: Path, monkeypatch
) -> None:
    """The tick plans the rerun from the current report. Its Jobs read the current folder."""
    manifest, report, store = _cd_case(tmp_path)
    _add(tmp_path, manifest, report, store, CD_ID, "pose-1224")
    report_path = tmp_path / "sorted-media-metadata-report.json"
    report_path.write_text(json.dumps(report))
    monkeypatch.setattr(
        "ingestion.odm.direct.batch_transitions._public_asset_is_available", lambda _uri: False
    )
    api = BatchApiDouble()

    result = advance_direct_odm_batch(
        metadata_report_path=report_path,
        approval_manifest_path=manifest,
        report_root=tmp_path,
        approved_by="josephording",
        create_approval=False,
        submit=True,
        store_kind="local",
        store_root=tmp_path / "catalog",
        batch_api=api,
    )

    rerun_id = f"{CD_ID}-pose-1224"
    assert {"dataset_id": rerun_id, "state": "odm_download_submitted"} in result["entries"]
    [job] = api.created
    assert job["metadata"]["name"] == direct_odm_transfer_job_name(
        rerun_id, stage="source-download"
    )
    script = json.dumps(job)
    assert f"s3:ihv-cenic/{SORTED_ROOT}/{CD}" in script
    assert "-eq 1140" in script
    assert "IHV_UPLOAD" not in script
    rerun = _entries(manifest)[rerun_id]
    assert "IHV_UPLOAD" not in json.dumps(build_local_odm_job(rerun, batch_id="b"))
    plan = json.loads((tmp_path / "direct-odm-batch" / f"{rerun_id}-plan.json").read_text())
    product = plan["orthomosaic_products"][0]
    assert product["dataset_id"] == f"{CD_MAP}-pose-1224"
    assert product["processing_metadata"]["odm_run"]["rerun_of"] == CD_MAP


def test_the_plain_e_set_is_not_its_twin_folder(tmp_path: Path) -> None:
    """The set whose folder ends in " E" has its own source record and map."""
    legacy = _report(
        LEGACY_ROOT,
        _set_record(LEGACY_ROOT, E_PLAIN, 224),
        _set_record(LEGACY_ROOT, E_TWIN, 112),
    )
    current = _report(
        SORTED_ROOT,
        _set_record(SORTED_ROOT, E_PLAIN, 221),
        _set_record(SORTED_ROOT, E_TWIN, 112),
    )
    store = _catalog(tmp_path, current, E_PLAIN, E_TWIN)
    manifest = _december_12_manifest(tmp_path, legacy)
    assert set(_entries(manifest)) == {E_ID, f"{E_ID}-e"}

    result = _add(tmp_path, manifest, current, store, E_ID, "pose-1224")

    rerun = _entries(manifest)[f"{E_ID}-pose-1224"]
    assert rerun["set_prefix"] == f"{SORTED_ROOT}/{E_PLAIN}"
    assert rerun["file_count"] == 1105
    assert result["published_map"] == "derived-odm-e-202512131430-001"


def test_a_failed_entry_drops_its_recovery_strategy(tmp_path: Path) -> None:
    """A failed December 12 entry reruns with the full recipe of a new approval."""
    legacy = _report(LEGACY_ROOT, _four_band(LEGACY_ROOT, CD, 289))
    current = _report(SORTED_ROOT, _four_band(SORTED_ROOT, CD, 285))
    store = _catalog(tmp_path, current, CD)
    manifest = _december_12_manifest(tmp_path, legacy, **{CD_ID: "failed"})
    assert _entries(manifest)[CD_ID]["odm_orthophoto_strategy"] == "spatially-tiled-bands"

    result = _add(tmp_path, manifest, current, store, CD_ID, "pose-1224")

    assert result["source_entry"] == "failed"
    assert "odm_orthophoto_strategy" not in _entries(manifest)[f"{CD_ID}-pose-1224"]


def _cacc_case(tmp_path: Path) -> tuple[Path, dict[str, Any], CatalogStore]:
    """Return a manifest with no Ca+Cb+Cc entry, the current report, and the catalog.

    The map registered in September from a report that gave the set no block, so its source
    and map IDs have none. The current report gives it the block ``Ca+Cb+Cc``.
    """

    september = _report(SORTED_ROOT, _set_record(SORTED_ROOT, CACC, 590, block=None))
    current = _report(SORTED_ROOT, _set_record(SORTED_ROOT, CACC, 590))
    store = _catalog(tmp_path, september, CACC)
    manifest = tmp_path / "direct-odm-batch-approval.json"
    manifest.write_text(json.dumps({"candidates": []}))
    return manifest, current, store


def test_a_map_in_the_older_naming_is_found_through_the_catalog(tmp_path: Path) -> None:
    """The current plan names the set otherwise. The rerun still names the published map."""
    manifest, report, store = _cacc_case(tmp_path)
    plan = build_sorted_odm_pipeline_report(report, selected_set_id=CACC_ID)
    assert plan["orthomosaic_products"] == []
    probed: list[str] = []

    result = _add(
        tmp_path,
        manifest,
        report,
        store,
        CACC_ID,
        "recipe-1224",
        public_asset_probe=lambda uri: probed.append(uri) or True,
    )

    folder = f"IHV/PUBLISHED/BLOCKS/{CACC}"
    assert probed == [
        f"{PUBLIC}IHV/PUBLISHED/BLOCKS/Ca%2BCb%2BCc/2026-05-29/m3m/DJI_202605291431_007/"
        "odm_orthophoto.cog.tif"
    ]
    assert result["output_prefix"] == f"{folder}/derivatives/odm-recipe-1224"
    assert (result["source_entry"], result["published_map"]) == (None, CACC_MAP)
    assert (
        _entries(manifest)[f"{CACC_ID}-recipe-1224"]["set_prefix"] == f"{SORTED_ROOT}/{CACC}"
    )


def test_a_rerun_of_a_map_in_the_older_naming_registers_and_promotes(tmp_path: Path) -> None:
    """The rerun product takes the published ID, binds the old source, and supersedes it."""
    manifest, report, store = _cacc_case(tmp_path)
    _add(tmp_path, manifest, report, store, CACC_ID, "recipe-1224")
    entry = _entries(manifest)[f"{CACC_ID}-recipe-1224"]
    plan = build_sorted_odm_pipeline_report(
        report, selected_set_id=str(entry["relative_set_path"])
    )
    rerun_plan = apply_entry_outputs(plan, entry)
    register_plan(store, rerun_plan)
    rerun_id = f"{CACC_MAP}-recipe-1224"
    rerun = store.dataset_queries.load(rerun_id)
    assert rerun.data["derived_from"] == [CACC_ID]
    assert rerun.stac_listed is False
    sources = [
        r.dataset_id for r in store.dataset_queries.list() if "ca+cb+cc" in r.dataset_id
    ]
    assert sources == []
    plan_path = tmp_path / "rerun-plan.json"
    plan_path.write_text(json.dumps(rerun_plan))
    entries = _entries(manifest)
    entries[f"{CACC_ID}-recipe-1224"]["execution"] = {
        "state": "completed",
        "report_paths": {"plan": str(plan_path)},
    }
    manifest.write_text(json.dumps({"candidates": list(entries.values())}))

    result = rerun_promotion.promote_manifest_entry(
        approval_manifest_path=manifest,
        report_root=tmp_path,
        dataset_id=f"{CACC_ID}-recipe-1224",
        reason="the rerun review is clean",
        store=store,
        record_by="map_direct_odm_promote_job",
        public_asset_probe=lambda _uri: True,
        review_reader=lambda _cog: {"status": "clean", "flags": []},
        promoted_at="2026-12-24T03:00:00Z",
    )

    assert (result["dataset_id"], result["archived"]) == (rerun_id, [CACC_MAP])
    assert store.dataset_queries.load(CACC_MAP).data["superseded_by"] == rerun_id
    assert store.dataset_queries.load(rerun_id).stac_listed is True


def _records(tmp_path: Path) -> dict[str, dict[str, Any]]:
    """Return the catalog records of Cd `_015` as plain data, for changed copies."""

    _, _, store = _cd_case(tmp_path)
    return {record.dataset_id: dict(record.data) for record in store.dataset_queries.list()}


def _source(records: dict[str, dict[str, Any]], report: dict[str, Any], **entry: Any) -> Any:
    """Resolve the Cd `_015` rerun source from changed catalog records."""

    return current_rerun_source(
        CD_ID,
        entry or None,
        metadata_report=report,
        catalog=RerunCatalog.from_records(records.values()),
        public_asset_probe=lambda _uri: True,
    )


def test_a_source_record_under_another_id_is_found_by_its_legacy_folder(
    tmp_path: Path,
) -> None:
    """A catalog source with another ID that names the entry's legacy folder is the set."""
    records = _records(tmp_path)
    source = records.pop(CD_ID) | {"dataset_id": "drone-multispectral-cd-202512171409-015"}
    records[source["dataset_id"]] = source
    records[CD_MAP]["derived_from"] = [source["dataset_id"]]
    report = _report(SORTED_ROOT, _four_band(SORTED_ROOT, CD, 285))

    found = _source(records, report, set_prefix=f"{LEGACY_ROOT}/{CD}")

    assert found.source_record == source["dataset_id"]
    assert found.fields["set_prefix"] == f"{SORTED_ROOT}/{CD}"
    assert found.published_map["dataset_id"] == CD_MAP
    with pytest.raises(ValueError, match="no source record"):
        _source(records, report)


def _split(records: dict[str, dict[str, Any]]) -> None:
    """Split the set into two current folders."""
    folders = [f"s3://ihv-cenic/{SORTED_ROOT}/{CD}/", f"s3://ihv-cenic/{SORTED_ROOT}/{CD}-b/"]
    records[CD_ID]["relocation"] = {"original_folders": [], "current_folders": folders}


def _unsorted(records: dict[str, dict[str, Any]]) -> None:
    """Point the source record at an unsorted folder."""
    records[CD_ID]["storage_uri"] = f"s3://ihv-cenic/IHV_UPLOAD/_unsorted/M3M/{CD}/"
    records[CD_ID].pop("relocation", None)


def _second_map(records: dict[str, dict[str, Any]]) -> None:
    """Add a second ODM map of the same source."""
    records["derived-odm-cd-trial"] = records[CD_MAP] | {"dataset_id": "derived-odm-cd-trial"}


def _no_map(records: dict[str, dict[str, Any]]) -> None:
    """Remove the published map."""
    records.pop(CD_MAP)


@pytest.mark.parametrize(
    ("change", "report_root", "message"),
    [
        (_split, SORTED_ROOT, "spans 2 folders"),
        (_unsorted, SORTED_ROOT, "not in a sorted folder"),
        (_second_map, SORTED_ROOT, "needs one published ODM map.*found .*trial"),
        (_no_map, SORTED_ROOT, "needs one published ODM map.*found none"),
        (lambda _records: None, LEGACY_ROOT, "0 set records at IHV/SORTED"),
    ],
)
def test_a_rerun_source_that_is_not_one_current_set_with_one_map_is_refused(
    tmp_path: Path, change: Any, report_root: str, message: str
) -> None:
    """A split set, an unsorted set, a stale report, or an unclear map stops the request."""
    records = _records(tmp_path)
    change(records)
    report = _report(report_root, _four_band(report_root, CD, 285))
    with pytest.raises(ValueError, match=message):
        _source(records, report)


def test_a_published_cog_that_does_not_answer_is_refused(tmp_path: Path) -> None:
    """The map that the rerun replaces must still answer at its public URL."""
    manifest, report, store = _cd_case(tmp_path)
    before = manifest.read_text()
    with pytest.raises(ValueError, match="published COG does not answer"):
        _add(
            tmp_path,
            manifest,
            report,
            store,
            CD_ID,
            "pose-1224",
            public_asset_probe=lambda _uri: False,
        )
    assert manifest.read_text() == before
