"""Check a verified relocation, then write the ledger and the catalog paths before a delete."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from common.io.json_helpers import write_json_object_atomically
from ingestion.catalog.local.store import CatalogStore
from ingestion.odm.survey.path_update import deletion_ready, update_capture_paths
from ingestion.odm.survey.relocations import SourceRelocations
from ingestion.workflows.pipeline import register_dataset
from tests.support.survey_bucket_support import InMemoryBucket

BUCKET = "ihv-cenic"
UNSORTED = "IHV_UPLOAD/_unsorted/M3M/DJI_202606291149_001/"
BIG_1 = "IHV/SORTED/UGCS/Big-1/2026-06-29/m3m/DJI_202606291149_001/"
BIG_2 = "IHV/SORTED/UGCS/Big-2/2026-06-29/m3m/DJI_202606291149_001/"
MRK = "DJI_202606291149_001_Timestamp.MRK"
ROUTE_1 = [
    "DJI_20260629115001_0001_D.JPG",
    "DJI_20260629115001_0001_MS_G.TIF",
    "DJI_20260629115101_0002_D.JPG",
    "DJI_20260629115101_0002_MS_G.TIF",
]
ROUTE_2 = ["DJI_20260629115201_0003_D.JPG", "DJI_20260629115201_0003_MS_G.TIF"]
EMPTY = "DJI_20260629115201_0003_D.SRT"
SOURCE_ID = "drone-multispectral-20260629-dji-202606291149-001"
MAP_ID = "big-1-2026-06-29-orthomosaic"
AT = "2026-12-22T19:30:00Z"


def _dataset(dataset_id: str, asset_class: str, storage_uri: str, **extra: Any) -> dict:
    return dict(
        dataset_id=dataset_id,
        asset_class=asset_class,
        modality="multispectral_image",
        source="m3m",
        capture_start="2026-06-29T18:49:00Z",
        capture_end="2026-06-29T19:10:00Z",
        processing_state="registered",
        storage_uri=storage_uri,
        **extra,
    )


@pytest.fixture
def split(tmp_path: Path) -> dict[str, Any]:
    """Copy one flight into two route folders, keep the original, and record a map of it."""
    names = ROUTE_1 + ROUTE_2 + [MRK, EMPTY]
    bucket = InMemoryBucket(
        {
            UNSORTED + n: (0 if n == EMPTY else 100 + i, f'"{i:032x}"')
            for i, n in enumerate(names)
        }
    )
    bucket.copy(UNSORTED, {BIG_1: ROUTE_1 + [MRK], BIG_2: ROUTE_2 + [MRK, EMPTY]})
    root = tmp_path / "reports"
    journal = dict(
        schema_version=1,
        sources={UNSORTED: dict(status="qualified", inventory_sha256="a" * 64)},
        products={"f" * 64: dict(state="completed", entry=dict(source_inputs=[]))},
    )
    write_json_object_atomically(root / "survey-areas" / "state.json", journal)
    store = CatalogStore.from_path(tmp_path / "catalog")
    register_dataset(
        _dataset(SOURCE_ID, "drone_multispectral", f"s3://{BUCKET}/{UNSORTED}"), store
    )
    register_dataset(
        _dataset(
            MAP_ID,
            "derived_raster",
            f"s3://{BUCKET}/IHV/PUBLISHED/maps/{MAP_ID}.tif",
            source_metadata=dict(
                source_inputs=[dict(dataset_id=SOURCE_ID, set_prefix=UNSORTED)]
            ),
        ),
        store,
    )
    return dict(bucket=bucket, root=root, store=store, journal=journal)


def _update(split: dict[str, Any], *, apply: bool, pieces=(BIG_1, BIG_2)) -> dict[str, Any]:
    return update_capture_paths(
        client=split["bucket"],
        store=split["store"],
        report_root=split["root"],
        bucket=BUCKET,
        originals=[UNSORTED],
        pieces=list(pieces),
        at=AT,
        apply=apply,
    )


def _journal(split: dict[str, Any], **changes: Any) -> None:
    split["journal"].update(changes)
    write_json_object_atomically(
        split["root"] / "survey-areas" / "state.json", split["journal"]
    )


def test_a_dry_run_lists_every_change_and_writes_nothing(split):
    """The dry run names the source and map changes, and the ledger and catalog stay as is."""
    receipt = _update(split, apply=False)

    assert receipt["status"] == "ready" and receipt["refusals"] == []
    assert receipt["captures"] == [UNSORTED]
    changes = {(c["dataset_id"], c["field"]): c for c in receipt["catalog"]}
    assert changes[(SOURCE_ID, "storage_uri")]["after"] == f"s3://{BUCKET}/{BIG_1}"
    assert changes[(MAP_ID, "source_metadata.source_inputs[0].set_prefix")]["after"] == BIG_1
    assert not (split["root"] / "survey-areas" / "relocations.json").exists()
    assert (
        split["store"].dataset_queries.load(SOURCE_ID).data["storage_uri"].endswith(UNSORTED)
    )


def test_apply_writes_the_ledger_and_both_folders_into_the_catalog(split):
    """Each record keeps the original folder and lists the current folders."""
    receipt = _update(split, apply=True)

    assert receipt["status"] == "applied"
    ledger = SourceRelocations.load(split["root"] / "survey-areas" / "relocations.json")
    assert ledger.first_seen_key(BIG_2 + EMPTY) == UNSORTED + EMPTY
    assert ledger.digest() == receipt["ledger"]["after_sha256"]
    source = split["store"].dataset_queries.load(SOURCE_ID).data
    assert source["storage_uri"] == f"s3://{BUCKET}/{BIG_1}"
    assert source["relocation"] == dict(
        original_folders=[f"s3://{BUCKET}/{UNSORTED}"],
        current_folders=[f"s3://{BUCKET}/{BIG_1}", f"s3://{BUCKET}/{BIG_2}"],
    )
    product = split["store"].dataset_queries.load(MAP_ID).data
    assert product["source_metadata"]["source_inputs"][0] == dict(
        dataset_id=SOURCE_ID,
        set_prefix=BIG_1,
        relocation=dict(original_folders=[UNSORTED], current_folders=[BIG_1, BIG_2]),
    )
    (item,) = split["store"].layout.stac_items_dir.rglob(f"{SOURCE_ID}.json")
    assert json.loads(item.read_text())["properties"]["ihv:relocation"] == source["relocation"]
    assert Path(receipt["receipt"]).exists()
    assert json.loads(Path(receipt["receipt"]).read_text())["catalog"] == receipt["catalog"]


def test_a_second_apply_changes_nothing(split):
    """A rerun after a partial failure finds the ledger step and the catalog already done."""
    first = _update(split, apply=True)

    second = _update(split, apply=True)

    assert second["status"] == "applied"
    assert second["catalog"] == []
    assert second["ledger"]["after_sha256"] == first["ledger"]["after_sha256"]
    assert (
        len(
            SourceRelocations.load(split["root"] / "survey-areas" / "relocations.json").history
        )
        == 1
    )


@pytest.mark.parametrize(
    "change, reason",
    [
        (lambda s: _journal(s, sources={UNSORTED: dict(status="pending")}), "has not settled"),
        (lambda s: _journal(s, sources={}), "not in the survey journal"),
        (
            lambda s: _journal(
                s,
                products={
                    "e" * 64: dict(
                        state="queued", entry=dict(source_inputs=[dict(set_prefix=UNSORTED)])
                    )
                },
            ),
            "Unfinished map",
        ),
        (lambda s: s["bucket"].objects.pop(BIG_2 + MRK), "must be in every piece"),
        (
            lambda s: s["bucket"].objects.update(
                {UNSORTED + "DJI_20260629115001_0001_F_point0_frames/frame_0001.tif": (9, "f")}
            ),
            "has subfolders",
        ),
    ],
    ids=["unsettled", "unknown", "unfinished-map", "lost-sidecar", "subfolder"],
)
def test_a_refused_update_writes_nothing(split, change, reason):
    """Each refusal leaves the ledger and the catalog as they were."""
    change(split)

    receipt = _update(split, apply=True)

    assert receipt["status"] == "refused"
    assert any(reason in r for r in receipt["refusals"])
    assert not (split["root"] / "survey-areas" / "relocations.json").exists()
    assert "relocation" not in split["store"].dataset_queries.load(SOURCE_ID).data


def test_deletion_waits_for_a_survey_tick_with_the_new_ledger(split):
    """A tick that loaded the old ledger may still admit a map that reads the original."""
    receipt = _update(split, apply=True)

    assert deletion_ready(split["root"], receipt) == [
        "The survey has not run with the new ledger yet"
    ]
    _journal(split, relocations_sha256=receipt["ledger"]["after_sha256"])
    assert deletion_ready(split["root"], receipt) == []
    late = dict(state="queued", entry=dict(source_inputs=[dict(set_prefix=UNSORTED)]))
    _journal(split, products={"d" * 64: late})
    assert deletion_ready(split["root"], receipt)[0].startswith("Unfinished map dddddddd")


def test_a_map_admitted_after_the_update_reads_the_pieces_and_allows_the_delete(split):
    """A new admission downloads from the pieces, so it does not hold the delete."""
    receipt = _update(split, apply=True)
    key = UNSORTED + ROUTE_2[1]
    entry = dict(
        source_inputs=[dict(set_prefix=UNSORTED)],
        source_family_selection=dict(source_objects=[dict(key=key)]),
        source_locations={key: BIG_2 + ROUTE_2[1]},
    )
    _journal(
        split,
        relocations_sha256=receipt["ledger"]["after_sha256"],
        products={"c" * 64: dict(state="queued", entry=entry)},
    )

    assert deletion_ready(split["root"], receipt) == []
