"""Regression tests for shared map report media-inspection settings."""

from __future__ import annotations

from argparse import ArgumentParser
from pathlib import Path

from ingestion.media.media_inspection_options import (
    MediaInspectionOptions,
    add_media_inspection_arguments,
)
from ingestion.sorting.sorted_metadata_report_options import MetadataReportOptions
from ingestion.intake.unsorted_intake_options import UnsortedIntakeOptions


def test_shared_cli_arguments_build_media_inspection_options() -> None:
    """Shared CLI registration should preserve every bounded inspection control."""

    parser = ArgumentParser()
    add_media_inspection_arguments(parser)

    options = MediaInspectionOptions.from_cli_namespace(
        parser.parse_args(
            [
                "--parse-embedded-gps",
                "--max-embedded-gps-files-per-set",
                "2",
                "--max-embedded-gps-sets",
                "3",
                "--max-embedded-gps-media-bytes",
                "4000",
                "--embedded-gps-max-points",
                "500",
                "--embedded-gps-sample-every",
                "6",
                "--extract-embedded-gps-with-sidecars",
                "--embedded-gps-cache-root",
                "s3://cache/embedded",
                "--set-report-cache-root",
                "s3://cache/sets",
                "--record-extractor-outputs",
                "--extractor-local-root",
                "/mnt/media",
                "--max-extractor-output-bytes",
                "7000",
            ]
        )
    )

    assert options == MediaInspectionOptions(
        parse_embedded_gps_content=True,
        max_embedded_gps_files_per_set=2,
        max_embedded_gps_sets=3,
        max_embedded_gps_media_bytes=4000,
        embedded_gps_max_points=500,
        embedded_gps_sample_every=6,
        skip_embedded_gps_when_sidecar_points=False,
        embedded_gps_cache_root="s3://cache/embedded",
        set_report_cache_root="s3://cache/sets",
        record_extractor_outputs=True,
        extractor_local_root="/mnt/media",
        max_extractor_output_bytes=7000,
    )


def test_shared_mapping_defaults_match_both_report_contracts() -> None:
    """Missing Dagster fields should retain the established report defaults."""

    shared = MediaInspectionOptions.from_mapping({})

    assert shared == MediaInspectionOptions()
    assert MetadataReportOptions().as_kwargs() == shared.as_kwargs()
    assert UnsortedIntakeOptions().as_kwargs() == shared.as_kwargs()


def test_report_contracts_inherit_the_direct_media_inspection_owner() -> None:
    """Sorted and unsorted options should not redeclare the shared fields."""

    assert issubclass(MetadataReportOptions, MediaInspectionOptions)
    assert issubclass(UnsortedIntakeOptions, MediaInspectionOptions)
    for option_type in (MetadataReportOptions, UnsortedIntakeOptions):
        assert "embedded_gps_sample_every" not in option_type.__dict__
        assert "set_report_cache_root" not in option_type.__dict__


def test_media_inspection_flags_have_one_production_owner() -> None:
    """Prevent CLI and Dagster adapters from restoring parallel settings blocks."""

    owner = Path("ingestion/media/media_inspection_options.py")
    adapter_paths = (
        Path("ingestion/commands/cli_sorted_media_commands.py"),
        Path("ingestion/commands/cli_unsorted_intake_commands.py"),
        Path("ingestion/dagster/dagster_asset_payloads.py"),
    )
    owner_source = owner.read_text(encoding="utf-8")

    for flag in (
        "--embedded-gps-sample-every",
        "--extract-embedded-gps-with-sidecars",
        "--embedded-gps-cache-root",
        "--set-report-cache-root",
    ):
        assert flag in owner_source
        assert all(flag not in path.read_text(encoding="utf-8") for path in adapter_paths)
    assert all(
        'config.get("embedded_gps_sample_every"' not in path.read_text(encoding="utf-8")
        for path in adapter_paths
    )
