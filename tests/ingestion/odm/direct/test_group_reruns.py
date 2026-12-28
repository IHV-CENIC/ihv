"""Rerun a published map of several sets as one processing group.

The records follow the production shapes of December 28. The Cd 2025-12-17 map of
``mission-2025-12-17-cd-same-day`` derives from flights ``_011`` and ``_012``, which each have
a single map too. The two Big 2 maps of 2026-05-27 derive from the same two flights, so a
second map of the same sets stands for them. No report lists a set of the group, and the
catalog has no source record of it.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ingestion.catalog.local.store import CatalogStore
from ingestion.odm.direct import batch_reruns, rerun_promotion
from ingestion.odm.direct.batch_transfer_jobs import direct_odm_transfer_job_name
from ingestion.odm.direct.entry_outputs import apply_entry_outputs
from ingestion.odm.direct.rerun_sources import RerunCatalog
from ingestion.odm.runner import advance_direct_odm_batch
from ingestion.odm.sorted.planning import build_sorted_odm_pipeline_report
from ingestion.workflows.pipeline import update_dataset_record
from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from tests.support.direct_odm_rerun_test_support import (
    PUBLIC,
    register_plan,
    sorted_catalog,
    sorted_report,
    sorted_set,
)

ROOT = "IHV/SORTED/BLOCKS"
DAY = "Cd/2025-12-17/m3m"
FIRST = f"{DAY}/DJI_202512171148_011"
SECOND = f"{DAY}/DJI_202512171218_012"
FIRST_ID = "drone-multispectral-20251217-cd-dji-202512171148-011"
SECOND_ID = "drone-multispectral-20251217-cd-dji-202512171218-012"
GROUP = f"BLOCKS/{DAY}/mission-2025-12-17-cd-same-day"
GROUP_ID = "drone-multispectral-20251217-cd-mission-2025-12-17-cd-same-day"
GROUP_MAP = "derived-odm-cd-20251217-mission-2025-12-17-cd-same-day"
OTHER = f"BLOCKS/{DAY}/MISSIONS/mission-2025-12-17-cd-1148-1218"
OTHER_MAP = "derived-odm-cd-20251217-mission-2025-12-17-cd-1148-1218"
TOKEN = "group-1228"
RERUN_ID = f"{GROUP_ID}-{TOKEN}"


def _map_record(relative: str, report: dict[str, Any]) -> dict[str, Any]:
    """Return the set record that made a published map of both flights in the old pipeline."""

    records = {
        record["relative_set_path"]: record for record in report["set_validation"]["sets"]
    }
    return {
        "asset_class": "drone_multispectral",
        "extracted_metadata": {},
        "file_count": records[FIRST]["file_count"] + records[SECOND]["file_count"],
        "modality": "multispectral",
        "path_metadata": {
            "block_id": "Cd",
            "capture_date": "2025-12-17",
            "set_name": relative.rsplit("/", 1)[-1],
            "source": "m3m",
        },
        "relative_set_path": relative,
        "set_prefix": f"IHV/SORTED/{relative}",
        "source_inputs": [
            {
                "capture_date": "2025-12-17",
                "dataset_id": dataset_id,
                "set_prefix": f"{ROOT}/{member}",
                "source": member.rsplit("/", 1)[-1],
            }
            for member, dataset_id in ((FIRST, FIRST_ID), (SECOND, SECOND_ID))
        ],
        "status": "ready",
        "total_size": records[FIRST]["total_size"] + records[SECOND]["total_size"],
    }


def _register_map(
    store: CatalogStore, report: dict[str, Any], relative: str, map_id: str
) -> None:
    """Register a published map of both flights at its folder, as the old pipeline did."""

    metadata = {"source": report["source"], "set_validation": {"sets": []}}
    metadata["set_validation"]["sets"].append(_map_record(relative, report))
    plan = build_sorted_odm_pipeline_report(metadata, selected_set_id=relative)
    product = plan["orthomosaic_products"][0]
    cog = f"IHV/PUBLISHED/{relative}/odm_orthophoto.cog.tif"
    product.update(
        dataset_id=map_id,
        ihv_storage_prefix=f"IHV/PUBLISHED/{relative}/",
        storage_uri=f"s3://ihv-cenic/{cog}",
        public_asset_uri=PUBLIC + cog,
    )
    register_plan(store, plan)


def _case(tmp_path: Path, *, second_map: bool = False) -> tuple[Path, dict[str, Any], Any]:
    """Return an empty manifest, the current report, and the catalog of the Cd group."""

    report = sorted_report(ROOT, sorted_set(ROOT, FIRST, 20), sorted_set(ROOT, SECOND, 30))
    store = sorted_catalog(tmp_path, report, FIRST, SECOND)
    _register_map(store, report, GROUP, GROUP_MAP)
    if second_map:
        _register_map(store, report, OTHER, OTHER_MAP)
    manifest = tmp_path / "direct-odm-batch-approval.json"
    manifest.write_text(json.dumps({"candidates": []}))
    return manifest, report, store


def _add(
    tmp_path: Path, manifest: Path, report: dict[str, Any], store: Any, **changes: Any
) -> dict[str, Any]:
    """Add the group rerun with doubles for Dagster and S3, and the published COG answering."""

    arguments: dict[str, Any] = {
        "approval_manifest_path": manifest,
        "report_root": tmp_path,
        "map_id": GROUP_MAP,
        "run_token": TOKEN,
        "reason": "rerun with the panel factors of each flight",
        "approved_by": "josephording",
        "active_runs": lambda: [],
        "metadata_report": report,
        "catalog": RerunCatalog.from_store(store),
        "prefix_is_empty": lambda _prefix: True,
        "public_asset_probe": lambda _uri: True,
        "added_at": "2026-12-28T20:00:00Z",
    }
    return batch_reruns.add_rerun_entry(**(arguments | changes))


def _entry(manifest: Path) -> dict[str, Any]:
    """Return the one manifest entry."""

    [entry] = json.loads(manifest.read_text())["candidates"]
    return entry


def test_a_map_of_several_sets_reruns_as_one_group_from_their_folders(
    tmp_path: Path,
) -> None:
    """The entry reads each flight in its sorted folder and writes below the group map."""
    manifest, report, store = _case(tmp_path)

    result = _add(tmp_path, manifest, report, store)

    entry = _entry(manifest)
    folder = f"IHV/PUBLISHED/{GROUP}"
    assert result["dataset_id"] == entry["dataset_id"] == RERUN_ID
    assert result["output_prefix"] == f"{folder}/derivatives/odm-{TOKEN}"
    assert (result["published_map"], result["alternate_maps"]) == (GROUP_MAP, [])
    assert entry["rerun_of"] == GROUP_ID
    assert entry["set_prefix"] == f"IHV/SORTED/{GROUP}"
    assert [member["set_prefix"] for member in entry["source_inputs"]] == [
        f"{ROOT}/{FIRST}",
        f"{ROOT}/{SECOND}",
    ]
    assert [member["dataset_id"] for member in entry["source_inputs"]] == [FIRST_ID, SECOND_ID]
    assert (entry["file_count"], entry["processing_file_count"]) == (258, 200)
    assert entry["source_image_selection"] == "m3m_four_band"
    assert entry["group_set_record"]["path_metadata"]["block_id"] == "Cd"
    assert "IHV_UPLOAD" not in json.dumps(entry)


def test_the_tick_downloads_each_flight_and_plans_the_group_from_its_record(
    tmp_path: Path, monkeypatch
) -> None:
    """No report lists the group, so the tick plans it from the record that the entry keeps."""
    manifest, report, store = _case(tmp_path)
    _add(tmp_path, manifest, report, store)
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

    assert {"dataset_id": RERUN_ID, "state": "odm_download_submitted"} in result["entries"]
    [job] = api.created
    assert job["metadata"]["name"] == direct_odm_transfer_job_name(
        RERUN_ID, stage="source-download"
    )
    script = json.dumps(job)
    assert f"s3:ihv-cenic/{ROOT}/{FIRST}" in script
    assert f"s3:ihv-cenic/{ROOT}/{SECOND}" in script
    assert "-eq 200" in script
    plan = json.loads((tmp_path / "direct-odm-batch" / f"{RERUN_ID}-plan.json").read_text())
    [product] = plan["orthomosaic_products"]
    assert product["dataset_id"] == f"{GROUP_MAP}-{TOKEN}"
    assert product["derived_from"] == [FIRST_ID, SECOND_ID]
    assert product["block_id"] == "Cd"
    assert product["processing_metadata"]["odm_run"]["rerun_of"] == GROUP_MAP


def test_a_group_rerun_replaces_each_map_of_the_same_flights(tmp_path: Path) -> None:
    """A second map of the same flights is an alternate map of the rerun."""
    manifest, report, store = _case(tmp_path, second_map=True)

    result = _add(tmp_path, manifest, report, store)

    assert (result["published_map"], result["alternate_maps"]) == (GROUP_MAP, [OTHER_MAP])
    assert _entry(manifest)["published_map"]["alternate_maps"] == [OTHER_MAP]


def test_a_group_rerun_registers_and_promotes_over_both_maps(tmp_path: Path) -> None:
    """The rerun map keeps the flights as its lineage and supersedes both earlier maps."""
    manifest, report, store = _case(tmp_path, second_map=True)
    _add(tmp_path, manifest, report, store)
    entry = _entry(manifest)
    metadata = {"source": report["source"], "set_validation": {"sets": []}}
    metadata["set_validation"]["sets"].append(entry["group_set_record"])
    plan = apply_entry_outputs(
        build_sorted_odm_pipeline_report(metadata, selected_set_id=entry["relative_set_path"]),
        entry,
    )
    register_plan(store, plan)
    plan_path = tmp_path / "rerun-plan.json"
    plan_path.write_text(json.dumps(plan))
    entry["execution"] = {"state": "completed", "report_paths": {"plan": str(plan_path)}}
    manifest.write_text(json.dumps({"candidates": [entry]}))

    result = rerun_promotion.promote_manifest_entry(
        approval_manifest_path=manifest,
        report_root=tmp_path,
        dataset_id=RERUN_ID,
        reason="the rerun review is clean",
        store=store,
        record_by="map_direct_odm_promote_job",
        public_asset_probe=lambda _uri: True,
        review_reader=lambda _cog: {"status": "clean", "flags": []},
        promoted_at="2026-12-28T22:00:00Z",
    )

    rerun_map = f"{GROUP_MAP}-{TOKEN}"
    assert result["supersedes"] == sorted([GROUP_MAP, OTHER_MAP])
    for replaced in (GROUP_MAP, OTHER_MAP):
        assert store.dataset_queries.load(replaced).data["superseded_by"] == rerun_map
    rerun = store.dataset_queries.load(rerun_map)
    assert (rerun.stac_listed, rerun.data["derived_from"]) == (True, [FIRST_ID, SECOND_ID])


def _unsorted(store: CatalogStore) -> None:
    """Move the second flight back to the unsorted upload folder, as 2026-06-01 `_003` is."""

    record = store.dataset_queries.load(SECOND_ID)
    folder = "IHV_UPLOAD/_unsorted/M3M/DJI_202512171218_012/"
    update_dataset_record(
        store,
        record,
        record.data
        | {"storage_uri": f"s3://ihv-cenic/{folder}", "ihv_storage_prefix": folder},
        event="dataset_relocated",
    )


def _rerun_map(store: CatalogStore) -> None:
    """Mark the group map as the product of an earlier rerun."""

    record = store.dataset_queries.load(GROUP_MAP)
    metadata = copy.deepcopy(record.data["processing_metadata"])
    metadata["odm_run"] = {"rerun_of": "derived-odm-older", "run_token": "older"}
    update_dataset_record(
        store, record, record.data | {"processing_metadata": metadata}, event="rerun"
    )


@pytest.mark.parametrize(
    ("change", "changes", "message"),
    [
        (_unsorted, {}, "not in a sorted folder"),
        (_rerun_map, {}, "no ODM map of that ID that is not a rerun"),
        (None, {"map_id": "derived-odm-cd-202512171148-011"}, "a map of several sets"),
        (None, {"dataset_id": FIRST_ID}, "not both"),
        (None, {"map_id": ""}, "not both"),
        (None, {"public_asset_probe": lambda _uri: False}, "does not answer"),
    ],
)
def test_a_group_rerun_that_cannot_read_its_flights_is_refused(
    tmp_path: Path, change, changes: dict[str, Any], message: str
) -> None:
    """The manifest stays as it was, and the reason names the fault."""
    manifest, report, store = _case(tmp_path)
    if change is not None:
        change(store)

    with pytest.raises(ValueError, match=message):
        _add(tmp_path, manifest, report, store, **changes)

    assert json.loads(manifest.read_text())["candidates"] == []
