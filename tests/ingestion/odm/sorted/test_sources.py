"""Protect physical-source identity, grouped inputs, and cached catalog reuse."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from ingestion.workflows.pipeline import register_dataset
from ingestion.odm.sorted.planning import build_sorted_odm_pipeline_report
from ingestion.odm.sorted.registration import register_published_sorted_odm_products
from ingestion.catalog.local.store import CatalogStore

from tests.support.sorted_odm_pipeline_test_support import (
    _metadata_report,
)


def _grouped_registration_report() -> dict[str, Any]:
    """Build a grouped report that retains both physical input prefixes."""
    metadata = _metadata_report()
    source = metadata["set_validation"]["sets"][0]
    source["set_prefix"] = "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/group-001"
    source["source_inputs"] = [
        {
            "dataset_id": "old-source-one",
            "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002",
            "source": "DJI_202601081557_002",
        },
        {
            "dataset_id": "old-source-two",
            "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081620_003",
            "source": "DJI_202601081620_003",
        },
    ]
    return build_sorted_odm_pipeline_report(
        metadata, selected_set_id=source["relative_set_path"]
    )


def _register_physical_test_source(
    store: CatalogStore, dataset_id: str, set_prefix: str
) -> None:
    """Register one physical source with its exact catalog URI and capture identity."""
    register_dataset(
        {
            "dataset_id": dataset_id,
            "asset_class": "drone_multispectral",
            "modality": "multispectral",
            "source": "m3m",
            "capture_start": "2026-01-08T00:00:00Z",
            "capture_end": "2026-01-08T23:59:59Z",
            "processing_state": "registered",
            "bbox": [-122.899, 38.454, -122.897, 38.456],
            "geometry": {"type": "Point", "coordinates": [-122.898, 38.455]},
            "storage_uri": f"s3://ihv-cenic/{set_prefix}/",
        },
        store,
    )


def test_group_registration_requires_physical_sources_without_creating_group_alias(
    tmp_path,
) -> None:
    """Require physical sources before registration and avoid creating a group alias."""
    report = _grouped_registration_report()
    store = CatalogStore.from_path(tmp_path / "catalog")
    group_id = report["sets"][0]["set_id"]

    with pytest.raises(ValueError, match="source prefix has 0 catalog records"):
        register_published_sorted_odm_products(
            report,
            store,
            public_asset_probe=lambda _uri: True,
            public_spatial_metadata_resolver=lambda _uri: None,
        )

    assert store.dataset_queries.list() == []
    assert group_id not in [row.dataset_id for row in store.dataset_queries.list()]


def test_group_registration_reuses_exact_physical_sources_and_corrects_alias_ids(
    tmp_path,
) -> None:
    """Reuse exact physical sources and replace incorrect alias IDs in product provenance."""
    report = _grouped_registration_report()
    store = CatalogStore.from_path(tmp_path / "catalog")
    inputs = report["orthomosaic_products"][0]["source_metadata"]["source_inputs"]
    _register_physical_test_source(store, "canonical-one", inputs[0]["set_prefix"])
    _register_physical_test_source(store, "canonical-two", inputs[1]["set_prefix"])

    result = register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: None,
    )

    assert result["source_registration"]["registered_dataset_ids"] == []
    assert result["source_registration"]["skipped_sets"][0]["reason"] == "virtual_group_source"
    assert result["registered_orthomosaic_dataset_ids"] == [
        report["orthomosaic_products"][0]["dataset_id"]
    ]
    derived = store.dataset_queries.load(result["registered_orthomosaic_dataset_ids"][0])
    assert derived.data["derived_from"] == ["canonical-one", "canonical-two"]
    assert [row["dataset_id"] for row in derived.data["source_metadata"]["source_inputs"]] == [
        "canonical-one",
        "canonical-two",
    ]
    assert report["sets"][0]["set_id"] not in [
        row.dataset_id for row in store.dataset_queries.list()
    ]


def test_group_registration_finds_a_relocated_source_by_its_original_folder(tmp_path) -> None:
    """A map made from the first-seen folder binds to the source record after a move."""
    report = _grouped_registration_report()
    store = CatalogStore.from_path(tmp_path / "catalog")
    inputs = report["orthomosaic_products"][0]["source_metadata"]["source_inputs"]
    moved = "IHV/SORTED/UGCS/Big-1/2026-01-08/m3m/DJI_202601081557_002"
    _register_physical_test_source(store, "canonical-one", moved)
    record = store.dataset_queries.load("canonical-one").to_dict()
    record["relocation"] = {
        "original_folders": [f"s3://ihv-cenic/{inputs[0]['set_prefix']}/"],
        "current_folders": [f"s3://ihv-cenic/{moved}/"],
    }
    register_dataset(record, store)
    _register_physical_test_source(store, "canonical-two", inputs[1]["set_prefix"])

    result = register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: None,
    )

    derived = store.dataset_queries.load(result["registered_orthomosaic_dataset_ids"][0])
    assert derived.data["derived_from"] == ["canonical-one", "canonical-two"]
    first, second = derived.data["source_metadata"]["source_inputs"]
    assert first["set_prefix"].rstrip("/") == moved
    assert first["relocation"] == dict(
        original_folders=[inputs[0]["set_prefix"]],
        current_folders=[first["set_prefix"]],
    )
    assert "relocation" not in second


def test_group_registration_rejects_duplicate_records_at_one_physical_prefix(
    tmp_path,
) -> None:
    """Reject ambiguous catalog records at one physical source prefix."""
    report = _grouped_registration_report()
    store = CatalogStore.from_path(tmp_path / "catalog")
    inputs = report["orthomosaic_products"][0]["source_metadata"]["source_inputs"]
    _register_physical_test_source(store, "canonical-one", inputs[0]["set_prefix"])
    _register_physical_test_source(store, "duplicate-one", inputs[0]["set_prefix"])
    _register_physical_test_source(store, "canonical-two", inputs[1]["set_prefix"])

    with pytest.raises(ValueError, match="source prefix has 2 catalog records"):
        register_published_sorted_odm_products(
            report,
            store,
            public_asset_probe=lambda _uri: True,
            public_spatial_metadata_resolver=lambda _uri: None,
        )

    assert report["sets"][0]["set_id"] not in [
        row.dataset_id for row in store.dataset_queries.list()
    ]


def test_group_registration_rejects_repeated_physical_input(tmp_path) -> None:
    """Reject repeated physical inputs before registering a grouped product."""
    report = _grouped_registration_report()
    store = CatalogStore.from_path(tmp_path / "catalog")
    inputs = report["orthomosaic_products"][0]["source_metadata"]["source_inputs"]
    inputs[1]["set_prefix"] = inputs[0]["set_prefix"]
    _register_physical_test_source(store, "canonical-one", inputs[0]["set_prefix"])

    with pytest.raises(ValueError, match="lineage repeats a physical source"):
        register_published_sorted_odm_products(
            report,
            store,
            public_asset_probe=lambda _uri: True,
            public_spatial_metadata_resolver=lambda _uri: None,
        )


@pytest.mark.parametrize(
    "asset_class,modality",
    [("drone_multispectral", "multispectral"), ("drone_rgb_image", "rgb")],
)
@pytest.mark.parametrize("same_id", [False, True])
@pytest.mark.parametrize("public", [False, True])
def test_cached_physical_source_reuses_catalog_without_rewriting_annotations(
    tmp_path, asset_class, modality, same_id, public
) -> None:
    """Cached routing identities preserve the canonical source and its related records."""

    metadata = _metadata_report()
    row = metadata["set_validation"]["sets"][0]
    row.update(asset_class=asset_class, modality=modality)
    report = build_sorted_odm_pipeline_report(
        metadata, selected_set_id=row["relative_set_path"]
    )
    frozen_report = copy.deepcopy(report)
    logical_id = report["sets"][0]["set_id"]
    canonical_id = logical_id if same_id else "canonical-retained-source"
    store = CatalogStore.from_path(tmp_path / "catalog")
    source = register_dataset(
        {
            "dataset_id": canonical_id,
            "asset_class": asset_class,
            "modality": modality,
            "source": "m3m",
            "capture_start": "2026-01-08T00:00:00Z",
            "capture_end": "2026-01-08T23:59:59Z",
            "processing_state": "registered",
            "storage_uri": "s3://ihv-cenic/" + row["set_prefix"].rstrip("/") + "/",
            "bbox": [-122.899, 38.454, -122.897, 38.456],
            "geometry": {"type": "Point", "coordinates": [-122.898, 38.455]},
            "source_metadata": {
                "owner_note": "retain surveyed-checkpoint hold",
                "review": {"status": "held"},
            },
        },
        store,
    ).to_dict()
    for kind in ["asset", "product"]:
        store.related_record_writes.save(
            canonical_id,
            {
                ("asset_id" if kind == "asset" else "product_name"): "retained-" + kind,
                "dataset_id": canonical_id,
                "note": "unchanged",
            },
            kind=kind,
        )
    related = {
        kind: store.related_record_queries.load(canonical_id, kind=kind)
        for kind in ["asset", "product"]
    }
    stac_before = {p: p.read_bytes() for p in store.layout.stac_items_dir.rglob("*.json")}

    result = register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: public,
        public_spatial_metadata_resolver=lambda _uri: None,
    )

    assert store.dataset_queries.load(canonical_id).to_dict() == source
    assert all(
        store.related_record_queries.load(canonical_id, kind=k) == v
        for k, v in related.items()
    )
    assert all(p.read_bytes() == v for p, v in stac_before.items())
    assert report == frozen_report
    physical = [
        v.dataset_id for v in store.dataset_queries.list() if v.asset_class == asset_class
    ]
    assert physical == [canonical_id]
    assert result["source_registration"]["registered_dataset_ids"] == []
    assert result["source_registration"]["skipped_sets"] == [
        {"set_id": logical_id, "reason": "cataloged_physical_source"}
    ]
    if public:
        product = store.dataset_queries.load(
            report["orthomosaic_products"][0]["dataset_id"]
        ).to_dict()
        assert product["derived_from"] == [canonical_id]
        assert product["source_set_id"] == logical_id
        assert product["source_metadata"]["source_inputs"] == [
            {"dataset_id": canonical_id, "set_prefix": row["set_prefix"].rstrip("/")}
        ]
        assert product["storage_uri"] == report["orthomosaic_products"][0]["storage_uri"]
    else:
        assert result["registered_orthomosaic_dataset_ids"] == []


def test_cached_source_ambiguity_rejects_before_any_catalog_write(tmp_path) -> None:
    """A duplicated physical URI cannot create a logical alias or mutate prior records."""

    metadata = _metadata_report()
    row = metadata["set_validation"]["sets"][0]
    report = build_sorted_odm_pipeline_report(
        metadata, selected_set_id=row["relative_set_path"]
    )
    frozen_report = copy.deepcopy(report)
    store = CatalogStore.from_path(tmp_path / "catalog")
    for source_id in ["canonical-source", "duplicate-source"]:
        _register_physical_test_source(store, source_id, row["set_prefix"])
    before = {p: p.read_bytes() for p in store.root.rglob("*") if p.is_file()}

    with pytest.raises(ValueError, match="source prefix has 2 catalog records"):
        register_published_sorted_odm_products(
            report,
            store,
            public_asset_probe=lambda _uri: True,
            public_spatial_metadata_resolver=lambda _uri: None,
        )

    assert {p: p.read_bytes() for p in store.root.rglob("*") if p.is_file()} == before
    assert report == frozen_report


@pytest.mark.parametrize("other_class", ["drone_rgb_image", "derived_raster"])
def test_cached_source_lookup_keeps_asset_class_in_identity(tmp_path, other_class) -> None:
    """A shared URI from another asset class does not supply a physical source ID."""

    metadata = _metadata_report()
    row = metadata["set_validation"]["sets"][0]
    report = build_sorted_odm_pipeline_report(
        metadata, selected_set_id=row["relative_set_path"]
    )
    store = CatalogStore.from_path(tmp_path / "catalog")
    _register_physical_test_source(store, "other-class", row["set_prefix"])
    other = store.dataset_queries.load("other-class").to_dict()
    other["asset_class"] = other_class
    register_dataset(other, store)
    frozen = store.dataset_queries.load("other-class").to_dict()

    result = register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: None,
    )

    assert store.dataset_queries.load("other-class").to_dict() == frozen
    logical_id = report["sets"][0]["set_id"]
    assert result["source_registration"]["registered_dataset_ids"] == [logical_id]
    product = store.dataset_queries.load(report["orthomosaic_products"][0]["dataset_id"])
    assert product.data["derived_from"] == [logical_id]


def test_cached_source_ambiguity_blocks_an_earlier_new_source_write(tmp_path) -> None:
    """Every cached physical source is checked before the first registration write."""

    metadata = _metadata_report()
    row = metadata["set_validation"]["sets"][0]
    report = build_sorted_odm_pipeline_report(
        metadata, selected_set_id=row["relative_set_path"]
    )
    new = copy.deepcopy(report["sets"][0])
    new.update(set_id="new-source", dataset_id="new-source")
    new["sorting_candidate"].update(
        destination_prefix="IHV/SORTED/new-source/",
        destination_uri="s3://ihv-cenic/IHV/SORTED/new-source/",
    )
    report["sets"].insert(0, new)
    store = CatalogStore.from_path(tmp_path / "catalog")
    for source_id in ["canonical-source", "duplicate-source"]:
        _register_physical_test_source(store, source_id, row["set_prefix"])
    before = {p: p.read_bytes() for p in store.root.rglob("*") if p.is_file()}

    with pytest.raises(ValueError, match="source prefix has 2 catalog records"):
        register_published_sorted_odm_products(
            report,
            store,
            public_asset_probe=lambda _uri: True,
            public_spatial_metadata_resolver=lambda _uri: None,
        )

    assert {p: p.read_bytes() for p in store.root.rglob("*") if p.is_file()} == before
