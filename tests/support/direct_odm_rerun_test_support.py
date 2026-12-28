"""Shared fixtures for the reruns of a published direct-ODM set.

The rerun tests, the promotion tests, and the Dagster rerun job tests use one set: the H4
multispectral flight of 2026-01-08. Each helper writes into the test folder that it gets.
``sorted_set``, ``sorted_report``, and ``sorted_catalog`` build the reports and catalogs of
other sorted sets, for the tests of sets that moved and of processing groups.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ingestion.catalog.local.store import CatalogStore
from ingestion.odm.direct import batch_reruns
from ingestion.odm.direct.rerun_sources import RerunCatalog
from ingestion.odm.direct.batch_approval import build_direct_odm_batch_approval_manifest
from ingestion.odm.direct.entry_outputs import apply_entry_outputs
from ingestion.odm.sorted.planning import build_sorted_odm_pipeline_report
from ingestion.odm.sorted.registration import register_published_sorted_odm_products
from tests.support.sorted_odm_pipeline_test_support import _metadata_report, m3m_file_rows

SOURCE_ID = "drone-multispectral-20260108-h4-dji-202601081557-002"
PUBLISHED_ID = "derived-odm-h4-202601081557-002"
SET = "IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002"
SORTED_SET = "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002"
TOKEN = "recipe-1223"
RERUN_ID = f"{SOURCE_ID}-{TOKEN}"
RERUN_PRODUCT_ID = f"{PUBLISHED_ID}-{TOKEN}"
RERUN_COG = f"s3://ihv-cenic/{SET}/derivatives/odm-{TOKEN}/odm_orthophoto.cog.tif"
PUBLIC = "https://s3-west.nrp-nautilus.io/ihv-cenic/"
ARCHIVE = "ihv-derived-rasters-superseded"
SPATIAL = {
    "bbox": [-122.899, 38.454, -122.897, 38.456],
    "footprint": {
        "type": "Polygon",
        "coordinates": [
            [[-122.899, 38.454], [-122.897, 38.454], [-122.897, 38.456], [-122.899, 38.454]]
        ],
    },
}


BAND_BYTES = 10_087_424
SortedSet = tuple[dict[str, Any], list[dict[str, Any]]]


def sorted_set(
    root: str,
    relative: str,
    captures: int,
    *,
    rgb: bool = True,
    block: str | None = "",
) -> SortedSet:
    """Return one ready multispectral set record of a sorted-media report, with its file rows.

    Args:
        root: Report root, legacy or current.
        relative: Set path below the root.
        captures: Captures in the folder. Each has four band TIFFs and, with ``rgb``, one JPG.
        rgb: Whether each capture has its RGB JPG.
        block: Block of the path metadata. The default takes it from the path, as the current
            parser does. None leaves it out, as the reports of September did for Ca+Cb+Cc.
    """

    block_id, date, source, name = relative.split("/")
    rows = m3m_file_rows(relative, captures, rgb=rgb, root=root)
    record = {
        "asset_class": "drone_multispectral",
        "classification_confidence": "high",
        "extracted_metadata": {
            "capture_start": f"{date}T14:09:00Z",
            "capture_end": f"{date}T14:20:00Z",
            "capture_geometry": {"bbox": [-122.8944, 38.4598, -122.8939, 38.4602]},
        },
        "file_count": len(rows),
        "modality": "multispectral",
        "path_metadata": {
            "block_id": block_id if block == "" else block,
            "capture_date": date,
            "review_notes": [],
            "set_name": name,
            "source": source.lower(),
        },
        "relative_set_path": relative,
        "set_prefix": f"{root}/{relative}",
        "status": "ready",
        "total_size": len(rows) * BAND_BYTES,
    }
    return record, rows


def sorted_report(root: str, *sets: SortedSet) -> dict[str, Any]:
    """Return a sorted-media metadata report of the given sets and their file rows."""

    return {
        "files": [row for _, rows in sets for row in rows],
        "source": {"bucket": "ihv-cenic", "prefix": root, "uri": f"s3://ihv-cenic/{root}/"},
        "set_validation": {"sets": [record for record, _ in sets]},
    }


def sorted_catalog(tmp_path: Path, report: dict[str, Any], *relatives: str) -> CatalogStore:
    """Register the source record and published map of each set, from its sorted folder."""

    store = CatalogStore.from_path(tmp_path / "catalog")
    for relative in relatives:
        plan = build_sorted_odm_pipeline_report(
            report, selected_set_id=f"{report['source']['prefix']}/{relative}"
        )
        register_plan(store, plan)
    return store


def write_manifest(tmp_path: Path, state: str | None = "completed") -> Path:
    """Write an approval manifest whose one multispectral entry has the given state.

    Args:
        tmp_path: Test folder.
        state: Execution state of the entry, or None for a manifest with no entries.

    Returns:
        Path of the manifest.
    """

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


def register_plan(store: CatalogStore, plan: dict[str, Any]) -> None:
    """Register the source set and the published map of one plan, as the batch tick does."""

    register_published_sorted_odm_products(
        plan,
        store,
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: SPATIAL,
    )


def published_store(tmp_path: Path) -> CatalogStore:
    """Return the local catalog with the source set and the published map of the set."""

    store = CatalogStore.from_path(tmp_path / "catalog")
    try:
        store.dataset_queries.load(PUBLISHED_ID)
    except FileNotFoundError:
        register_plan(
            store,
            build_sorted_odm_pipeline_report(_metadata_report(), selected_set_id=SOURCE_ID),
        )
    return store


def rerun_arguments(tmp_path: Path, manifest: Path) -> dict[str, Any]:
    """Return the add arguments of the rerun, with test doubles for Dagster and S3.

    Args:
        tmp_path: Test folder and report root. The local catalog goes in ``catalog``.
        manifest: Approval manifest.

    Returns:
        Keyword arguments for :func:`batch_reruns.add_rerun_entry`.
    """

    return {
        "approval_manifest_path": manifest,
        "report_root": tmp_path,
        "dataset_id": SOURCE_ID,
        "run_token": TOKEN,
        "reason": "rerun with the pose recipe",
        "approved_by": "operator",
        "active_runs": lambda: [],
        "metadata_report": _metadata_report(),
        "catalog": RerunCatalog.from_store(published_store(tmp_path)),
        "prefix_is_empty": lambda _prefix: True,
        "public_asset_probe": lambda _uri: True,
        "added_at": "2026-12-23T20:00:00Z",
    }


def report_file(tmp_path: Path) -> Path:
    """Write the current sorted-media metadata report, and return its path."""

    path = tmp_path / "sorted-media-metadata-report.json"
    path.write_text(json.dumps(_metadata_report()))
    return path


def request_arguments(tmp_path: Path, manifest: Path) -> dict[str, Any]:
    """Return the arguments of :func:`batch_reruns.add_rerun_requests` with test doubles."""

    arguments = rerun_arguments(tmp_path, manifest)
    for name in ("dataset_id", "run_token", "reason", "metadata_report", "added_at"):
        arguments.pop(name)
    return arguments | {"metadata_report_path": report_file(tmp_path)}


def cli_arguments(tmp_path: Path, manifest: Path) -> list[str]:
    """Return the shared ``rerun_batch add`` arguments for the local catalog of the set."""

    published_store(tmp_path)
    return [
        "--manifest",
        str(manifest),
        "--report-root",
        str(tmp_path),
        "--metadata-report",
        str(report_file(tmp_path)),
        "--store-kind",
        "local",
        "--store-root",
        str(tmp_path / "catalog"),
        "--dataset-id",
        SOURCE_ID,
        "--run-token",
        TOKEN,
        "--approved-by",
        "operator",
    ]


def add_rerun(tmp_path: Path, manifest: Path, **changes: Any) -> dict[str, Any]:
    """Add the rerun of the published set with test doubles for Dagster and S3.

    Args:
        tmp_path: Test folder and report root.
        manifest: Approval manifest.
        **changes: Arguments that replace the defaults of :func:`rerun_arguments`.

    Returns:
        The result of :func:`batch_reruns.add_rerun_entry`.
    """

    return batch_reruns.add_rerun_entry(**(rerun_arguments(tmp_path, manifest) | changes))


def manifest_entries(manifest: Path) -> dict[str, dict[str, Any]]:
    """Return the manifest entries by dataset ID."""

    return {
        entry["dataset_id"]: entry for entry in json.loads(manifest.read_text())["candidates"]
    }


def node_local_rerun_entry(tmp_path: Path) -> dict[str, Any]:
    """Return the rerun entry that ``add`` writes, as a node-local entry."""

    manifest = write_manifest(tmp_path)
    add_rerun(tmp_path, manifest)
    return manifest_entries(manifest)[RERUN_ID] | {"workspace_mode": "node_local"}


def register_products(tmp_path: Path) -> tuple[CatalogStore, dict[str, Any]]:
    """Register the published product, then the rerun product of the same set.

    Args:
        tmp_path: Test folder. The local catalog goes in ``catalog``.

    Returns:
        The local catalog and the rerun plan.
    """

    store = published_store(tmp_path)
    plan = build_sorted_odm_pipeline_report(_metadata_report(), selected_set_id=SOURCE_ID)
    rerun_plan = apply_entry_outputs(plan, node_local_rerun_entry(tmp_path))
    register_plan(store, rerun_plan)
    return store, rerun_plan


def completed_rerun(tmp_path: Path, **fields: Any) -> tuple[Path, CatalogStore]:
    """Return a manifest with a completed rerun, and a catalog with both products.

    Args:
        tmp_path: Test folder.
        **fields: Extra fields of the rerun entry, for example ``auto_promote``.

    Returns:
        The manifest path and the local catalog.
    """

    store, rerun_plan = register_products(tmp_path)
    plan_path = tmp_path / "rerun-plan.json"
    plan_path.write_text(json.dumps(rerun_plan))
    manifest = tmp_path / "direct-odm-batch-approval.json"
    entries = manifest_entries(manifest)
    entries[RERUN_ID].update(fields)
    entries[RERUN_ID]["execution"] = {
        "state": "completed",
        "report_paths": {"plan": str(plan_path)},
    }
    manifest.write_text(json.dumps({"candidates": list(entries.values())}))
    return manifest, store


def stac_item_path(
    tmp_path: Path, dataset_id: str, collection: str = "ihv-derived-rasters"
) -> Path:
    """Return the local STAC item path of a derived raster."""

    return tmp_path / "catalog/catalog/stac/items" / collection / f"{dataset_id}.json"


def catalog_audit(tmp_path: Path) -> list[dict[str, Any]]:
    """Return the rows of the local catalog audit, oldest first."""

    log = tmp_path / "catalog/logs/catalog_audit.jsonl"
    return [json.loads(line) for line in log.read_text().splitlines()]


__all__ = [
    "ARCHIVE",
    "BAND_BYTES",
    "PUBLIC",
    "PUBLISHED_ID",
    "RERUN_COG",
    "RERUN_ID",
    "RERUN_PRODUCT_ID",
    "SET",
    "SORTED_SET",
    "SOURCE_ID",
    "SPATIAL",
    "TOKEN",
    "add_rerun",
    "catalog_audit",
    "cli_arguments",
    "completed_rerun",
    "manifest_entries",
    "node_local_rerun_entry",
    "published_store",
    "register_plan",
    "register_products",
    "report_file",
    "sorted_catalog",
    "sorted_report",
    "sorted_set",
    "request_arguments",
    "rerun_arguments",
    "stac_item_path",
    "write_manifest",
]
