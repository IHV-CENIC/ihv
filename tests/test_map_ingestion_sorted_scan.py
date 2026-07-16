"""Tests for sorted-media S3 scanning and path parsing helpers."""

from __future__ import annotations

import pytest

from map.ingestion import s3_scanner
import map.ingestion.s3_cli as s3_cli
import map.ingestion.s3_inventory as s3_inventory
from map.ingestion.s3_inventory import list_s3_objects
from map.ingestion.s3_scanner import (
    SortedMediaObject,
    parse_s3_uri,
    scan_sorted_media,
)
from map.ingestion.sorted_paths import parse_sorted_set_path


def test_parse_s3_uri_for_sorted_media_prefix() -> None:
    """Parse sorted-media S3 URIs into bucket and prefix components."""
    assert parse_s3_uri("s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/") == (
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS",
    )


def test_aws_cli_command_construction_has_a_direct_owner() -> None:
    """Keep shared AWS CLI selection out of the inventory module's API surface."""

    assert s3_cli.__all__ == ["aws_cli_base"]
    assert "_aws_cli_base" not in s3_inventory.__dict__
    assert "_aws_cli_executable" not in s3_inventory.__dict__


def test_sorted_media_object_from_s3_object_normalizes_relative_path_and_etag() -> None:
    """Normalize AWS object metadata into a stable sorted-media object record."""
    media_object = SortedMediaObject.from_s3_object(
        bucket="ihv-cenic",
        sorted_prefix="IHV_UPLOAD/_sorted_data/BLOCKS",
        payload={
            "Key": "IHV_UPLOAD/_sorted_data/BLOCKS/OFFICE/set/file.MP4",
            "Size": 42,
            "LastModified": "2026-03-23T19:14:33+00:00",
            "ETag": '"etag-1"',
        },
    )

    assert media_object == SortedMediaObject(
        bucket="ihv-cenic",
        key="IHV_UPLOAD/_sorted_data/BLOCKS/OFFICE/set/file.MP4",
        relative_path="OFFICE/set/file.MP4",
        size=42,
        last_modified="2026-03-23T19:14:33+00:00",
        etag="etag-1",
    )


def test_list_s3_objects_paginates_until_listing_is_complete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Follow AWS continuation tokens until the object listing is exhausted."""
    commands: list[list[str]] = []
    responses = iter(
        [
            {
                "Contents": [{"Key": "prefix/file-1.jpg"}],
                "IsTruncated": True,
                "NextContinuationToken": "token-1",
            },
            {
                "Contents": [{"Key": "prefix/file-2.jpg"}],
                "IsTruncated": False,
            },
        ]
    )

    def fake_aws_cli_json(command: list[str]) -> dict[str, object]:
        """Stub AWS CLI JSON caller that records commands and returns staged responses."""
        commands.append(command)
        return next(responses)

    monkeypatch.setattr("map.ingestion.s3_inventory._aws_cli_json", fake_aws_cli_json)

    objects = list_s3_objects(
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS",
        "https://s3-west.nrp-nautilus.io",
    )

    assert objects == [
        {"Key": "prefix/file-1.jpg"},
        {"Key": "prefix/file-2.jpg"},
    ]
    assert commands[0] == [
        "aws",
        "--endpoint-url",
        "https://s3-west.nrp-nautilus.io",
        "s3api",
        "list-objects-v2",
        "--bucket",
        "ihv-cenic",
        "--prefix",
        "IHV_UPLOAD/_sorted_data/BLOCKS",
    ]
    assert commands[1] == [
        "aws",
        "--endpoint-url",
        "https://s3-west.nrp-nautilus.io",
        "s3api",
        "list-objects-v2",
        "--bucket",
        "ihv-cenic",
        "--prefix",
        "IHV_UPLOAD/_sorted_data/BLOCKS",
        "--continuation-token",
        "token-1",
    ]


def test_list_s3_objects_uses_configured_aws_cli(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Allow Dagster pods to use the PVC-backed virtualenv AWS CLI."""
    commands: list[list[str]] = []
    monkeypatch.setenv("MAP_AWS_CLI", "/dagster-home/venv/bin/aws")

    def fake_aws_cli_json(command: list[str]) -> dict[str, object]:
        commands.append(command)
        return {"Contents": [], "IsTruncated": False}

    monkeypatch.setattr("map.ingestion.s3_inventory._aws_cli_json", fake_aws_cli_json)

    assert list_s3_objects("ihv-cenic", "IHV_UPLOAD/_unsorted") == []
    assert commands[0][:4] == [
        "/dagster-home/venv/bin/aws",
        "s3api",
        "list-objects-v2",
        "--bucket",
    ]


def test_list_s3_objects_uses_packaged_dagster_venv_aws(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Use the packaged Dagster image AWS CLI when no explicit path is configured."""

    commands: list[list[str]] = []
    monkeypatch.delenv("MAP_AWS_CLI", raising=False)
    monkeypatch.delenv("DAGSTER_HOME", raising=False)
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    monkeypatch.setattr(
        "map.ingestion.s3_cli.Path.exists",
        lambda path: str(path) == "/opt/map-dagster-venv/bin/aws",
    )

    def fake_aws_cli_json(command: list[str]) -> dict[str, object]:
        commands.append(command)
        return {"Contents": [], "IsTruncated": False}

    monkeypatch.setattr("map.ingestion.s3_inventory._aws_cli_json", fake_aws_cli_json)

    assert list_s3_objects("ihv-cenic", "IHV_UPLOAD/_unsorted") == []
    assert commands[0][0] == "/opt/map-dagster-venv/bin/aws"


def test_scan_sorted_media_groups_objects_by_parent_prefix() -> None:
    """Scan sorted S3 objects into parent-prefix groups for later dataset parsing."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        """Return a mixed sorted-object listing spanning two dataset prefixes."""
        assert bucket == "ihv-cenic"
        assert prefix == "IHV_UPLOAD/_sorted_data/BLOCKS"
        assert endpoint_url == "https://s3-west.nrp-nautilus.io"
        return [
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/"
                    "DJI_202510031127_003/DJI_20251003120447_0382_MS_NIR.TIF"
                ),
                "Size": 10,
                "LastModified": "2026-02-27T20:09:47+00:00",
                "ETag": '"etag-1"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/"
                    "DJI_202510031127_003/DJI_20251003120455_0383_D.JPG"
                ),
                "Size": 20,
                "LastModified": "2026-02-27T20:09:52+00:00",
                "ETag": '"etag-2"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/BLOCKS/OFFICE/"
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
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/"
                    "DJI_202510031127_003/._DJI_20251003120455_0383_D.JPG"
                ),
                "Size": 82,
                "LastModified": "2026-02-27T20:09:53+00:00",
                "ETag": '"etag-appledouble"',
            },
        ]

    scan = scan_sorted_media(
        "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/",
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


def test_parse_sorted_set_path_with_root_relative_block_prefix() -> None:
    """Parse the current root-relative block/date/source/set sorted-prefix shape."""
    parts = parse_sorted_set_path("Cd/2025-12-13/m3m/DJI_202512131614_003 Cd")

    assert parts.block_id == "Cd"
    assert parts.capture_date == "2025-12-13"
    assert parts.source == "m3m"
    assert parts.set_name == "DJI_202512131614_003 Cd"
    assert parts.review_notes == ()


def test_parse_sorted_set_path_without_blocks_prefix() -> None:
    """Parse root-relative sorted paths that start directly with block/date/source."""
    parts = parse_sorted_set_path("CREEK/2025-10-03/m3m/DJI_202510031127_003")

    assert parts.block_id == "CREEK"
    assert parts.capture_date == "2025-10-03"
    assert parts.source == "m3m"
    assert parts.set_name == "DJI_202510031127_003"


def test_s3_scanner_does_not_reexport_grouping_or_value_helpers() -> None:
    """The scanner should expose scanner contracts, not imported helper implementations."""

    assert "group_items_by_key" not in s3_scanner.__dict__
    assert "latest_timestamp" not in s3_scanner.__dict__
    assert "optional_str" not in s3_scanner.__dict__
    assert set(s3_scanner.__all__) == {
        "DEFAULT_SORTED_MEDIA_URI",
        "ObjectLister",
        "SortedMediaObject",
        "SortedMediaScan",
        "SortedMediaSet",
        "parse_s3_uri",
        "scan_sorted_media",
    }
