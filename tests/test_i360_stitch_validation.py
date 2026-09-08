"""Exercise the generated I360 output validator with bounded file hashing."""

import hashlib
import json
from pathlib import Path
import sys

import pytest

from map.ingestion import i360_metadata_attachment_decoder
from map.ingestion.i360_stitch_process_scripts import build_stitch_process_script


def test_generated_stitch_validator_streams_output_digest(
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
        i360_metadata_attachment_decoder,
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
    script = build_stitch_process_script({}, job_id="job", workdir="/work")
    validator = script.rsplit("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
    exec(compile(validator, "<generated I360 validator>", "exec"), {})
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
