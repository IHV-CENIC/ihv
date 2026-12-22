"""Tests for sorted-media dataset metadata, classification, and registration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ingestion.intake.classifier import classify_sorted_media_set
from ingestion.catalog.dataset_contracts import validate_dataset_record
from ingestion.workflows import pipeline as ingestion_pipeline
from ingestion.contracts.sorted_media_scan_contracts import SortedMediaSet
from ingestion.storage.sorted_paths import dataset_metadata_from_sorted_set
from ingestion.sorting.sorted_media_registration import register_sorted_media_scan
from ingestion.workflows.pipeline import register_dataset
from ingestion.catalog.local.store import CatalogStore


def test_dataset_metadata_from_sorted_set_builds_valid_record_shape() -> None:
    """Convert parsed sorted-prefix fields into a dataset metadata record."""
    media_set = SortedMediaSet(
        bucket="ihv-cenic",
        set_prefix="IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_202510031127_003",
        relative_set_path="CREEK/2025-10-03/m3m/DJI_202510031127_003",
        object_count=3,
        total_size=60,
        latest_modified="2026-02-27T20:09:52+00:00",
        sample_keys=("IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_202510031127_003/file1.JPG",),
    )

    metadata = dataset_metadata_from_sorted_set(
        media_set,
        asset_class="drone_rgb_image",
        modality="rgb",
    )

    assert validate_dataset_record(metadata).dataset_id == (
        "drone-rgb-image-2025-10-03-creek-m3m-dji-202510031127-003"
    )
    assert metadata["block_id"] == "CREEK"
    assert metadata["capture_start"] == "2025-10-03T00:00:00Z"
    assert metadata["capture_end"] == "2025-10-03T23:59:59Z"
    assert metadata["processing_state"] == "sorted"
    assert metadata["storage_uri"] == (
        "s3://ihv-cenic/IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_202510031127_003/"
    )


def test_pipeline_does_not_reexport_sorted_media_registration() -> None:
    """Keep sorted scan registration on its dedicated owner module."""

    assert not hasattr(ingestion_pipeline, "register_sorted_media_scan")


def test_dataset_metadata_from_sorted_set_flags_missing_date() -> None:
    """Review-queue metadata is emitted when a sorted path lacks a capture date."""
    media_set = SortedMediaSet(
        bucket="ihv-cenic",
        set_prefix=("IHV/SORTED/BLOCKS/OFFICE/DJI_202512171652_016 office circling"),
        relative_set_path="OFFICE/DJI_202512171652_016 office circling",
        object_count=1,
        total_size=30,
        latest_modified="2026-03-23T19:14:33+00:00",
        sample_keys=("IHV/SORTED/BLOCKS/OFFICE/file.MP4",),
    )

    metadata = dataset_metadata_from_sorted_set(
        media_set,
        asset_class="drone_rgb_video",
        modality="video",
    )

    assert validate_dataset_record(metadata).processing_state == "needs_review"
    assert metadata["capture_start"] == "2026-03-23T00:00:00Z"
    assert "missing YYYY-MM-DD capture date" in metadata["review_notes"]


def test_dataset_metadata_normalizes_device_labelled_iphone_source() -> None:
    """Device-labelled iPhone folders use the stable catalog source token."""
    media_set = SortedMediaSet(
        bucket="ihv-cenic",
        set_prefix="IHV/SORTED/BLOCKS/H4/2026-07-12/iPhone16/Time-Lapse",
        relative_set_path="H4/2026-07-12/iPhone16/Time-Lapse",
        object_count=1,
        total_size=100,
        latest_modified="2026-07-12T20:00:00+00:00",
        sample_keys=("IHV/SORTED/BLOCKS/H4/2026-07-12/iPhone16/Time-Lapse/IMG_1475.MOV",),
    )

    metadata = dataset_metadata_from_sorted_set(
        media_set,
        asset_class="drone_rgb_video",
        modality="timelapse",
    )

    assert metadata["source"] == "iphone"


@pytest.mark.parametrize(
    ("sample_keys", "source_path", "asset_class", "modality"),
    [
        (
            ("IHV/SORTED/BLOCKS/H4/2025-08-26/i360/VID_001.insv",),
            "H4/2025-08-26/i360/VID_001",
            "i360_row_video",
            "i360",
        ),
        (
            ("IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/DJI_001_MS_NIR.TIF",),
            "CREEK/2025-10-03/m3m/DJI_001",
            "drone_multispectral",
            "multispectral",
        ),
        (
            ("IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/file.MP4",),
            "CREEK/2025-10-03/m3m/DJI_001",
            "drone_rgb_video",
            "video",
        ),
        (
            ("IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/file.JPG",),
            "CREEK/2025-10-03/m3m/DJI_001",
            "drone_rgb_image",
            "rgb",
        ),
        (
            ("IHV/SORTED/BLOCKS/H4/2026-07-12/iPhone16/Time-Lapse/IMG_1475.MOV",),
            "H4/2026-07-12/iPhone16/Time-Lapse",
            "drone_rgb_video",
            "timelapse",
        ),
        (
            ("IHV/SORTED/BLOCKS/H4/2026-07-12/iPhone16/IMG_1476.HEIC",),
            "H4/2026-07-12/iPhone16",
            "drone_rgb_image",
            "rgb",
        ),
        (
            (
                "IHV/SORTED/BLOCKS/H4/2026-08-06/a7cr/DSC00147.ARW",
                "IHV/SORTED/BLOCKS/H4/2026-08-06/a7cr/DSC00147.HIF",
            ),
            "H4/2026-08-06/a7cr/DSC00147",
            "drone_rgb_image",
            "rgb",
        ),
        (
            ("IHV/SORTED/BLOCKS/Cd/2025-12-13/Cd.ply",),
            "Cd/2025-12-13",
            "derived_3d_asset",
            "3d",
        ),
        (
            ("IHV/SORTED/BLOCKS/Cd/2025-12-17/m3m/sparse/0/cameras.bin",),
            "Cd/2025-12-17/m3m/sparse/0",
            "derived_3d_asset",
            "3d",
        ),
    ],
)
def test_classify_sorted_media_set(
    sample_keys: tuple[str, ...],
    source_path: str,
    asset_class: str,
    modality: str,
) -> None:
    """Classify sorted-media sets from path fields and sampled object names."""
    media_set = SortedMediaSet(
        bucket="ihv-cenic",
        set_prefix=f"IHV/SORTED/BLOCKS/{source_path}",
        relative_set_path=source_path,
        object_count=len(sample_keys),
        total_size=1,
        latest_modified="2026-02-27T20:09:52+00:00",
        sample_keys=sample_keys,
    )

    classification = classify_sorted_media_set(media_set)

    assert classification.asset_class == asset_class
    assert classification.modality == modality


def test_classify_sorted_media_set_flags_unknown_cases() -> None:
    """Unknown sampled files stay valid but are marked for review."""
    media_set = SortedMediaSet(
        bucket="ihv-cenic",
        set_prefix="IHV/SORTED/BLOCKS/OFFICE/unknown",
        relative_set_path="OFFICE/unknown",
        object_count=1,
        total_size=1,
        latest_modified="2026-02-27T20:09:52+00:00",
        sample_keys=("IHV/SORTED/BLOCKS/OFFICE/unknown/README.txt",),
    )

    classification = classify_sorted_media_set(media_set)

    assert classification.confidence == "needs_review"
    assert classification.asset_class == "drone_rgb_image"
    assert "could not classify" in classification.reasons[-1]


def test_register_sorted_media_scan_batches_discovered_sets(tmp_path: Path) -> None:
    """Batch ingestion scans, classifies, parses, and registers sorted S3 groups."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        """Return one normal sorted set plus one review-needed object group."""
        return [
            {
                "Key": (
                    "IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/"
                    "DJI_202510031127_003/DJI_20251003120455_0383_D.JPG"
                ),
                "Size": 20,
                "LastModified": "2026-02-27T20:09:52+00:00",
                "ETag": '"etag-1"',
            },
            {
                "Key": "IHV/SORTED/BLOCKS/OFFICE/unknown/README.txt",
                "Size": 10,
                "LastModified": "2026-03-23T19:14:33+00:00",
                "ETag": '"etag-2"',
            },
        ]

    summary = register_sorted_media_scan(
        CatalogStore.from_path(tmp_path),
        endpoint_url="https://s3-west.nrp-nautilus.io",
        object_lister=fake_lister,
    )

    assert summary["source"]["object_count"] == 2
    assert summary["registered_count"] == 2
    assert summary["review_needed_count"] == 1
    review_record = json.loads(
        (
            tmp_path
            / "catalog"
            / "datasets"
            / f"{summary['review_needed_dataset_ids'][0]}.json"
        ).read_text(encoding="utf-8")
    )
    assert review_record["review_notes"].count("missing YYYY-MM-DD capture date") == 1
    assert (
        tmp_path
        / "catalog"
        / "datasets"
        / "drone-rgb-image-2025-10-03-creek-m3m-dji-202510031127-003.json"
    ).exists()
    assert (
        (tmp_path / "review_queue" / summary["review_needed_dataset_ids"][0])
        .with_suffix(".json")
        .exists()
    )


def test_register_sorted_media_scan_skips_duplicate_source_paths(tmp_path: Path) -> None:
    """Repeated sorted scans should skip already registered source paths."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {
                "Key": (
                    "IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/"
                    "DJI_202510031127_003/DJI_20251003120455_0383_D.JPG"
                ),
                "Size": 20,
                "LastModified": "2026-02-27T20:09:52+00:00",
                "ETag": '"etag-1"',
            }
        ]

    store = CatalogStore.from_path(tmp_path)
    first = register_sorted_media_scan(store, object_lister=fake_lister)
    second = register_sorted_media_scan(store, object_lister=fake_lister)

    assert first["registered_count"] == 1
    assert second["registered_count"] == 0
    assert second["duplicate_skipped_count"] == 1
    assert second["duplicate_skipped_dataset_ids"] == first["registered_dataset_ids"]
    event_log = (tmp_path / "logs" / "ingestion_events.jsonl").read_text(encoding="utf-8")
    assert "dataset_duplicate_skipped" in event_log


def test_register_sorted_media_scan_skips_a_current_folder_of_a_relocated_record(
    tmp_path: Path,
) -> None:
    """A block piece of a split capture belongs to the capture record, not a new record."""
    folder = "IHV/SORTED/BLOCKS/Cc/2026-06-29/m3m/DJI_202606291149_001/"

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {
                "Key": folder + "DJI_20260629115201_0002_D.JPG",
                "Size": 20,
                "LastModified": "2026-12-22T19:00:00+00:00",
                "ETag": '"etag-1"',
            }
        ]

    store = CatalogStore.from_path(tmp_path)
    original = "s3://ihv-cenic/IHV_UPLOAD/_unsorted/M3M/DJI_202606291149_001/"
    pieces = [
        "s3://ihv-cenic/IHV/SORTED/BLOCKS/Cb/2026-06-29/m3m/DJI_202606291149_001/",
        "s3://ihv-cenic/" + folder,
    ]
    register_dataset(
        {
            "dataset_id": "drone-multispectral-20260629-dji-202606291149-001",
            "asset_class": "drone_multispectral",
            "modality": "multispectral_image",
            "source": "m3m",
            "capture_start": "2026-06-29T18:49:00Z",
            "capture_end": "2026-06-29T19:10:00Z",
            "processing_state": "registered",
            "storage_uri": pieces[0],
            "relocation": {"original_folders": [original], "current_folders": pieces},
        },
        store,
    )

    summary = register_sorted_media_scan(store, object_lister=fake_lister)

    assert summary["registered_count"] == 0
    assert summary["duplicate_skipped_dataset_ids"] == [
        "drone-multispectral-20260629-dji-202606291149-001"
    ]
