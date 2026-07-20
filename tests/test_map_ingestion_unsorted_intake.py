"""Tests for the unsorted-intake map-ingestion helpers and CLI path."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from map.ingestion import unsorted_intake
from map.ingestion import unsorted_i360_segment_evidence
from map.ingestion import unsorted_i360_segment_grouping
from map.ingestion import unsorted_intake_set_records
from map.ingestion import unsorted_intake_sets
from map.ingestion import unsorted_set_report_cache
from map.ingestion.cli import main as ingestion_main
from map.ingestion.dagster_previews import unsorted_media_intake_preview
from map.ingestion.s3_scanner import SortedMediaObject
from map.ingestion.unsorted_intake import (
    UnsortedIntakeOptions,
    build_unsorted_media_intake_report,
    build_unsorted_media_intake_report_for_set,
    discover_unsorted_media_intake_sets,
)
from map.ingestion.unsorted_intake_metadata import classification, file_role, media_kind
from map.ingestion.unsorted_intake_inventory import set_listing_prefix
from map.ingestion.unsorted_intake_paths import group_path, source_from_path
from map.ingestion.unsorted_set_report_cache import (
    UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION,
    unsorted_set_report_cache_path,
)


def _s3_object(key: str, *, size: int) -> dict[str, object]:
    """Build a minimal S3 inventory object for unsorted-intake tests."""

    return {
        "Key": key,
        "Size": size,
        "LastModified": "2026-03-26T02:04:45+00:00",
        "ETag": '"etag-1"',
    }


def test_unsorted_intake_exposes_only_intake_operations() -> None:
    """The intake owner should not re-export imported implementation helpers."""

    for name in (
        "EmbeddedGpsLoader",
        "ObjectLister",
        "build_set_records",
        "listed_unsorted_objects",
        "parse_s3_uri",
        "unsorted_group_path",
        "write_json",
        "write_unsorted_media_intake_report",
    ):
        assert name not in unsorted_intake.__dict__
    assert set(unsorted_intake.__all__) == {
        "DEFAULT_SORTED_PREFIX",
        "DEFAULT_UNSORTED_MEDIA_URI",
        "UnsortedIntakeOptions",
        "build_unsorted_media_intake_report",
        "build_unsorted_media_intake_report_for_set",
        "discover_unsorted_media_intake_sets",
        "merge_unsorted_media_intake_reports",
    }


def test_unsorted_intake_owners_keep_batching_and_set_construction_separate() -> None:
    """Keep batch iteration separate from per-set extraction and sorting assembly."""

    for name in (
        "group_items_by_key",
        "latest_timestamp",
        "EmbeddedGpsBatchLoader",
        "EmbeddedGpsLoader",
        "ExtractorOutputConfig",
        "attach_extractor_outputs",
        "extractor_outputs_for_key",
        "SidecarLoader",
        "SortedMediaObject",
        "assign_points_to_block",
        "candidate_block_id_for_assignment",
        "SpatialCaptureContext",
        "BlockPolygons",
        "build_capture_geometry",
        "build_split_candidate",
        "is_ignored_object_name",
        "embedded_gps_points",
        "sidecar_gps_points",
        "set_altitude_summary",
        "add_embedded_gps_metadata",
        "mark_embedded_gps_skipped_for_sidecars",
        "tag_i360_video_segment_groups",
        "annotate_i360_lrv_sidecars",
        "classify_unsorted_files",
        "file_record",
        "build_extracted_metadata",
        "capture_date_for_set",
        "set_id_for_path",
        "set_name_from_path",
        "source_from_path",
        "build_sorting_candidate",
    ):
        assert not hasattr(unsorted_intake_sets, name)
    assert set(unsorted_intake_sets.__all__) == {
        "SetRecordOptions",
        "build_set_records",
        "is_intake_object",
    }
    assert unsorted_intake_set_records.__all__ == ["build_set_record"]
    for name in ("_set_record", "_spatial_assignment"):
        assert name not in unsorted_intake_sets.__dict__


def test_i360_segment_grouping_has_no_orchestration_facade() -> None:
    """I360 catalog grouping should expose direct evidence and policy owners."""

    assert set(unsorted_i360_segment_evidence.__all__) == {
        "I360SegmentEvidence",
        "I360SegmentMember",
        "handoff_distance_meters",
        "i360_segment_evidence",
    }
    assert set(unsorted_i360_segment_grouping.__all__) == {
        "I360_MAX_SEGMENT_GAP_SECONDS",
        "I360_MAX_SEGMENT_HANDOFF_METERS",
        "annotate_i360_segment_cluster",
        "cluster_i360_segment_members",
        "tag_i360_video_segment_groups",
    }
    for name in (
        "I360SegmentEvidence",
        "I360SegmentMember",
        "handoff_distance_meters",
        "i360_segment_evidence",
    ):
        assert name not in unsorted_i360_segment_grouping.__dict__
    assert not (Path(__file__).parents[1] / "map/ingestion/unsorted_i360_segments.py").exists()


def test_group_path_collapses_i360_video_into_capture_key() -> None:
    """Group raw I360 video objects by their capture token rather than filename."""

    group = group_path("I360/DCIM/Camera01/VID_20260107_120100_00_022.insv")

    assert group == "I360/DCIM/Camera01/20260107_120100_022"


def test_group_path_rejects_suffix_preserving_i360_lrv_proxy() -> None:
    """Reject the retired segmented LRV proxy name instead of treating it as a sidecar."""

    with pytest.raises(ValueError, match="Unsupported Insta360 LRV proxy"):
        group_path("I360/DCIM/Camera01/LRV_20260107_120100_01_022-004.lrv")


def test_group_path_collapses_m3m_dcim_files_to_camera_folder() -> None:
    """Group M3M DCIM files by camera folder instead of one set per file."""

    group = group_path("M3M/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002_D.JPG")

    assert group == "M3M/2025-12-15/DCIM/DJI_001"


def test_group_path_collapses_mini_files_by_dji_capture_token() -> None:
    """Group Mini media and sidecars by capture token inside multi-set folders."""

    expected = "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002"

    assert group_path("Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002_D.LRF") == expected
    assert group_path("Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002_D.SRT") == expected
    assert group_path("Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002_D.MP4") == expected
    assert group_path("Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002_D.JPG") == expected


def test_group_path_rejects_non_dji_mini_media() -> None:
    """Do not restore the former Mini folder-grouping fallback."""

    with pytest.raises(ValueError, match="Unsupported Mini intake object"):
        group_path("Mini/2025-12-15/DCIM/DJI_001/CLIP0001.MP4")


@pytest.mark.parametrize(
    ("path", "expected_source"),
    [
        ("iphone16/IMG_1475.MOV", "iphone"),
        ("iPhone/2026-07-12/Time-Lapse/IMG_1475.MOV", "iphone"),
        ("H4/2026-07-12/iPhone16/IMG_1476.HEIC", "iphone"),
    ],
)
def test_source_from_path_normalizes_iphone_folder_labels(
    path: str,
    expected_source: str,
) -> None:
    """iPhone exports use one stable source token regardless of folder label."""

    assert source_from_path(path) == expected_source


def test_source_from_path_rejects_retired_insta360_source_alias() -> None:
    """Legacy source folder names should not become canonical I360 records."""

    source = "Insta360/DCIM/Camera01/VID_20260107_120100_00_022.insv"

    assert source_from_path(source) == "unknown"


def test_set_listing_prefix_lists_m3m_flight_folder_directly() -> None:
    """M3M flight folders are real prefixes; Mini/I360 capture groups are virtual."""

    root = "IHV_UPLOAD/_unsorted"

    assert (
        set_listing_prefix(root, "M3M/DJI_202606011327_002")
        == "IHV_UPLOAD/_unsorted/M3M/DJI_202606011327_002/"
    )
    assert (
        set_listing_prefix(root, "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002")
        == "IHV_UPLOAD/_unsorted/Mini/2025-12-15/DCIM/DJI_001"
    )
    assert (
        set_listing_prefix(root, "I360/DCIM/Camera01/20260107_120100_022")
        == "IHV_UPLOAD/_unsorted/I360/DCIM/Camera01"
    )


def test_unsorted_intake_splits_mini_folder_into_timestamp_sets() -> None:
    """Mini folders may contain multiple video sets sharing one DCIM subfolder."""

    prefix = "IHV_UPLOAD/_unsorted/Mini/2025-12-15/DCIM/DJI_001"

    def fake_lister(
        bucket: str,
        prefix_arg: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        assert bucket == "ihv-cenic"
        assert prefix_arg == "IHV_UPLOAD/_unsorted"
        assert endpoint_url is None
        return [
            _s3_object(f"{prefix}/DJI_20251214155315_0002_D.LRF", size=10),
            _s3_object(f"{prefix}/DJI_20251214155315_0002_D.SRT", size=5),
            _s3_object(f"{prefix}/DJI_20251214155315_0002_D.MP4", size=30),
            _s3_object(f"{prefix}/DJI_20251214155315_0002_D.JPG", size=20),
            _s3_object(f"{prefix}/DJI_20251214155700_0003_D.LRF", size=10),
            _s3_object(f"{prefix}/DJI_20251214155700_0003_D.SRT", size=5),
            _s3_object(f"{prefix}/DJI_20251214155700_0003_D.MP4", size=30),
        ]

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(uri="s3://ihv-cenic/IHV_UPLOAD/_unsorted/"),
        object_lister=fake_lister,
    )
    discovered = discover_unsorted_media_intake_sets(
        UnsortedIntakeOptions(uri="s3://ihv-cenic/IHV_UPLOAD/_unsorted/"),
        object_lister=fake_lister,
    )

    assert [item["relative_set_path"] for item in report["sets"]] == [
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002",
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155700_0003",
    ]
    assert discovered == [
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002",
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155700_0003",
    ]
    first_set = report["sets"][0]
    second_set = report["sets"][1]
    assert first_set["extracted_metadata"]["set_name"] == "DJI_20251214155315_0002"
    assert first_set["classification"]["asset_class"] == "drone_rgb_video"
    assert first_set["extracted_metadata"]["media_kind_counts"] == {
        "image": 1,
        "metadata": 1,
        "video": 2,
    }
    assert [item["file_name"] for item in first_set["files"]] == [
        "DJI_20251214155315_0002_D.JPG",
        "DJI_20251214155315_0002_D.LRF",
        "DJI_20251214155315_0002_D.MP4",
        "DJI_20251214155315_0002_D.SRT",
    ]
    assert second_set["extracted_metadata"]["set_name"] == "DJI_20251214155700_0003"
    assert report["summary"]["set_count"] == 2
    assert report["summary"]["object_count"] == 7


def test_unsorted_intake_builds_one_timestamp_mini_set_from_folder_listing() -> None:
    """Per-set fanout should filter one Mini capture from a multi-set folder listing."""

    folder_prefix = "IHV_UPLOAD/_unsorted/Mini/2025-12-15/DCIM/DJI_001"
    relative_set_path = "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002"
    objects = [
        _s3_object(f"{folder_prefix}/DJI_20251214155315_0002_D.LRF", size=10),
        _s3_object(f"{folder_prefix}/DJI_20251214155315_0002_D.SRT", size=5),
        _s3_object(f"{folder_prefix}/DJI_20251214155700_0003_D.LRF", size=10),
        _s3_object(f"{folder_prefix}/DJI_20251214155700_0003_D.SRT", size=5),
    ]

    def fake_lister(
        bucket: str,
        prefix_arg: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        assert bucket == "ihv-cenic"
        assert prefix_arg == folder_prefix
        assert endpoint_url is None
        return objects

    report = build_unsorted_media_intake_report_for_set(
        relative_set_path,
        UnsortedIntakeOptions(uri="s3://ihv-cenic/IHV_UPLOAD/_unsorted/"),
        object_lister=fake_lister,
    )

    assert [item["relative_set_path"] for item in report["sets"]] == [relative_set_path]
    assert report["summary"]["set_count"] == 1
    assert report["summary"]["object_count"] == 2
    assert [item["file_name"] for item in report["sets"][0]["files"]] == [
        "DJI_20251214155315_0002_D.LRF",
        "DJI_20251214155315_0002_D.SRT",
    ]


def test_unsorted_metadata_classification_keeps_unsorted_only_extensions() -> None:
    """Unsorted intake keeps its extra video and sidecar extensions after helper reuse."""

    assert file_role(".lrf") == "media"
    assert media_kind(".lrf") == "video"
    assert file_role(".lrv") == "sidecar"
    assert media_kind(".lrv") == "sidecar"
    assert file_role(".scr") == "sidecar"
    assert file_role(".thm") == "sidecar"
    assert file_role(".xmp") == "sidecar"
    assert file_role(".heic") == "media"
    assert media_kind(".heic") == "image"


def test_unsorted_set_report_cache_schema_tracks_sorting_rule_fix(
    tmp_path: Path,
) -> None:
    """Spatial-rule fixes should invalidate cached per-set report payloads."""

    assert UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION == 12
    cache_path = unsorted_set_report_cache_path(
        UnsortedIntakeOptions(set_report_cache_root=str(tmp_path)),
        "Mini/2025-12-15/DCIM/DJI_001",
        [
            SortedMediaObject(
                bucket="ihv-cenic",
                key="IHV_UPLOAD/_unsorted/Mini/2025-12-15/DCIM/DJI_001/file.SRT",
                relative_path="Mini/2025-12-15/DCIM/DJI_001/file.SRT",
                size=123,
                last_modified="2026-06-23T00:00:00+00:00",
                etag="etag",
            )
        ],
    )

    assert cache_path is not None
    assert cache_path.parent.parent == tmp_path


def test_unsorted_set_report_cache_path_supports_s3_roots() -> None:
    """Per-set cache paths should support object-storage roots."""

    cache_path = unsorted_set_report_cache_path(
        UnsortedIntakeOptions(set_report_cache_root="s3://ihv-cenic/cache"),
        "Mini/2025-12-15/DCIM/DJI_001",
        [
            SortedMediaObject(
                bucket="ihv-cenic",
                key="IHV_UPLOAD/_unsorted/Mini/2025-12-15/DCIM/DJI_001/file.SRT",
                relative_path="Mini/2025-12-15/DCIM/DJI_001/file.SRT",
                size=123,
                last_modified="2026-06-23T00:00:00+00:00",
                etag="etag",
            )
        ],
    )

    assert isinstance(cache_path, str)
    assert cache_path.startswith("s3://ihv-cenic/cache/")
    assert cache_path.endswith(".json")


def test_unsorted_set_report_cache_exposes_only_cache_operations() -> None:
    """The unsorted set cache should not re-export artifact-writer helpers."""

    assert "ArtifactLocation" not in unsorted_set_report_cache.__dict__
    assert "is_s3_uri" not in unsorted_set_report_cache.__dict__
    assert "join_artifact_uri" not in unsorted_set_report_cache.__dict__
    assert "read_json_report" not in unsorted_set_report_cache.__dict__
    assert "write_json_report" not in unsorted_set_report_cache.__dict__
    assert set(unsorted_set_report_cache.__all__) == {
        "UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION",
        "UnsortedSetReportCacheOptions",
        "read_unsorted_set_report_cache",
        "unsorted_set_report_cache_path",
        "write_unsorted_set_report_cache",
    }


def test_unsorted_intake_ignores_macos_appledouble_objects() -> None:
    """Finder metadata sidecars should not appear as review records."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        assert bucket == "ihv-cenic"
        assert prefix == "IHV_UPLOAD/_unsorted"
        assert endpoint_url is None
        return [
            {
                "Key": "IHV_UPLOAD/_unsorted/M3M/set/file.JPG",
                "Size": 10,
                "LastModified": "2026-03-25T12:00:00+00:00",
                "ETag": '"file-etag"',
            },
            {
                "Key": "IHV_UPLOAD/_unsorted/M3M/set/._file.JPG",
                "Size": 82,
                "LastModified": "2026-03-25T12:00:01+00:00",
                "ETag": '"appledouble-etag"',
            },
        ]

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(uri="s3://ihv-cenic/IHV_UPLOAD/_unsorted/"),
        object_lister=fake_lister,
    )

    assert report["summary"]["object_count"] == 1
    assert report["sets"][0]["files"][0]["file_name"] == "file.JPG"


@pytest.mark.parametrize(
    ("source", "extension", "expected_asset_class", "expected_confidence", "expected_reasons"),
    [
        ("i360", ".mp4", "i360_row_video", "high", []),
        ("mini", ".lrf", "drone_rgb_video", "medium", []),
        ("mini", ".mp4", "drone_rgb_video", "medium", []),
        (
            "office",
            ".jpg",
            "drone_rgb_image",
            "needs_review",
            ["image source could not be confidently assigned"],
        ),
    ],
)
def test_unsorted_metadata_classification_preserves_rgb_source_confidence_policy(
    source: str,
    extension: str,
    expected_asset_class: str,
    expected_confidence: str,
    expected_reasons: list[str],
) -> None:
    """Unsorted classification keeps its source-based RGB confidence rules."""

    result = classification(
        source,
        [{"extension": extension, "file_name": f"sample{extension.upper()}"}],
    )

    assert result["asset_class"] == expected_asset_class
    assert result["confidence"] == expected_confidence
    assert result["reasons"] == expected_reasons


def test_unsorted_metadata_classifies_iphone_video_still_and_timelapse() -> None:
    """iPhone media stays known RGB media while time-lapse gets its own modality."""

    video = classification(
        "iphone",
        [{"extension": ".mov", "file_name": "IMG_1475.MOV"}],
    )
    still = classification(
        "iphone",
        [{"extension": ".heic", "file_name": "IMG_1476.HEIC"}],
    )
    timelapse = classification(
        "iphone",
        [{"extension": ".mov", "file_name": "Time-Lapse/IMG_1477.MOV"}],
    )

    assert (video["asset_class"], video["modality"], video["confidence"]) == (
        "drone_rgb_video",
        "video",
        "medium",
    )
    assert (still["asset_class"], still["modality"], still["confidence"]) == (
        "drone_rgb_image",
        "rgb",
        "medium",
    )
    assert (timelapse["asset_class"], timelapse["modality"], timelapse["confidence"]) == (
        "drone_rgb_video",
        "timelapse",
        "medium",
    )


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

    seen_options: list[UnsortedIntakeOptions] = []

    def fake_report(options: UnsortedIntakeOptions) -> dict[str, object]:
        """Capture CLI options and return a small report."""
        seen_options.append(options)
        return report

    monkeypatch.setattr(
        "map.ingestion.cli_report_commands.build_unsorted_media_intake_report",
        fake_report,
    )

    assert (
        ingestion_main(
            [
                "unsorted-intake",
                "--s3-uri",
                "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
                "--output",
                str(output_path),
                "--max-sets",
                "3",
            ]
        )
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    assert response["output"] == str(output_path)
    assert output_path.exists()
    assert seen_options[0].max_sets == 3


def test_unsorted_media_intake_preview_is_readable() -> None:
    """Dagster metadata should expose a human-readable unsorted-intake preview."""

    preview = unsorted_media_intake_preview(
        {
            "source": {"uri": "s3://ihv-cenic/IHV_UPLOAD/_unsorted/"},
            "summary": {
                "by_asset_class": {"drone_multispectral": 1},
                "by_sorting_status": {"needs_review": 1},
                "object_count": 2,
                "set_count": 1,
                "total_size": 1536,
            },
            "sets": [
                {
                    "relative_set_path": "M3M/DJI_202603251450_001",
                    "classification": {"asset_class": "drone_multispectral"},
                    "sorting_candidate": {
                        "destination_prefix": (
                            "IHV_UPLOAD/_sorted_data/BLOCKS/_review/2026-03-25/"
                            "m3m/DJI_202603251450_001/"
                        ),
                        "reasons": ["block assignment requires GPS/GIS classification"],
                        "status": "needs_review",
                    },
                }
            ],
        }
    )

    assert "Unsorted media intake report" in preview
    assert "Objects: 2" in preview
    assert "1.5 KiB" in preview
    assert "drone_multispectral" in preview
    assert "M3M/DJI_202603251450_001" in preview
