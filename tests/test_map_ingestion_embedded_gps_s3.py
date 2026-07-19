"""Tests for S3 embedded GPS media loading helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path

from map.ingestion import embedded_gps_s3
from map.ingestion.altitude_samples import AltitudeSample
from map.ingestion.embedded_gps_s3 import (
    load_s3_embedded_gps_metadata,
    load_s3_embedded_gps_metadata_batch,
)


def test_load_s3_embedded_gps_metadata_passes_sample_density(
    monkeypatch,
) -> None:
    """S3 embedded extraction should preserve the requested GPS sample density."""

    seen: dict[str, object] = {}

    def fake_run(command, *, check, capture_output, text):
        seen["download_command"] = command
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    def fake_extract(local_path, *, sample_every, max_points):
        seen["local_path_suffix"] = Path(local_path).suffix
        seen["sample_every"] = sample_every
        seen["max_points"] = max_points
        return {"points": [(-122.4001, 38.5001)], "altitude_samples": [AltitudeSample(31.2)]}

    monkeypatch.setattr("map.ingestion.s3_cli.subprocess.run", fake_run)
    monkeypatch.setattr(
        "map.ingestion.embedded_gps_local.extract_local_embedded_gps_metadata",
        fake_extract,
    )
    metadata = load_s3_embedded_gps_metadata(
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/video.mp4",
        "https://s3-west.nrp-nautilus.io",
        90,
        sample_every=1,
    )

    assert metadata["points"] == [(-122.4001, 38.5001)]
    assert seen["sample_every"] == 1
    assert seen["max_points"] == 90
    assert seen["local_path_suffix"] == ".mp4"


def test_load_s3_embedded_gps_metadata_batch_batches_local_exiftool(
    monkeypatch,
) -> None:
    """Batched S3 extraction should download many files but batch local parsing."""

    keys = [
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/DJI_001/image.JPG",
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/DJI_001/video.MP4",
    ]
    commands: list[list[str]] = []
    batch_sizes: list[int] = []

    def fake_run(command, *, check, capture_output, text):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    def fake_batch(local_paths, *, sample_every, max_points):
        batch_sizes.append(len(local_paths))
        return {
            str(local_path): {
                "points": [(-122.4001 - index / 10000, 38.5001 + index / 10000)],
                "altitude_samples": [AltitudeSample(30.0 + index)],
            }
            for index, local_path in enumerate(local_paths)
        }

    monkeypatch.setattr("map.ingestion.s3_cli.subprocess.run", fake_run)
    monkeypatch.setattr(
        "map.ingestion.embedded_gps_local.extract_local_embedded_gps_metadata_batch",
        fake_batch,
    )

    metadata = load_s3_embedded_gps_metadata_batch(
        "ihv-cenic",
        keys,
        "https://s3-west.nrp-nautilus.io",
        90,
        sample_every=1,
    )

    assert sorted(metadata) == keys
    assert all(metadata[key]["points"] for key in keys)
    assert [command[1] for command in commands] == ["--endpoint-url", "--endpoint-url"]
    assert commands[0][3:5] == ["s3api", "get-object"]
    assert commands[1][3:5] == ["s3", "cp"]
    assert commands[1][5] == f"s3://ihv-cenic/{keys[1]}"
    assert batch_sizes == [1, 1]


def test_load_s3_embedded_gps_metadata_uses_image_header_range(
    monkeypatch,
) -> None:
    """Still images should try bounded S3 range reads before full downloads."""

    seen: dict[str, object] = {}

    def fake_run(command, *, check, capture_output, text):
        seen["download_command"] = command
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    def fake_extract(local_path, *, sample_every, max_points):
        seen["local_path_name"] = Path(local_path).name
        return {"points": [(-122.4001, 38.5001)], "altitude_samples": [AltitudeSample(31.2)]}

    monkeypatch.setattr("map.ingestion.s3_cli.subprocess.run", fake_run)
    monkeypatch.setattr(
        "map.ingestion.embedded_gps_local.extract_local_embedded_gps_metadata",
        fake_extract,
    )

    metadata = load_s3_embedded_gps_metadata(
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/DJI_001/image.JPG",
        "https://s3-west.nrp-nautilus.io",
        90,
    )

    assert metadata["points"] == [(-122.4001, 38.5001)]
    assert seen["local_path_name"] == "media-range.JPG"
    assert seen["download_command"][1:] == [
        "--endpoint-url",
        "https://s3-west.nrp-nautilus.io",
        "s3api",
        "get-object",
        "--bucket",
        "ihv-cenic",
        "--key",
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/DJI_001/image.JPG",
        "--range",
        "bytes=0-4194303",
        seen["download_command"][-1],
    ]


def test_load_s3_embedded_gps_metadata_falls_back_after_empty_image_range(
    monkeypatch,
) -> None:
    """Still images should fall back to full download when range metadata is empty."""

    commands: list[list[str]] = []
    extracted_paths: list[str] = []

    def fake_run(command, *, check, capture_output, text):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    def fake_extract(local_path, *, sample_every, max_points):
        extracted_paths.append(Path(local_path).name)
        if len(extracted_paths) == 1:
            return {"points": [], "altitude_samples": []}
        return {"points": [(-122.4001, 38.5001)], "altitude_samples": [AltitudeSample(31.2)]}

    monkeypatch.setattr("map.ingestion.s3_cli.subprocess.run", fake_run)
    monkeypatch.setattr(
        "map.ingestion.embedded_gps_local.extract_local_embedded_gps_metadata",
        fake_extract,
    )
    monkeypatch.setenv("MAP_AWS_CLI", "aws")

    metadata = load_s3_embedded_gps_metadata(
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/DJI_001/image.JPG",
        None,
        90,
    )

    assert metadata["points"] == [(-122.4001, 38.5001)]
    assert [command[0] for command in commands] == ["aws", "aws"]
    assert commands[0][1:4] == ["s3api", "get-object", "--bucket"]
    assert commands[1][1:3] == ["s3", "cp"]
    assert extracted_paths == ["media-range.JPG", "media.JPG"]


def test_s3_loader_does_not_reexport_local_extraction_helpers() -> None:
    """The S3 loader should expose only its own download and extraction entrypoints."""

    assert "extract_local_embedded_gps_metadata" not in embedded_gps_s3.__dict__
    assert "extract_local_embedded_gps_metadata_batch" not in embedded_gps_s3.__dict__
    assert "VIDEO_EXTENSIONS" not in embedded_gps_s3.__dict__
    assert "load_s3_embedded_gps_points" not in embedded_gps_s3.__dict__
    assert "load_s3_embedded_gps_points_batch" not in embedded_gps_s3.__dict__
    assert set(embedded_gps_s3.__all__) == {
        "load_s3_embedded_gps_metadata",
        "load_s3_embedded_gps_metadata_batch",
    }
