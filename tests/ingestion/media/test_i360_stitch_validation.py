"""Exercise the packaged I360 output validator with bounded file hashing."""

import hashlib
import json
from pathlib import Path
import sys

import pytest

from ingestion.media import i360_stitch_validation


def test_stitch_validator_streams_output_digest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Hash a multi-chunk output without a whole-file read and retain its manifest fields."""

    output = tmp_path / "stabilized.mp4"
    contents = b"stitched-output" * 200_000
    output.write_bytes(contents)
    (tmp_path / "stabilized.ffprobe.json").write_text(
        json.dumps({"streams": [{"codec_type": "video", "width": 3840, "height": 1920}]}),
        encoding="utf-8",
    )
    attachment = {"payload": "opaque", "native_stabilization": [], "source_count": 2}
    (tmp_path / "stabilized.telemetry-attachment.json").write_text(
        json.dumps(attachment), encoding="utf-8"
    )
    (tmp_path / "source-groups.tsv").write_text(
        "segment-001\t/source/lens_00.insv\t/source/lens_10.insv\n", encoding="utf-8"
    )
    monkeypatch.setattr(
        i360_stitch_validation,
        "decode_i360_metadata_attachment",
        lambda value: [{}, {}] if value == attachment else [],
    )

    def reject_whole_file_read(path: Path) -> bytes:
        raise AssertionError(f"whole-file read: {path}")

    monkeypatch.setattr(Path, "read_bytes", reject_whole_file_read)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "validator",
            str(tmp_path),
            str(output),
            "dataset",
            "/source/lens_00.insv",
            "/source/lens_10.insv",
        ],
    )
    i360_stitch_validation.main()
    manifest = json.loads((tmp_path / "stabilized.validation.json").read_text())
    assert manifest == {
        "dataset_id": "dataset",
        "output": "stabilized.mp4",
        "projection": "equirectangular",
        "stabilization": "gyro",
        "metadata_policy": "attach_all_available_source_metadata_to_stitched_mp4",
        "metadata_attachment": {"native_stabilization": [], "source_count": 2},
        "segment_count": 1,
        "source_file_count": 2,
        "source_files": ["lens_00.insv", "lens_10.insv"],
        "source_groups": [
            {"segment": "segment-001", "inputs": ["lens_00.insv", "lens_10.insv"]}
        ],
        "sha256": hashlib.sha256(contents).hexdigest(),
        "status": "validated",
        "video_size": [3840, 1920],
    }


@pytest.mark.parametrize(
    "streams,source_count,message",
    [
        ([], 2, "stitched output has no video stream"),
        (
            [{"codec_type": "video", "width": 0, "height": 1920}],
            2,
            "stitched output is not equirectangular-like: 0x1920",
        ),
        (
            [{"codec_type": "video", "width": 1920, "height": 1920}],
            2,
            "stitched output is not equirectangular-like: 1920x1920",
        ),
        (
            [{"codec_type": "video", "width": 3840, "height": 1920}],
            1,
            "I360 metadata attachment source count does not match inputs",
        ),
    ],
    ids=["no-video", "zero-width", "projection", "source-count"],
)
def test_stitch_validator_rejects_invalid_evidence_before_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    streams: list[dict[str, object]],
    source_count: int,
    message: str,
) -> None:
    """Reject invalid video or attachment evidence before publishing a validation manifest."""

    (tmp_path / "stabilized.ffprobe.json").write_text(json.dumps({"streams": streams}))
    (tmp_path / "stabilized.telemetry-attachment.json").write_text("{}")
    monkeypatch.setattr(
        i360_stitch_validation,
        "decode_i360_metadata_attachment",
        lambda _attachment: [{} for _ in range(source_count)],
    )
    with pytest.raises(SystemExit) as error:
        i360_stitch_validation.validate_stitched_output(
            tmp_path, tmp_path / "absent.mp4", "dataset", ["one.insv", "two.insv"]
        )
    assert str(error.value) == message
    assert not (tmp_path / "stabilized.validation.json").exists()
