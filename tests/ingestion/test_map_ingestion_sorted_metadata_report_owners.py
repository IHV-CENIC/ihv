"""Direct sorted-metadata report owner and S3 text transport regressions."""

from __future__ import annotations

import importlib.util

import pytest
from ingestion.sorting.metadata_report import report as sorted_metadata_report
from ingestion.media import metadata_report_files
from ingestion.sorting.metadata_report import fanout as sorted_metadata_report_fanout
from ingestion.sorting.metadata_report import assembly as sorted_metadata_report_assembly
from ingestion.storage.s3_text_objects import load_s3_text_object


def test_metadata_report_owners_expose_only_direct_operations() -> None:
    """Full, fan-out, and builder owners should not re-export one another's operations."""

    for name in (
        "EmbeddedGpsLoader",
        "MetadataReportOptions",
        "S3ObjectLister",
        "S3MediaObject",
        "build_set_records",
        "SortedSetReportCache",
        "metadata_report_files",
        "write_json",
        "write_sorted_media_metadata_report",
    ):
        assert name not in sorted_metadata_report.__dict__
    fanout_names = {
        "build_sorted_media_metadata_report_for_set",
        "discover_sorted_media_metadata_sets",
        "merge_sorted_media_metadata_reports",
    }
    assert sorted_metadata_report.__all__ == ["build_sorted_media_metadata_report"]
    assert fanout_names.isdisjoint(sorted_metadata_report.__dict__)
    assert set(sorted_metadata_report_fanout.__all__) == fanout_names
    assert "build_sorted_media_metadata_report" not in sorted_metadata_report_fanout.__dict__
    assert sorted_metadata_report_assembly.__all__ == [
        "build_sorted_metadata_report_from_objects"
    ]
    assert "build_sorted_metadata_report_from_objects" not in sorted_metadata_report.__dict__
    assert "build_sorted_metadata_report_from_objects" not in (
        sorted_metadata_report_fanout.__dict__
    )
    assert callable(metadata_report_files._matching_stem_keys)


def test_metadata_report_options_exposes_only_the_configuration_contract() -> None:
    """Consumers should import the sorted-report options from its direct owner."""

    from ingestion.sorting.metadata_report import options as sorted_metadata_report_options

    for name in ("DEFAULT_SORTED_MEDIA_URI", "dataclass"):
        assert name not in sorted_metadata_report_options.__dict__
    assert set(sorted_metadata_report_options.__all__) == {"MetadataReportOptions"}


def test_sorted_metadata_report_owners_are_direct_and_bounded() -> None:
    """Complete sorted inspection and adaptation use one bounded report interface."""

    assert importlib.util.find_spec("ingestion.sorted_metadata_report_records") is None
    assert sorted_metadata_report_assembly.__all__ == [
        "build_sorted_metadata_report_from_objects"
    ]
    assert importlib.util.find_spec("ingestion.sorted_metadata_report_builder") is None
    assert "_build_sorted_set_records" not in sorted_metadata_report_assembly.__dict__
    assert (
        "adapt_sorted_set_record_for_validation"
        not in sorted_metadata_report_assembly.__dict__
    )
    for name in (
        "MetadataReportOptions",
        "build_set_records",
        "cached_unsorted_embedded_gps_metadata",
        "metadata_report_files",
        "write_json",
    ):
        assert name not in sorted_metadata_report_assembly.__dict__


def test_load_s3_text_object_uses_configured_aws_cli(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Allow sidecar text loading to use the same AWS CLI path as inventory scans."""

    commands: list[list[str]] = []
    monkeypatch.setenv("MAP_AWS_CLI", "/dagster-home/venv/bin/aws")

    class FakeProc:
        returncode = 0
        stdout = b"sidecar text"

    def fake_run(command: list[str]) -> FakeProc:
        commands.append(command)
        return FakeProc()

    monkeypatch.setattr(
        "ingestion.storage.s3_text_objects._s3_cli.run_aws_cli_bytes", fake_run
    )

    assert (
        load_s3_text_object(
            "ihv-cenic",
            "IHV_UPLOAD/_unsorted/set/file.MRK",
            "https://s3-west.nrp-nautilus.io",
            64_000,
        )
        == "sidecar text"
    )
    assert commands == [
        [
            "/dagster-home/venv/bin/aws",
            "--endpoint-url",
            "https://s3-west.nrp-nautilus.io",
            "s3",
            "cp",
            "s3://ihv-cenic/IHV_UPLOAD/_unsorted/set/file.MRK",
            "-",
        ]
    ]
