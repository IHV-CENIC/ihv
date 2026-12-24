"""Promote a reviewed rerun of a published direct-ODM set.

The command line, the Dagster promote job, and the batch tick share one promotion path. The
tick promotes only a completed rerun with ``auto_promote: true`` and a clean review, and only
while the auto-promote setting is on.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ingestion.catalog.local.store import CatalogStore
from ingestion.odm.direct import rerun_promotion
from ingestion.odm.runner import advance_direct_odm_batch
from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from tests.support.direct_odm_rerun_test_support import (
    ARCHIVE,
    PUBLISHED_ID,
    RERUN_COG,
    RERUN_ID,
    RERUN_PRODUCT_ID,
    SET,
    add_rerun,
    catalog_audit,
    completed_rerun,
    manifest_entries,
    stac_item_path,
    write_manifest,
)
from tests.support.sorted_odm_pipeline_test_support import _metadata_report

CLEAN = {"status": "clean", "flags": []}
FLAGGED = {"status": "flagged", "flags": [{"kind": "hole"}]}
AT = "2026-12-24T01:00:00Z"


def _promote(tmp_path: Path, manifest: Path, store: CatalogStore, **changes: Any) -> Any:
    """Promote the rerun from the command line path with a review reader and a COG probe."""
    review = changes.pop("review", CLEAN)
    reads: list[str] = []
    arguments: dict[str, Any] = {
        "approval_manifest_path": manifest,
        "report_root": tmp_path,
        "dataset_id": RERUN_ID,
        "reason": "the rerun review is clean",
        "store": store,
        "public_asset_probe": lambda _uri: True,
        "review_reader": lambda cog: reads.append(cog) or review,
        "promoted_at": AT,
        "record_by": None,
    }
    result = rerun_promotion.promote_manifest_entry(**(arguments | changes))
    assert reads == [RERUN_COG]
    return result


def _listings(store: CatalogStore) -> tuple[bool, bool]:
    """Return whether the published record and the rerun record are listed."""
    return (
        store.dataset_queries.load(PUBLISHED_ID).stac_listed,
        store.dataset_queries.load(RERUN_PRODUCT_ID).stac_listed,
    )


@pytest.mark.parametrize(
    ("review", "message", "state"),
    [
        (None, "no quality review", "awaiting_review"),
        ({"status": "error"}, "did not finish", "held_review_error"),
        (FLAGGED, "accept_flagged", "held_flagged_review"),
    ],
)
def test_promote_refuses_a_missing_failed_or_flagged_review(
    tmp_path: Path, review: Any, message: str, state: str
) -> None:
    """Without a finished clean review, or our acceptance of its flags, nothing changes."""
    manifest, store = completed_rerun(tmp_path)
    with pytest.raises(rerun_promotion.RerunPromotionError, match=message) as refused:
        _promote(tmp_path, manifest, store, review=review)
    assert refused.value.state == state
    assert _listings(store) == (True, False)


def test_promote_refuses_a_rerun_that_is_not_completed(tmp_path: Path) -> None:
    """A rerun still in the batch has no reviewed product to list."""
    manifest = write_manifest(tmp_path)
    add_rerun(tmp_path, manifest)
    with pytest.raises(ValueError, match="completed rerun"):
        rerun_promotion.promote_manifest_entry(
            approval_manifest_path=manifest,
            report_root=tmp_path,
            dataset_id=RERUN_ID,
            reason="early",
            store=CatalogStore.from_path(tmp_path / "catalog"),
            record_by=None,
        )


def test_promote_lists_the_rerun_and_retires_the_published_record(tmp_path: Path) -> None:
    """The rerun gets the public item. The old record stays, unlisted and superseded."""
    manifest, store = completed_rerun(tmp_path)
    dry = _promote(tmp_path, manifest, store, dry_run=True)
    assert dry["retired"] == [PUBLISHED_ID]
    assert store.dataset_queries.load(RERUN_PRODUCT_ID).stac_listed is False
    before = manifest.read_text()

    result = _promote(tmp_path, manifest, store, review=FLAGGED, accept_flagged=True)

    assert manifest.read_text() == before
    assert result["review"]["accepted_flagged"] is True
    assert result["archived"] == [PUBLISHED_ID]
    rerun = store.dataset_queries.load(RERUN_PRODUCT_ID)
    published = store.dataset_queries.load(PUBLISHED_ID)
    assert (rerun.stac_listed, rerun.data["supersedes"]) == (True, [PUBLISHED_ID])
    assert (published.stac_listed, published.data["superseded_by"]) == (
        False,
        RERUN_PRODUCT_ID,
    )
    assert published.data["superseded_at"] == AT
    assert published.data["storage_uri"] == f"s3://ihv-cenic/{SET}/odm_orthophoto.cog.tif"
    assert stac_item_path(tmp_path, RERUN_PRODUCT_ID).exists()
    assert not stac_item_path(tmp_path, PUBLISHED_ID).exists()
    archived = json.loads(stac_item_path(tmp_path, PUBLISHED_ID, ARCHIVE).read_text())
    assert archived["collection"] == ARCHIVE
    assert archived["properties"]["superseded_by"] == RERUN_PRODUCT_ID
    assert archived["properties"]["superseded_at"] == AT
    collection = tmp_path / f"catalog/catalog/stac/collections/{ARCHIVE}.json"
    assert json.loads(collection.read_text())["id"] == ARCHIVE
    old_item = [
        (row["action"], row["previous_state"])
        for row in catalog_audit(tmp_path)
        if row["record_type"] == "stac_item" and row["record_id"] == PUBLISHED_ID
    ]
    assert [action for action, _ in old_item[-2:]] == [
        "stac_item_archived",
        "stac_item_deleted",
    ]
    assert old_item[-1][1]["collection"] == "ihv-derived-rasters"
    audits = sorted((tmp_path / "direct-odm-batch" / "rerun-audits").glob("*promote.json"))
    assert json.loads(audits[0].read_text())["operation"] == "direct_odm_rerun_promoted"


def _fail_archive(monkeypatch: pytest.MonkeyPatch, store: CatalogStore) -> None:
    """Make each archive copy of the store fail its read back."""

    def fail(*_args: Any) -> bool:
        raise RuntimeError("the archive copy does not read back")

    monkeypatch.setattr(type(store.stac), "archive_item", fail)


def test_a_failed_archive_copy_leaves_every_listing_and_the_old_item(
    tmp_path: Path, monkeypatch
) -> None:
    """Promote stops before it lists the rerun when the old item does not archive."""
    manifest, store = completed_rerun(tmp_path)
    old_item = stac_item_path(tmp_path, PUBLISHED_ID).read_text()
    _fail_archive(monkeypatch, store)
    with pytest.raises(RuntimeError, match="does not read back"):
        _promote(tmp_path, manifest, store)

    published = store.dataset_queries.load(PUBLISHED_ID)
    assert (published.stac_listed, "superseded_by" in published.data) == (True, False)
    assert store.dataset_queries.load(RERUN_PRODUCT_ID).stac_listed is False
    assert stac_item_path(tmp_path, PUBLISHED_ID).read_text() == old_item
    assert not stac_item_path(tmp_path, RERUN_PRODUCT_ID).exists()
    assert not list((tmp_path / "direct-odm-batch" / "rerun-audits").glob("*promote.json"))


def test_a_live_item_with_no_archive_copy_is_not_removed(tmp_path: Path) -> None:
    """Unlisting without an archive copy keeps the live item."""
    _, store = completed_rerun(tmp_path)
    with pytest.raises(RuntimeError, match="archive the STAC item before its removal"):
        store.stac.remove_item(PUBLISHED_ID, "ihv-derived-rasters")
    assert stac_item_path(tmp_path, PUBLISHED_ID).exists()


def _tick(
    tmp_path: Path,
    manifest: dict[str, Any],
    store: CatalogStore,
    review: Any = CLEAN,
    *,
    enabled: bool = True,
    cog_answers: bool = True,
) -> list[dict[str, str]]:
    """Run the auto-promotion step of one batch tick on a loaded manifest."""

    def reader(_cog: str) -> Any:
        if isinstance(review, Exception):
            raise review
        return review

    return rerun_promotion.advance_auto_promotions(
        manifest,
        report_root=tmp_path,
        open_store=lambda: store,
        enabled=enabled,
        public_asset_probe=lambda _uri: cog_answers,
        review_reader=reader,
        now=AT,
    )


def test_the_tick_promotes_a_clean_completed_rerun_and_records_it(tmp_path: Path) -> None:
    """A clean review lists the rerun, and the entry keeps the promotion evidence."""
    path, store = completed_rerun(tmp_path, auto_promote=True)
    manifest = json.loads(path.read_text())

    assert _tick(tmp_path, manifest, store) == [
        {"dataset_id": RERUN_ID, "promotion": "promoted"}
    ]

    entry = {item["dataset_id"]: item for item in manifest["candidates"]}[RERUN_ID]
    evidence = entry["promotion_evidence"]
    assert (evidence["by"], evidence["archived"]) == (
        "map_direct_odm_batch_job",
        [PUBLISHED_ID],
    )
    assert (evidence["review_status"], evidence["at"]) == ("clean", AT)
    assert Path(evidence["audit"]).exists()
    assert _listings(store) == (False, True)
    assert _tick(tmp_path, manifest, store) == []


@pytest.mark.parametrize(
    ("review", "cog_answers", "state"),
    [
        (FLAGGED, True, "held_flagged_review"),
        ({"status": "error"}, True, "held_review_error"),
        (None, True, "awaiting_review"),
        (OSError("the bucket did not answer"), True, "awaiting_review"),
        (CLEAN, False, "awaiting_public_cog"),
    ],
)
def test_the_tick_holds_or_waits_without_a_listing_change(
    tmp_path: Path, review: Any, cog_answers: bool, state: str
) -> None:
    """A flagged or failed review holds the entry, and a missing review or COG waits."""
    path, store = completed_rerun(tmp_path, auto_promote=True)
    manifest = json.loads(path.read_text())

    result = _tick(tmp_path, manifest, store, review, cog_answers=cog_answers)

    assert result == [{"dataset_id": RERUN_ID, "promotion": state}]
    entry = {item["dataset_id"]: item for item in manifest["candidates"]}[RERUN_ID]
    assert entry["promotion_evidence"]["at"] == AT
    assert _listings(store) == (True, False)
    again = _tick(tmp_path, manifest, store)
    if state in rerun_promotion.WAITING:
        assert again == [{"dataset_id": RERUN_ID, "promotion": "promoted"}]
        assert _listings(store) == (False, True)
    else:
        assert again == []
        assert _listings(store) == (True, False)


def test_a_failed_promotion_stays_on_its_entry(tmp_path: Path, monkeypatch) -> None:
    """An archive copy that fails marks the entry failed, and later ticks leave it."""
    path, store = completed_rerun(tmp_path, auto_promote=True)
    manifest = json.loads(path.read_text())
    _fail_archive(monkeypatch, store)

    assert _tick(tmp_path, manifest, store) == [
        {"dataset_id": RERUN_ID, "promotion": "failed"}
    ]
    entry = {item["dataset_id"]: item for item in manifest["candidates"]}[RERUN_ID]
    assert entry["promotion_evidence"]["reason"].startswith("RuntimeError: ")
    assert _tick(tmp_path, manifest, store) == []
    assert _listings(store) == (True, False)


def test_the_tick_changes_nothing_while_the_setting_is_off(tmp_path: Path) -> None:
    """With the setting off, the tick reports the due entry and opens no catalog."""
    path, _ = completed_rerun(tmp_path, auto_promote=True)
    manifest = json.loads(path.read_text())
    before = json.dumps(manifest, sort_keys=True)

    def no_store() -> Any:
        raise AssertionError("the tick opened the catalog")

    result = rerun_promotion.advance_auto_promotions(
        manifest, report_root=tmp_path, open_store=no_store, enabled=False
    )

    assert result == [{"dataset_id": RERUN_ID, "promotion": "auto_promote_disabled"}]
    assert json.dumps(manifest, sort_keys=True) == before


def test_the_tick_leaves_a_rerun_without_auto_promote(tmp_path: Path) -> None:
    """A rerun with no ``auto_promote`` waits for a manual promotion."""
    path, store = completed_rerun(tmp_path)
    manifest = json.loads(path.read_text())
    before = json.dumps(manifest, sort_keys=True)
    assert _tick(tmp_path, manifest, store) == []
    assert json.dumps(manifest, sort_keys=True) == before
    assert _listings(store) == (True, False)


def test_the_promote_job_path_records_the_promotion_on_the_entry(tmp_path: Path) -> None:
    """A held flagged rerun is promoted only with ``accept_flagged``, then recorded."""
    path, store = completed_rerun(tmp_path, auto_promote=True)
    entries = manifest_entries(path)
    entries[RERUN_ID]["promotion"] = "held_flagged_review"
    path.write_text(json.dumps({"candidates": list(entries.values())}))
    before = path.read_text()
    arguments: dict[str, Any] = {
        "approval_manifest_path": path,
        "report_root": tmp_path,
        "dataset_id": RERUN_ID,
        "reason": "we reviewed the flagged hole",
        "store": store,
        "public_asset_probe": lambda _uri: True,
        "review_reader": lambda _cog: FLAGGED,
        "promoted_at": AT,
        "record_by": "map_direct_odm_promote_job",
    }
    with pytest.raises(rerun_promotion.RerunPromotionError, match="flagged"):
        rerun_promotion.promote_manifest_entry(**arguments)
    assert path.read_text() == before

    result = rerun_promotion.promote_manifest_entry(**arguments, accept_flagged=True)

    entry = manifest_entries(path)[RERUN_ID]
    assert result["review"]["accepted_flagged"] is True
    assert entry["promotion"] == "promoted"
    assert entry["promotion_evidence"]["by"] == "map_direct_odm_promote_job"
    assert entry["promotion_evidence"]["review_status"] == "flagged"
    assert _listings(store) == (False, True)
    with pytest.raises(rerun_promotion.RerunPromotionError, match="already promoted"):
        rerun_promotion.promote_manifest_entry(**arguments, accept_flagged=True)


@pytest.mark.parametrize("setting", ["true", None])
def test_the_batch_tick_promotes_only_while_the_setting_is_on(
    tmp_path: Path, monkeypatch, setting: str | None
) -> None:
    """The real tick reads the setting, promotes, and writes the promotion to the manifest."""
    path, store = completed_rerun(tmp_path, auto_promote=True)
    report = tmp_path / "sorted-media-metadata-report.json"
    report.write_text(json.dumps(_metadata_report()))
    if setting is None:
        monkeypatch.delenv(rerun_promotion.AUTO_PROMOTE_ENV, raising=False)
    else:
        monkeypatch.setenv(rerun_promotion.AUTO_PROMOTE_ENV, setting)
    monkeypatch.setattr(rerun_promotion, "public_asset_is_available", lambda _uri: True)
    monkeypatch.setattr(rerun_promotion, "read_review", lambda _cog: CLEAN)

    result = advance_direct_odm_batch(
        metadata_report_path=report,
        approval_manifest_path=path,
        report_root=tmp_path,
        approved_by="operator",
        create_approval=False,
        submit=False,
        store_kind="local",
        store_root=tmp_path / "catalog",
        batch_api=BatchApiDouble(),
    )

    entry = manifest_entries(path)[RERUN_ID]
    if setting is None:
        expected = "auto_promote_disabled"
        assert "promotion" not in entry
        assert _listings(store) == (True, False)
    else:
        expected = "promoted"
        assert entry["promotion"] == "promoted"
        assert _listings(store) == (False, True)
    assert result["promotions"] == [{"dataset_id": RERUN_ID, "promotion": expected}]
