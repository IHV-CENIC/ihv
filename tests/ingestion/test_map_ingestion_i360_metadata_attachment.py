"""Tests for verifiable I360 source-metadata attachments."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingestion.media import i360_metadata_attachment as attachment_runtime
from ingestion.media import i360_metadata_attachment_contracts as attachment_contracts
from ingestion.media import i360_metadata_attachment_decoder as attachment_decoder
from ingestion.media import i360_metadata_attachment_encoder as attachment_encoder
from ingestion.media.i360_metadata_attachment import build_i360_metadata_attachment
from ingestion.media.i360_metadata_attachment_contracts import (
    I360_METADATA_ATTACHMENT_SCHEMA,
)
from ingestion.media.i360_metadata_attachment_decoder import (
    decode_i360_metadata_attachment,
    verify_i360_metadata_readback,
)
from common.io import file_hashes


def test_i360_metadata_attachment_round_trips_all_source_metadata(
    tmp_path: Path,
) -> None:
    """The compact XMP payload retains complete ExifTool documents and source identity."""

    source = tmp_path / "VID_20250926_115010_00_004.insv"
    source.write_bytes(b"insv-source")
    stabilization = tmp_path / "segment-001.mp4.stab"
    stabilization.write_bytes(b"native-stabilization")
    metadata = [
        {
            "SourceFile": str(source),
            "Doc1:Accelerometer": "-0.405 -0.953 -0.01",
            "Doc1:GPSLatitude": 38.5,
            "Doc1:GPSLongitude": -121.7,
            "Doc1:TimeCode": 59317.468,
        }
    ]

    attachment = build_i360_metadata_attachment(metadata, [source], [stabilization])

    assert attachment["schema"] == I360_METADATA_ATTACHMENT_SCHEMA
    assert attachment["metadata_types"] == [
        "accelerometer",
        "gps",
        "stabilization",
        "timecode",
    ]
    assert attachment["source_count"] == 1
    assert attachment["sources"] == [
        {
            "file": source.name,
            "sha256": "ddc362c2ef3421dc645b04020343b985042bde84d3068d0f26134b3b680f441e",
            "size_bytes": 11,
        }
    ]
    assert attachment["native_stabilization"][0]["file"] == stabilization.name
    assert attachment["native_stabilization"][0]["size_bytes"] == 20
    assert decode_i360_metadata_attachment(attachment) == metadata
    verify_i360_metadata_readback(attachment, attachment)


def test_i360_metadata_attachment_rejects_tampered_payload(tmp_path: Path) -> None:
    """Attachment verification fails when its encoded metadata changes."""

    source = tmp_path / "source.insv"
    source.write_bytes(b"source")
    attachment = build_i360_metadata_attachment(
        [{"Doc1:AngularVelocity": "0.1 0.2 0.3"}],
        [source],
    )
    attachment["payload_sha256"] = "0" * 64

    with pytest.raises(ValueError, match="digest mismatch"):
        decode_i360_metadata_attachment(attachment)


def test_i360_metadata_attachment_owners_are_direct_and_retired_codec_is_absent() -> None:
    """Keep orchestration, contracts, encoding, and decoding directly owned."""
    assert attachment_runtime.__all__ == ["build_i360_metadata_attachment", "main"]
    assert attachment_runtime._sha256_file is file_hashes.sha256_file
    assert "hashlib" not in attachment_runtime.__dict__
    assert set(attachment_contracts.__all__) == {
        "I360_METADATA_ATTACHMENT_ENCODING",
        "I360_METADATA_ATTACHMENT_SCHEMA",
        "I360NativeStabilization",
        "I360SourceIdentity",
        "summarize_i360_metadata_types",
        "validate_i360_source_metadata",
    }
    assert attachment_encoder.__all__ == ["encode_i360_metadata_attachment"]
    assert attachment_decoder.__all__ == [
        "decode_i360_metadata_attachment",
        "verify_i360_metadata_readback",
    ]
    for owner in (attachment_contracts, attachment_encoder, attachment_decoder):
        for name in owner.__all__:
            assert name not in attachment_runtime.__dict__
    assert (
        not Path(attachment_runtime.__file__)
        .with_name("i360_metadata_attachment_codec.py")
        .exists()
    )


def test_i360_metadata_attachment_rejects_metadata_before_source_io(tmp_path: Path) -> None:
    """Preserve fail-fast metadata validation before filesystem access."""
    missing_source = tmp_path / "missing.insv"

    with pytest.raises(ValueError, match="non-empty JSON list"):
        build_i360_metadata_attachment({}, [missing_source])
