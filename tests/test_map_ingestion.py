"""Tests for the map ingestion scaffold."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from map.ingestion.cli import main as ingestion_main
from map.ingestion.classifier import classify_sorted_media_set
from map.ingestion.contracts import ValidationError, validate_dataset_record
from map.ingestion.dagster_defs import load_definitions
from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report,
)
from map.ingestion.pipeline import (
    load_metadata,
    register_dataset,
    register_sorted_media_scan,
    search_datasets,
)
from map.ingestion.prefixes import dataset_storage_prefix, processed_prefix, sorted_set_prefix
from map.ingestion.s3_scanner import SortedMediaSet, parse_s3_uri, scan_sorted_media
from map.ingestion.sorted_paths import (
    dataset_metadata_from_sorted_set,
    parse_sorted_set_path,
)
from map.ingestion.store import CatalogStore
from map.ingestion.unsorted_intake import (
    UnsortedIntakeOptions,
    build_unsorted_media_intake_report,
    parse_sidecar_gps_points_text,
)

FIXTURES = Path("map/fixtures/datasets")


def test_validate_dataset_record_and_prefixes() -> None:
    """Validate a fixture and derive the expected IHV S3 prefixes."""

    record = validate_dataset_record(load_metadata(FIXTURES / "i360_h4_20260107.json"))

    assert record.dataset_id == "i360-20260107-h4-vid-022"
    assert record.data["processed_date"] == record.data["updated_at"]
    assert dataset_storage_prefix(record) == (
        "IHV/SORTED/H4/2026-01-07/I360/VID_20260107_120100_00_022/"
    )
    assert sorted_set_prefix("P", "2026-03-18", "M3M", "flight-001") == (
        "IHV/SORTED/P/2026-03-18/M3M/flight-001/"
    )
    assert processed_prefix("P", "2026-03-18", "M3M", "ndvi") == (
        "IHV/SORTED/P/2026-03-18/M3M/ndvi/"
    )


def test_all_map_dataset_fixtures_match_contract() -> None:
    """Keep development fixtures aligned with the documented dataset contract."""

    fixture_paths = sorted(FIXTURES.glob("*.json"))

    assert fixture_paths
    for fixture_path in fixture_paths:
        assert validate_dataset_record(load_metadata(fixture_path)).dataset_id


def test_validate_dataset_record_rejects_unknown_asset_class() -> None:
    """Reject metadata that falls outside the declared map data contract."""

    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    payload["asset_class"] = "unknown"

    with pytest.raises(ValidationError, match="asset_class must be one of"):
        validate_dataset_record(payload)


def test_register_dataset_writes_catalog_log_and_review_queue(tmp_path: Path) -> None:
    """Registering a review-needed fixture writes catalog, log, and review records."""

    store = CatalogStore.from_path(tmp_path)
    record = register_dataset(
        load_metadata(FIXTURES / "needs_review_unknown_block.json"),
        store,
    )

    catalog_path = tmp_path / "catalog" / "datasets" / f"{record.dataset_id}.json"
    review_path = tmp_path / "review_queue" / f"{record.dataset_id}.json"

    assert catalog_path.exists()
    assert review_path.exists()
    assert (tmp_path / "logs" / "catalog_audit.jsonl").exists()
    assert (
        tmp_path
        / "catalog"
        / "history"
        / "dataset"
        / "drone-video-20260320-unknown.jsonl"
    ).exists()
    assert (
        tmp_path
        / "catalog"
        / "stac"
        / "items"
        / "ihv-drone-rgb-video"
        / f"{record.dataset_id}.json"
    ).exists()
    assert json.loads(review_path.read_text(encoding="utf-8"))["reasons"] == [
        "processing_state is needs_review",
        "missing block_id for spatial media",
        "missing bbox for spatial media",
        "review_notes present",
    ]
    assert "review_queued" in (tmp_path / "logs" / "ingestion_events.jsonl").read_text(
        encoding="utf-8"
    )
    audit_events = [
        json.loads(line)
        for line in (tmp_path / "logs" / "catalog_audit.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert audit_events[0]["action"] == "dataset_registered"
    assert audit_events[0]["previous_state"] is None
    assert audit_events[0]["record_type"] == "dataset"
    assert audit_events[0]["source"] == "local_catalog_store"


def test_register_dataset_writes_stac_collections_and_item(tmp_path: Path) -> None:
    """Registering a valid fixture creates local STAC collection and item JSON."""

    store = CatalogStore.from_path(tmp_path)
    record = register_dataset(load_metadata(FIXTURES / "i360_h4_20260107.json"), store)

    collection_path = tmp_path / "catalog" / "stac" / "collections" / "ihv-i360-row-video.json"
    item_path = (
        tmp_path
        / "catalog"
        / "stac"
        / "items"
        / "ihv-i360-row-video"
        / "i360-20260107-h4-vid-022.json"
    )
    item = json.loads(item_path.read_text(encoding="utf-8"))

    assert collection_path.exists()
    assert record.data["stac_collection_id"] == "ihv-i360-row-video"
    assert record.data["stac_item_id"] == "i360-20260107-h4-vid-022"
    assert item["type"] == "Feature"
    assert item["collection"] == "ihv-i360-row-video"
    assert item["bbox"] == [-122.906, 38.45, -122.899, 38.456]
    assert item["geometry"]["type"] == "Polygon"
    assert item["properties"]["ihv:block_id"] == "H4"


def test_search_datasets_filters_by_space_time_and_modality(tmp_path: Path) -> None:
    """Local catalog search supports the same core filters planned for stac-fastapi."""

    store = CatalogStore.from_path(tmp_path)
    for fixture_name in (
        "i360_h4_20260107.json",
        "drone_rgb_p_20260318.json",
        "sensor_b_north_202604.json",
    ):
        register_dataset(load_metadata(FIXTURES / fixture_name), store)

    result = search_datasets(
        store,
        {
            "block_id": "P",
            "start_time": "2026-03-18T00:00:00Z",
            "end_time": "2026-03-18T23:59:59Z",
            "modality": "rgb",
            "processing_state": "registered",
        },
    )

    assert result["numberMatched"] == 1
    assert result["features"][0]["id"] == "drone-rgb-20260318-p"
    assert result["query"] == {
        "start_time": "2026-03-18T00:00:00Z",
        "end_time": "2026-03-18T23:59:59Z",
        "block_id": "P",
        "modality": "rgb",
        "processing_state": "registered",
    }


def test_search_datasets_filters_by_bbox(tmp_path: Path) -> None:
    """Bounding-box catalog searches only return records with intersecting extents."""

    store = CatalogStore.from_path(tmp_path)
    register_dataset(load_metadata(FIXTURES / "i360_h4_20260107.json"), store)
    register_dataset(load_metadata(FIXTURES / "drone_rgb_p_20260318.json"), store)

    result = search_datasets(store, {"bbox": [-122.912, 38.439, -122.908, 38.451]})

    assert result["numberMatched"] == 1
    assert result["features"][0]["id"] == "drone-rgb-20260318-p"


def test_cli_register_process_publish_roundtrip(tmp_path: Path) -> None:
    """Exercise the CLI-equivalent register, assets, process, and publish commands."""

    store_root = str(tmp_path)
    fixture = str(FIXTURES / "drone_rgb_p_20260318.json")

    assert ingestion_main(["--store-root", store_root, "register", fixture]) == 0
    assert ingestion_main(
        [
            "--store-root",
            store_root,
            "assets",
            "drone-rgb-20260318-p",
            "s3://ihv-cenic/IHV/SORTED/P/2026-03-18/M3M/raw/",
            "--role",
            "source",
        ]
    ) == 0
    assert ingestion_main(
        ["--store-root", store_root, "process", "drone-rgb-20260318-p", "ndvi"]
    ) == 0
    assert ingestion_main(["--store-root", store_root, "publish", "drone-rgb-20260318-p"]) == 0

    published = json.loads(
        (tmp_path / "catalog" / "datasets" / "drone-rgb-20260318-p.json").read_text(
            encoding="utf-8"
        )
    )
    product = json.loads(
        (tmp_path / "catalog" / "products" / "drone-rgb-20260318-p" / "ndvi.json").read_text(
            encoding="utf-8"
        )
    )

    assert published["processing_state"] == "published"
    assert published["processed_date"] == published["updated_at"]
    assert product["asset_uri"] == "IHV/SORTED/P/2026-03-18/M3M/ndvi/"
    stac_item = json.loads(
        (
            tmp_path
            / "catalog"
            / "stac"
            / "items"
            / "ihv-drone-rgb-imagery"
            / "drone-rgb-20260318-p.json"
        ).read_text(encoding="utf-8")
    )
    assert stac_item["properties"]["ihv:processing_state"] == "published"
    assert stac_item["properties"]["ihv:processed_date"] == published["processed_date"]
    assert stac_item["assets"]["ndvi"]["roles"] == ["derived"]

    history_events = [
        json.loads(line)
        for line in (
            tmp_path
            / "catalog"
            / "history"
            / "dataset"
            / "drone-rgb-20260318-p.jsonl"
        )
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert [event["action"] for event in history_events] == [
        "dataset_registered",
        "dataset_updated",
        "dataset_updated",
        "dataset_published",
    ]
    assert history_events[-1]["previous_state"]["processing_state"] == "derived"
    assert history_events[-1]["new_state"]["processing_state"] == "published"

    stac_history = (
        tmp_path
        / "catalog"
        / "history"
        / "stac_item"
        / "drone-rgb-20260318-p.jsonl"
    )
    assert stac_history.exists()


def test_cli_search_returns_feature_collection(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
) -> None:
    """The CLI can query registered datasets before frontend wiring exists."""

    store_root = str(tmp_path)
    fixture = str(FIXTURES / "sensor_b_north_202604.json")

    assert ingestion_main(["--store-root", store_root, "register", fixture]) == 0
    capsys.readouterr()
    assert ingestion_main(
        [
            "--store-root",
            store_root,
            "search",
            "--block-id",
            "B North",
            "--modality",
            "sensor",
        ]
    ) == 0

    output = json.loads(capsys.readouterr().out)
    assert output["type"] == "FeatureCollection"
    assert output["features"][0]["id"] == "sensor-timeseries-b-north-202604"


def test_parse_s3_uri_for_sorted_media_prefix() -> None:
    """Parse sorted-media S3 URIs into bucket and prefix components."""

    assert parse_s3_uri("s3://ihv-cenic/IHV_UPLOAD/_sorted_data/") == (
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data",
    )


def test_scan_sorted_media_groups_objects_by_parent_prefix() -> None:
    """Scan sorted S3 objects into parent-prefix groups for later dataset parsing."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        assert bucket == "ihv-cenic"
        assert prefix == "IHV_UPLOAD/_sorted_data"
        assert endpoint_url == "https://s3-west.nrp-nautilus.io"
        return [
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/"
                    "DJI_202510031127_003/DJI_20251003120447_0382_MS_NIR.TIF"
                ),
                "Size": 10,
                "LastModified": "2026-02-27T20:09:47+00:00",
                "ETag": '"etag-1"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/"
                    "DJI_202510031127_003/DJI_20251003120455_0383_D.JPG"
                ),
                "Size": 20,
                "LastModified": "2026-02-27T20:09:52+00:00",
                "ETag": '"etag-2"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/OFFICE/"
                    "DJI_202512171652_016 office circling/"
                    "DJI_20251217165804_0001_D_point0.MP4"
                ),
                "Size": 30,
                "LastModified": "2026-03-23T19:14:33+00:00",
                "ETag": '"etag-3"',
            },
            {
                "Key": "IHV_UPLOAD/_sorted_data/BLOCKS/.gitkeep",
                "Size": 0,
                "LastModified": "2026-02-26T21:23:36+00:00",
                "ETag": '"etag-4"',
            },
        ]

    scan = scan_sorted_media(
        "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/",
        endpoint_url="https://s3-west.nrp-nautilus.io",
        object_lister=fake_lister,
    )

    assert scan.object_count == 3
    assert scan.total_size == 60
    assert scan.set_count == 2
    assert [item.relative_set_path for item in scan.sets] == [
        "CREEK/2025-10-03/m3m/DJI_202510031127_003",
        "OFFICE/DJI_202512171652_016 office circling",
    ]
    assert scan.sets[0].object_count == 2
    assert scan.sets[0].total_size == 30
    assert scan.sets[0].latest_modified == "2026-02-27T20:09:52+00:00"


def test_parse_sorted_set_path_with_blocks_prefix() -> None:
    """Parse the current BLOCKS/date/source/set sorted-prefix shape."""

    parts = parse_sorted_set_path("BLOCKS/Cd/2025-12-13/m3m/DJI_202512131614_003 Cd")

    assert parts.block_id == "Cd"
    assert parts.capture_date == "2025-12-13"
    assert parts.source == "m3m"
    assert parts.set_name == "DJI_202512131614_003 Cd"
    assert parts.review_notes == ()


def test_parse_sorted_set_path_without_blocks_prefix() -> None:
    """Parse legacy sorted paths that start directly with block/date/source."""

    parts = parse_sorted_set_path("CREEK/2025-10-03/m3m/DJI_202510031127_003")

    assert parts.block_id == "CREEK"
    assert parts.capture_date == "2025-10-03"
    assert parts.source == "m3m"
    assert parts.set_name == "DJI_202510031127_003"


def test_dataset_metadata_from_sorted_set_builds_valid_record_shape() -> None:
    """Convert parsed sorted-prefix fields into a dataset metadata record."""

    media_set = SortedMediaSet(
        bucket="ihv-cenic",
        set_prefix="IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/DJI_202510031127_003",
        relative_set_path="CREEK/2025-10-03/m3m/DJI_202510031127_003",
        object_count=3,
        total_size=60,
        latest_modified="2026-02-27T20:09:52+00:00",
        sample_keys=(
            "IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/"
            "DJI_202510031127_003/file1.JPG",
        ),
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
        "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/"
        "m3m/DJI_202510031127_003/"
    )


def test_dataset_metadata_from_sorted_set_flags_missing_date() -> None:
    """Review-queue metadata is emitted when a sorted path lacks a capture date."""

    media_set = SortedMediaSet(
        bucket="ihv-cenic",
        set_prefix="IHV_UPLOAD/_sorted_data/OFFICE/DJI_202512171652_016 office circling",
        relative_set_path="OFFICE/DJI_202512171652_016 office circling",
        object_count=1,
        total_size=30,
        latest_modified="2026-03-23T19:14:33+00:00",
        sample_keys=("IHV_UPLOAD/_sorted_data/OFFICE/file.MP4",),
    )

    metadata = dataset_metadata_from_sorted_set(
        media_set,
        asset_class="drone_rgb_video",
        modality="video",
    )

    assert validate_dataset_record(metadata).processing_state == "needs_review"
    assert metadata["capture_start"] == "2026-03-23T00:00:00Z"
    assert "missing YYYY-MM-DD capture date" in metadata["review_notes"]


@pytest.mark.parametrize(
    ("sample_keys", "source_path", "asset_class", "modality"),
    [
        (
            ("IHV_UPLOAD/_sorted_data/BLOCKS/H4/2025-08-26/i360/VID_001.insv",),
            "BLOCKS/H4/2025-08-26/i360/VID_001",
            "i360_row_video",
            "i360",
        ),
        (
            (
                "IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/DJI_001/"
                "DJI_001_MS_NIR.TIF",
            ),
            "CREEK/2025-10-03/m3m/DJI_001",
            "drone_multispectral",
            "multispectral",
        ),
        (
            ("IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/DJI_001/file.MP4",),
            "CREEK/2025-10-03/m3m/DJI_001",
            "drone_rgb_video",
            "video",
        ),
        (
            ("IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/DJI_001/file.JPG",),
            "CREEK/2025-10-03/m3m/DJI_001",
            "drone_rgb_image",
            "rgb",
        ),
        (
            ("IHV_UPLOAD/_sorted_data/BLOCKS/Cd/2025-12-13/Cd.ply",),
            "BLOCKS/Cd/2025-12-13",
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
        set_prefix=f"IHV_UPLOAD/_sorted_data/{source_path}",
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
        set_prefix="IHV_UPLOAD/_sorted_data/OFFICE/unknown",
        relative_set_path="OFFICE/unknown",
        object_count=1,
        total_size=1,
        latest_modified="2026-02-27T20:09:52+00:00",
        sample_keys=("IHV_UPLOAD/_sorted_data/OFFICE/unknown/README.txt",),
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
        return [
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/"
                    "DJI_202510031127_003/DJI_20251003120455_0383_D.JPG"
                ),
                "Size": 20,
                "LastModified": "2026-02-27T20:09:52+00:00",
                "ETag": '"etag-1"',
            },
            {
                "Key": "IHV_UPLOAD/_sorted_data/OFFICE/unknown/README.txt",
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
    assert (
        tmp_path
        / "catalog"
        / "datasets"
        / "drone-rgb-image-2025-10-03-creek-m3m-dji-202510031127-003.json"
    ).exists()
    assert (tmp_path / "review_queue" / summary["review_needed_dataset_ids"][0]).with_suffix(
        ".json"
    ).exists()


def test_build_sorted_media_metadata_report_links_sidecars() -> None:
    """Fresh reports include every file plus media/sidecar links and filename metadata."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/DJI_001/"
                    "DJI_20251003120455_0383_D.JPG"
                ),
                "Size": 20,
                "LastModified": "2026-02-27T20:09:52+00:00",
                "ETag": '"etag-1"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/DJI_001/"
                    "DJI_20251003120455_0383_D.SRT"
                ),
                "Size": 10,
                "LastModified": "2026-02-27T20:09:53+00:00",
                "ETag": '"etag-2"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/DJI_001/"
                    "DJI_20251003120455_0383_MS_NIR.TIF"
                ),
                "Size": 30,
                "LastModified": "2026-02-27T20:09:54+00:00",
                "ETag": '"etag-3"',
            },
        ]

    def fake_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        assert key.endswith(".SRT")
        return "1\n00:00:00,000 --> 00:00:01,000\nGPS: 38.1,-122.1\n"

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(endpoint_url="https://s3-west.nrp-nautilus.io"),
        object_lister=fake_lister,
        sidecar_loader=fake_sidecar_loader,
    )

    files = {item["file_name"]: item for item in report["files"]}
    assert report["summary"]["file_count"] == 3
    assert report["summary"]["by_role"] == {"media": 2, "sidecar": 1}
    assert files["DJI_20251003120455_0383_D.JPG"]["sidecar_keys"] == [
        "IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/DJI_001/"
        "DJI_20251003120455_0383_D.SRT"
    ]
    assert files["DJI_20251003120455_0383_D.JPG"]["filename_metadata"] == {
        "camera_suffix": "D",
        "date_token": "20251003",
        "time_token": "120455",
    }
    assert files["DJI_20251003120455_0383_MS_NIR.TIF"]["filename_metadata"][
        "multispectral_band"
    ] == "NIR"
    assert files["DJI_20251003120455_0383_D.SRT"]["paired_media_keys"] == [
        "IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/DJI_001/"
        "DJI_20251003120455_0383_D.JPG"
    ]
    assert files["DJI_20251003120455_0383_D.SRT"]["sidecar_content_metadata"] == {
        "byte_count": 49,
        "first_timing": "00:00:00,000 --> 00:00:01,000",
        "last_timing": "00:00:00,000 --> 00:00:01,000",
        "line_count": 3,
        "parsed": True,
        "srt_timing_count": 1,
    }


def test_cli_metadata_report_writes_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The metadata-report CLI writes a JSON report and prints only the summary."""

    output_path = tmp_path / "metadata-report.json"
    report = {
        "schema_version": 1,
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_sorted_data"},
        "summary": {"file_count": 0, "total_size": 0},
        "files": [],
    }

    monkeypatch.setattr(
        "map.ingestion.cli.build_sorted_media_metadata_report",
        lambda _: report,
    )

    assert ingestion_main(
        [
            "metadata-report",
            "--s3-uri",
            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/",
            "--output",
            str(output_path),
            "--no-sidecar-content",
        ]
    ) == 0

    response = json.loads(capsys.readouterr().out)
    assert response["output"] == str(output_path)
    assert output_path.exists()


def test_build_unsorted_media_intake_report_creates_sorting_candidates() -> None:
    """Unsorted intake groups uploads and proposes canonical sorted destinations."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        assert bucket == "ihv-cenic"
        assert prefix == "IHV_UPLOAD/_unsorted"
        return [
            {
                "Key": (
                    "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                    "DJI_20260325150238_0001_MS_NIR.TIF"
                ),
                "Size": 30,
                "LastModified": "2026-03-26T02:04:46+00:00",
                "ETag": '"etag-1"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                    "DJI_20260325150238_0001_D.JPG"
                ),
                "Size": 20,
                "LastModified": "2026-03-26T02:04:45+00:00",
                "ETag": '"etag-2"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                    "DJI_20260325150238_0001_F_point0.SRT"
                ),
                "Size": 10,
                "LastModified": "2026-03-26T02:01:12+00:00",
                "ETag": '"etag-3"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_unsorted/I360/DCIM/Camera01/"
                    "VID_20260107_120100_00_022.insv"
                ),
                "Size": 40,
                "LastModified": "2026-02-28T02:27:55+00:00",
                "ETag": '"etag-4"',
            },
        ]

    def fake_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        assert bucket == "ihv-cenic"
        assert key.endswith(".SRT")
        assert endpoint_url == "https://s3-west.nrp-nautilus.io"
        assert max_bytes == 64_000
        return (
            "1\n"
            "00:00:00,000 --> 00:00:00,033\n"
            "[latitude: 38.5001] [longitude: -122.4001]\n"
        )

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(
            endpoint_url="https://s3-west.nrp-nautilus.io",
            parse_sidecar_content=True,
        ),
        object_lister=fake_lister,
        sidecar_loader=fake_sidecar_loader,
    )

    assert report["summary"] == {
        "by_asset_class": {"drone_multispectral": 1, "i360_row_video": 1},
        "by_sorting_status": {"needs_review": 2},
        "object_count": 4,
        "set_count": 2,
        "total_size": 100,
    }
    m3m_set = report["sets"][1]
    assert m3m_set["relative_set_path"] == "M3M/DJI_202603251450_001"
    assert m3m_set["classification"]["asset_class"] == "drone_multispectral"
    assert m3m_set["extracted_metadata"]["capture_date"] == "2026-03-25"
    assert m3m_set["extracted_metadata"]["capture_date_source"] == "filename"
    assert m3m_set["extracted_metadata"]["multispectral_bands"] == ["NIR"]
    assert m3m_set["extracted_metadata"]["required_extractor_packages"] == [
        "exiftool",
        "gdal",
        "rasterio",
    ]
    assert m3m_set["extracted_metadata"]["required_tools"] == [
        "exiftool",
        "gdalinfo",
        "rasterio",
        "sidecar_parser",
    ]
    assert m3m_set["extracted_metadata"]["sidecar_gps_summary"] == {
        "first_point": [-122.4001, 38.5001],
        "last_point": [-122.4001, 38.5001],
        "parsed_sidecar_file_count": 1,
        "point_count": 1,
        "sidecar_file_count": 1,
    }
    tif_file = next(item for item in m3m_set["files"] if item["extension"] == ".tif")
    jpg_file = next(item for item in m3m_set["files"] if item["extension"] == ".jpg")
    srt_file = next(item for item in m3m_set["files"] if item["extension"] == ".srt")
    assert [item["tool"] for item in tif_file["extraction_requirements"]] == [
        "exiftool",
        "gdalinfo",
        "rasterio",
    ]
    assert [item["tool"] for item in jpg_file["extraction_requirements"]] == [
        "exiftool"
    ]
    assert srt_file["sidecar_gps_metadata"]["point_count"] == 1
    assert m3m_set["sorting_candidate"]["destination_prefix"] == (
        "IHV_UPLOAD/_sorted_data/BLOCKS/_review/2026-03-25/m3m/"
        "DJI_202603251450_001/"
    )
    assert "block assignment requires GPS/GIS classification" in m3m_set[
        "sorting_candidate"
    ]["reasons"]


def test_parse_sidecar_gps_points_text_supports_srt_csv_and_gpx() -> None:
    """Sidecar parsing extracts GPS points from common field metadata formats."""

    assert parse_sidecar_gps_points_text(
        "[latitude: 38.5001] [longitude: -122.4001]",
        ".srt",
    ) == [(-122.4001, 38.5001)]
    assert parse_sidecar_gps_points_text(
        "time,latitude,longitude\n0,38.5,-122.4\n",
        ".csv",
    ) == [(-122.4, 38.5)]
    assert parse_sidecar_gps_points_text(
        '<gpx><trk><trkseg><trkpt lat="38.51" lon="-122.41" /></trkseg></trk></gpx>',
        ".gpx",
    ) == [(-122.41, 38.51)]


def test_cli_unsorted_intake_writes_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The unsorted-intake CLI writes a report and prints the summary."""

    output_path = tmp_path / "unsorted-intake.json"
    report = {
        "schema_version": 1,
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_unsorted"},
        "summary": {"object_count": 0, "set_count": 0},
        "sets": [],
    }

    monkeypatch.setattr(
        "map.ingestion.cli.build_unsorted_media_intake_report",
        lambda _: report,
    )

    assert ingestion_main(
        [
            "unsorted-intake",
            "--s3-uri",
            "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
            "--output",
            str(output_path),
        ]
    ) == 0

    response = json.loads(capsys.readouterr().out)
    assert response["output"] == str(output_path)
    assert output_path.exists()


def test_dagster_definitions_are_available_when_dagster_is_installed() -> None:
    """Keep Dagster optional for tests while validating the definitions entrypoint."""

    try:
        definitions = load_definitions()
    except RuntimeError as exc:
        assert "Dagster is not installed" in str(exc)
    else:
        assert definitions is not None
