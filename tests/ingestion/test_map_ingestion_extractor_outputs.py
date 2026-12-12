"""Tests for optional metadata extractor output recording."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from ingestion.media.extractor import object_recording as extractor_object_recording
from ingestion.media.extractor import output_summary as extractor_output_summary_owner
from ingestion.media.extractor import recording as extractor_recording
from ingestion.media.extractor import recording_config as extractor_recording_config
from ingestion.media.extractor.output_summary import extractor_output_summary
from ingestion.media.extractor.object_recording import extractor_outputs_for_key
from ingestion.media.extractor.recording import attach_extractor_outputs
from ingestion.media.extractor.recording_config import (
    ExtractorOutputConfig,
    build_extractor_output_config,
)
from ingestion.media.extractor.requirements import (
    extraction_requirements,
    required_extractor_packages,
    required_tools,
)
from tests.support.subprocess_test_support import RecordingTextCommandRunner


def test_extractor_recording_and_execution_have_direct_owners() -> None:
    """Keep complete object execution and shared config separate from report attachment."""

    root = Path(__file__).resolve().parents[2]

    assert not (root / "ingestion/extractor_execution.py").exists()
    assert not (root / "ingestion/extractor_execution_contracts.py").exists()
    assert "ExtractorExecutionConfig" not in extractor_recording_config.__dict__
    assert extractor_output_summary_owner.__all__ == ["extractor_output_summary"]
    for name in ("Any", "Mapping", "Sequence"):
        assert name not in extractor_output_summary_owner.__dict__
    recording_config_names = {
        "ExtractorOutputConfig",
        "ExtractorRunner",
        "RasterioReader",
        "S3ObjectMaterializer",
        "build_extractor_output_config",
    }
    assert set(extractor_recording_config.__all__) == recording_config_names
    assert recording_config_names.isdisjoint(extractor_recording.__dict__)
    assert extractor_object_recording.__all__ == ["extractor_outputs_for_key"]
    assert "extractor_outputs_for_key" not in extractor_recording.__dict__
    assert extractor_recording.__all__ == ["attach_extractor_outputs"]
    assert "attach_extractor_outputs" not in extractor_object_recording.__dict__
    for name in ("Any", "Iterator", "Mapping", "Path", "Sequence", "tempfile"):
        assert name not in extractor_object_recording.__dict__
    for name in ("Callable", "Path", "dataclass"):
        assert name not in extractor_recording_config.__dict__
    assert not (root / "ingestion/extractor_outputs.py").exists()


def test_build_extractor_output_config_normalizes_local_root(tmp_path: Path) -> None:
    """Ingestion options should share one extractor-output config builder."""

    runner = RecordingTextCommandRunner()

    def fake_rasterio_reader(path: Path) -> dict[str, Any]:
        return {"path": path.name}

    config = build_extractor_output_config(
        enabled=True,
        local_root=str(tmp_path),
        max_output_bytes=12,
        runner=runner,
        rasterio_reader=fake_rasterio_reader,
    )

    assert config.enabled is True
    assert config.local_root == tmp_path
    assert config.max_output_bytes == 12
    assert config.runner is runner
    assert config.rasterio_reader is fake_rasterio_reader


def test_required_extractor_summaries_deduplicate_tools_and_packages() -> None:
    """Extractor planning summaries should be shared by sorted and unsorted reports."""

    files = [
        {
            "extraction_requirements": [
                {"tool": "exiftool", "package": "exiftool"},
                {"tool": "sidecar_parser", "package": "python"},
            ]
        },
        {
            "extraction_requirements": [
                {"tool": "ffprobe", "package": "ffmpeg"},
                {"tool": "exiftool", "package": "exiftool"},
            ]
        },
        {"extraction_requirements": [{"tool": "rasterio", "package": "rasterio"}]},
        {"extraction_requirements": []},
    ]

    assert required_tools(files) == [
        "exiftool",
        "ffprobe",
        "rasterio",
        "sidecar_parser",
    ]
    assert required_extractor_packages(files) == ["exiftool", "ffmpeg", "rasterio"]


def test_extractor_outputs_record_external_and_rasterio_metadata(tmp_path: Path) -> None:
    """Enabled extractor recording captures ExifTool, ffprobe, GDAL, and Rasterio outputs."""

    tif_key = "IHV/SORTED/BLOCKS/CREEK/2026-01-01/m3m/DJI_001/image.TIF"
    video_key = "IHV/SORTED/BLOCKS/CREEK/2026-01-01/i360/VID_001/video.insv"
    for key in (tif_key, video_key):
        local_path = tmp_path / key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text("fixture", encoding="utf-8")

    commands: list[list[str]] = []

    def fake_runner(command: list[str]) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        payloads = {
            "exiftool": [{"SourceFile": command[-1], "CameraModel": "fixture"}],
            "ffprobe": {"format": {"duration": "12.3"}, "streams": []},
            "gdalinfo": {"driverShortName": "GTiff", "size": [10, 20]},
        }
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(payloads[command[0]]),
            stderr="",
        )

    def fake_rasterio_reader(path: Path) -> dict[str, Any]:
        return {"crs": "EPSG:4326", "width": 10, "path": path.name}

    config = ExtractorOutputConfig(
        enabled=True,
        local_root=tmp_path,
        runner=fake_runner,
        rasterio_reader=fake_rasterio_reader,
    )

    tif_outputs = extractor_outputs_for_key(
        tif_key,
        extraction_requirements(".tif", "media"),
        config,
    )
    video_outputs = extractor_outputs_for_key(
        video_key,
        extraction_requirements(".insv", "media"),
        config,
    )

    outputs = tif_outputs + video_outputs
    assert [item["tool"] for item in outputs] == [
        "exiftool",
        "gdalinfo",
        "rasterio",
        "exiftool",
        "ffprobe",
    ]
    assert {item["status"] for item in outputs} == {"succeeded"}
    assert tif_outputs[0]["stdout"][0]["CameraModel"] == "fixture"
    assert tif_outputs[1]["stdout"]["driverShortName"] == "GTiff"
    assert tif_outputs[2]["metadata"]["crs"] == "EPSG:4326"
    assert video_outputs[1]["stdout"]["format"]["duration"] == "12.3"
    assert [command[0] for command in commands] == [
        "exiftool",
        "gdalinfo",
        "exiftool",
        "ffprobe",
    ]
    assert extractor_output_summary([{"extractor_outputs": outputs}]) == {
        "by_status": {"succeeded": 5},
        "by_tool": {
            "exiftool": {"succeeded": 2},
            "ffprobe": {"succeeded": 1},
            "gdalinfo": {"succeeded": 1},
            "rasterio": {"succeeded": 1},
        },
        "output_count": 5,
    }


def test_attach_extractor_outputs_processes_only_eligible_files(tmp_path: Path) -> None:
    """Parallel attachment keeps eligible-file order and leaves sidecars untouched."""

    key = "IHV_UPLOAD/_unsorted/M3M/DJI_001/DJI_001.JPG"
    local_path = tmp_path / key
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_text("fixture", encoding="utf-8")
    runner = RecordingTextCommandRunner(stdout="{}")

    files: list[dict[str, Any]] = [
        {
            "key": key,
            "size": 7,
            "extraction_requirements": [{"tool": "exiftool", "package": "exiftool"}],
        },
        {"key": "IHV_UPLOAD/_unsorted/M3M/DJI_001/DJI_001.SRT", "size": 1},
    ]

    attach_extractor_outputs(
        "ihv-cenic",
        files,
        config=ExtractorOutputConfig(enabled=True, local_root=tmp_path, runner=runner),
        workers=2,
    )

    assert [call.args for call in runner.calls] == [["exiftool", "-json", str(local_path)]]
    assert files[0]["extractor_outputs"] == [
        {
            "command": ["exiftool", "-json", str(local_path)],
            "package": "exiftool",
            "return_code": 0,
            "status": "succeeded",
            "stderr": None,
            "stdout": {},
            "tool": "exiftool",
        }
    ]
    assert "extractor_outputs" not in files[1]


def test_extractor_outputs_skip_when_disabled_or_unmounted() -> None:
    """Recording stays inert by default and reports skipped records without a local root."""

    requirements = extraction_requirements(".jpg", "media")
    assert (
        extractor_outputs_for_key(
            "IHV/SORTED/BLOCKS/CREEK/image.JPG",
            requirements,
            ExtractorOutputConfig(enabled=False),
        )
        == []
    )

    outputs = extractor_outputs_for_key(
        "IHV/SORTED/BLOCKS/CREEK/image.JPG",
        requirements,
        ExtractorOutputConfig(enabled=True),
    )

    assert outputs == [
        {
            "package": "exiftool",
            "reason": "extractor_local_root is not configured",
            "status": "skipped",
            "tool": "exiftool",
        }
    ]


def test_extractor_outputs_materialize_s3_inputs_and_remove_them_afterwards(
    tmp_path: Path,
) -> None:
    """An opt-in S3 temporary root should replace a missing FUSE-style mount."""

    calls: list[tuple[str, str, Path, str | None]] = []
    runner = RecordingTextCommandRunner(stdout="[]")

    def materializer(
        bucket: str,
        key: str,
        destination: Path,
        endpoint_url: str | None,
    ) -> None:
        calls.append((bucket, key, destination, endpoint_url))
        destination.write_text("fixture", encoding="utf-8")

    temp_root = tmp_path / "extractor-temp"
    outputs = extractor_outputs_for_key(
        "IHV/SORTED/BLOCKS/H4/image.JPG",
        extraction_requirements(".jpg", "media"),
        build_extractor_output_config(
            enabled=True,
            local_root=None,
            s3_temp_root=temp_root,
            endpoint_url="https://s3.example.invalid",
            runner=runner,
            s3_materializer=materializer,
        ),
        bucket="ihv-cenic",
        size=7,
    )

    assert calls[0][:2] == (
        "ihv-cenic",
        "IHV/SORTED/BLOCKS/H4/image.JPG",
    )
    assert calls[0][3] == "https://s3.example.invalid"
    assert runner.calls[0].args[0:2] == ["exiftool", "-json"]
    assert outputs[0]["input_source"] == "s3_temporary_download"
    assert list(temp_root.iterdir()) == []


def test_extractor_outputs_skip_s3_inputs_above_the_configured_limit(tmp_path: Path) -> None:
    """The temporary extractor path must reject oversized objects before download."""

    outputs = extractor_outputs_for_key(
        "IHV/SORTED/BLOCKS/H4/image.JPG",
        extraction_requirements(".jpg", "media"),
        build_extractor_output_config(
            enabled=True,
            local_root=None,
            s3_temp_root=tmp_path,
            max_input_bytes=10,
        ),
        bucket="ihv-cenic",
        size=11,
    )

    assert outputs == [
        {
            "package": "exiftool",
            "reason": "object exceeds max_extractor_input_bytes=10",
            "status": "skipped",
            "tool": "exiftool",
        }
    ]


def test_extractor_outputs_record_missing_tool_failure(tmp_path: Path) -> None:
    """Missing extractor binaries should be report data, not report-build crashes."""

    key = "IHV/SORTED/BLOCKS/CREEK/image.JPG"
    local_path = tmp_path / key
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_text("fixture", encoding="utf-8")

    def missing_runner(command: list[str]) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError(f"missing {command[0]}")

    outputs = extractor_outputs_for_key(
        key,
        extraction_requirements(".jpg", "media"),
        ExtractorOutputConfig(
            enabled=True,
            local_root=tmp_path,
            runner=missing_runner,
        ),
    )

    assert outputs == [
        {
            "command": ["exiftool", "-json", str(local_path)],
            "local_path": str(local_path),
            "package": "exiftool",
            "reason": "missing exiftool",
            "status": "failed",
            "tool": "exiftool",
        }
    ]


@pytest.mark.parametrize(
    "stdout,limit,expected",
    [
        (None, 3, None),
        ("", 3, None),
        ("[]", 1, "["),
        ('{"ok":1}', 0, {"ok": 1}),
        ('{"ok":1}', -1, {"ok": 1}),
        ("éX", 1, "�"),
        ("éX", 2, "é"),
        ("éX", 3, "éX"),
        (b"\xffX", 1, "�"),
        (b"false", 99, False),
    ],
)
def test_complete_extraction_bounds_utf8_before_json_decode(tmp_path, stdout, limit, expected):
    """Preserve Unicode boundaries, empty streams, unlimited output, and JSON scalars."""
    (tmp_path / "input.jpg").write_text("source")

    def runner(command):
        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr=None)

    result = extractor_outputs_for_key(
        "input.jpg",
        [{"tool": "exiftool"}],
        ExtractorOutputConfig(
            enabled=True, local_root=tmp_path, max_output_bytes=limit, runner=runner
        ),
    )
    assert result[0]["stdout"] == expected
    assert result[0]["stderr"] is None
    assert (tmp_path / "input.jpg").read_text() == "source"


@pytest.mark.parametrize("error_type", [OSError, ValueError])
def test_materializer_failures_remove_temporary_inputs(tmp_path, error_type):
    """Normalize download I/O failures, propagate other errors, and clean both attempts."""

    def materializer(bucket, key, destination, endpoint):
        destination.write_text("partial download")
        raise error_type("download failed")

    config = ExtractorOutputConfig(
        enabled=True, s3_temp_root=tmp_path, s3_materializer=materializer
    )
    if error_type is ValueError:
        with pytest.raises(ValueError, match="download failed"):
            extractor_outputs_for_key(
                "input.jpg", [{"tool": "exiftool"}], config, bucket="test"
            )
    else:
        result = extractor_outputs_for_key(
            "input.jpg", [{"tool": "exiftool"}], config, bucket="test"
        )
        assert result == [
            {
                "tool": "exiftool",
                "package": "",
                "status": "failed",
                "reason": "S3 materialization failed: download failed",
            }
        ]
    assert list(tmp_path.iterdir()) == []
