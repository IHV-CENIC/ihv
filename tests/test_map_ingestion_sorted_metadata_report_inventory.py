"""Tests for the sorted metadata report's direct S3 inventory owner."""

from __future__ import annotations

from map.ingestion import sorted_metadata_report_inventory
from map.ingestion.metadata_report_options import MetadataReportOptions
from map.ingestion.sorted_metadata_report_inventory import (
    discover_sorted_metadata_set_paths,
    list_sorted_metadata_objects,
    list_sorted_metadata_set_objects,
    sorted_metadata_report_source,
)


def test_inventory_owner_exposes_only_inventory_operations() -> None:
    """The direct inventory owner should not publish imported implementation helpers."""

    for name in (
        "ObjectLister",
        "SortedMediaObject",
        "group_items_by_key",
        "list_s3_objects",
        "parse_s3_uri",
    ):
        assert name not in sorted_metadata_report_inventory.__dict__
    assert set(sorted_metadata_report_inventory.__all__) == {
        "SortedMetadataReportInventoryOptions",
        "discover_sorted_metadata_set_paths",
        "list_sorted_metadata_objects",
        "list_sorted_metadata_set_objects",
        "sorted_metadata_report_source",
    }


def test_inventory_filters_source_objects_and_discovers_sets() -> None:
    """Inventory policy filters derivatives before bounding source media and fan-out paths."""

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
    set_path = "H4/2026-01-08/m3m/DJI_001"
    raw_one = f"{sorted_prefix}/{set_path}/DJI_20260108120000_0001_MS_NIR.TIF"
    raw_two = f"{sorted_prefix}/{set_path}/DJI_20260108120001_0002_MS_NIR.TIF"
    sidecar = f"{sorted_prefix}/{set_path}/DJI_20260108120000_0001_MS_NIR.MRK"
    derivative = f"{sorted_prefix}/{set_path}/derivatives/odm/odm_orthophoto.tif"
    second_set = f"{sorted_prefix}/H5/2026-01-09/i360/Camera01/VID_20260109_120000.insv"

    def fake_lister(
        bucket: str,
        list_prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        assert bucket == "ihv-cenic"
        assert list_prefix == sorted_prefix
        assert endpoint_url == "https://s3-west.nrp-nautilus.io"
        return [
            {"Key": raw_two, "Size": 11, "ETag": '"raw-two"'},
            {"Key": raw_one, "Size": 10, "ETag": '"raw-one"'},
            {"Key": sidecar, "Size": 12, "ETag": '"sidecar"'},
            {"Key": derivative, "Size": 13, "ETag": '"derivative"'},
            {"Key": second_set, "Size": 14, "ETag": '"second-set"'},
            {"Key": f"{sorted_prefix}/.DS_Store", "Size": 1, "ETag": '"ignored"'},
        ]

    config = MetadataReportOptions(
        endpoint_url="https://s3-west.nrp-nautilus.io",
        exclude_derivative_outputs=True,
        max_extractor_media_files=1,
    )
    bucket, source_prefix = sorted_metadata_report_source(config)
    objects = list_sorted_metadata_objects(
        bucket,
        source_prefix,
        config=config,
        object_lister=fake_lister,
        list_prefix=source_prefix,
    )

    assert [item.key for item in objects] == [raw_one, sidecar]
    assert discover_sorted_metadata_set_paths(objects) == [set_path]


def test_inventory_lists_only_the_requested_set_not_nested_children() -> None:
    """Selected-set listing preserves relative paths while excluding child-set objects."""

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
    parent_path = "Cd/2025-12-17/m3m"
    parent_key = f"{sorted_prefix}/{parent_path}/DJI_0001.JPG"
    child_key = f"{sorted_prefix}/{parent_path}/images/DJI_0002.JPG"
    prefixes: list[str] = []

    def fake_lister(
        bucket: str,
        list_prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        prefixes.append(list_prefix)
        return [
            {"Key": parent_key, "Size": 10, "ETag": '"parent"'},
            {"Key": child_key, "Size": 11, "ETag": '"child"'},
        ]

    config = MetadataReportOptions()
    bucket, source_prefix = sorted_metadata_report_source(config)
    relative_path, objects = list_sorted_metadata_set_objects(
        f"/{parent_path}/",
        config=config,
        bucket=bucket,
        sorted_prefix=source_prefix,
        object_lister=fake_lister,
    )

    assert prefixes == [f"{sorted_prefix}/{parent_path}/"]
    assert relative_path == parent_path
    assert [item.key for item in objects] == [parent_key]
