"""Verify persisted dataset transitions, STAC snapshots, and publication audit order."""

import json
from pathlib import Path

import pytest

from ingestion.workflows import pipeline
from ingestion.catalog.local.store import CatalogStore


FIXTURE = Path("map/fixtures/datasets/drone_rgb_p_20260318.json")


def _audit_events(root: Path) -> list[dict]:
    """Read the real local catalog audit in write order."""
    return [
        json.loads(line)
        for line in (root / "logs/catalog_audit.jsonl").read_text().splitlines()
    ]


def test_process_then_publish_preserves_timestamps_snapshots_and_previous_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Persist both transitions and audit publication only after its STAC update."""
    store = CatalogStore.from_path(tmp_path)
    original = pipeline.register_dataset(pipeline.load_metadata(FIXTURE), store)
    timestamps = iter(["2026-09-07T10:00:00Z", "2026-09-07T10:01:00Z", "2026-09-07T10:02:00Z"])
    monkeypatch.setattr(pipeline, "utc_now_iso", lambda **kwargs: next(timestamps))
    product = pipeline.process_dataset(
        store,
        original.dataset_id,
        product_name="orthomosaic",
        asset_uri="s3://products/map.tif",
    )
    derived = store.dataset_queries.load(original.dataset_id)
    assert product["created_at"] == "2026-09-07T10:00:00Z"
    assert store.related_record_queries.load(original.dataset_id, kind="product") == [product]
    assert derived.processing_state == "derived"
    assert (
        derived.data["updated_at"] == derived.data["processed_date"] == "2026-09-07T10:01:00Z"
    )
    item_path = (
        tmp_path
        / "catalog/stac/items"
        / derived.data["stac_collection_id"]
        / f"{original.dataset_id}.json"
    )
    item = json.loads(item_path.read_text())
    assert item["properties"]["ihv:processing_state"] == "derived"
    assert item["properties"]["ihv:processed_date"] == derived.data["processed_date"]
    assert any(asset["href"] == product["asset_uri"] for asset in item["assets"].values())

    published = pipeline.publish_dataset(store, original.dataset_id)
    assert store.dataset_queries.load(original.dataset_id) == published
    assert published.processing_state == "published"
    assert (
        published.data["updated_at"]
        == published.data["processed_date"]
        == "2026-09-07T10:02:00Z"
    )
    item = json.loads(item_path.read_text())
    assert item["properties"]["ihv:processing_state"] == "published"
    assert item["properties"]["ihv:processed_date"] == published.data["processed_date"]
    assert original.processing_state == "registered"
    assert derived.processing_state == "derived"
    events = _audit_events(tmp_path)
    assert events[-2]["action"] == "stac_item_saved"
    assert events[-1]["action"] == "dataset_published"
    assert events[-1]["previous_state"] == derived.to_dict()
    assert events[-1]["new_state"] == published.to_dict()


@pytest.mark.parametrize("operation", ["process", "publish"])
@pytest.mark.parametrize("fail_on", ["dataset", "stac"])
def test_transition_errors_preserve_write_order_without_publication_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str, fail_on: str
) -> None:
    """Propagate failures without rolling back earlier writes or claiming publication."""
    store = CatalogStore.from_path(tmp_path)
    original = pipeline.register_dataset(pipeline.load_metadata(FIXTURE), store)

    def fail(*args, **kwargs):
        raise RuntimeError("write failed")

    if fail_on == "dataset":
        monkeypatch.setattr(type(store.dataset_writes), "update", fail)
    else:
        monkeypatch.setattr(type(store.stac), "save_item", fail)
    with pytest.raises(RuntimeError, match="write failed"):
        if operation == "process":
            pipeline.process_dataset(store, original.dataset_id, product_name="orthomosaic")
        else:
            pipeline.publish_dataset(store, original.dataset_id)
    saved = store.dataset_queries.load(original.dataset_id)
    expected = "derived" if operation == "process" else "published"
    assert saved.processing_state == ("registered" if fail_on == "dataset" else expected)
    products = store.related_record_queries.load(original.dataset_id, kind="product")
    assert len(products) == (1 if operation == "process" else 0)
    assert not any(event["action"] == "dataset_published" for event in _audit_events(tmp_path))


def test_unlisted_dataset_writes_keep_it_out_of_stac(tmp_path: Path) -> None:
    """Skip an unlisted dataset's STAC item on each pipeline write and re-registration."""
    store = CatalogStore.from_path(tmp_path)
    metadata = {**pipeline.load_metadata(FIXTURE), "stac_listed": False}
    original = pipeline.register_dataset(metadata, store)
    items = tmp_path / "catalog/stac/items" / original.data["stac_collection_id"]
    item_path = items / f"{original.dataset_id}.json"
    pipeline.process_dataset(store, original.dataset_id, product_name="orthomosaic")
    pipeline.attach_asset(
        store, original.dataset_id, asset_uri="s3://products/map.tif", role="derived"
    )
    pipeline.publish_dataset(store, original.dataset_id)
    again = pipeline.register_dataset(pipeline.load_metadata(FIXTURE), store)
    assert again.stac_listed is False
    assert store.dataset_queries.load(original.dataset_id).stac_listed is False
    assert not item_path.exists()
    assert not any(event["action"] == "stac_item_saved" for event in _audit_events(tmp_path))


def test_listed_dataset_keeps_its_stac_item(tmp_path: Path) -> None:
    """Write the STAC item of a dataset that has no listing flag or an explicit true one."""
    store = CatalogStore.from_path(tmp_path)
    original = pipeline.register_dataset(pipeline.load_metadata(FIXTURE), store)
    assert original.stac_listed is True
    relisted = pipeline.register_dataset(
        {**pipeline.load_metadata(FIXTURE), "stac_listed": True}, store
    )
    item_path = (
        tmp_path
        / "catalog/stac/items"
        / relisted.data["stac_collection_id"]
        / f"{relisted.dataset_id}.json"
    )
    assert relisted.stac_listed is True
    assert item_path.exists()
