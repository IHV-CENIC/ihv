"""Tests for verifiable I360 source-metadata attachments."""

from __future__ import annotations

from pathlib import Path

import pytest

from map.ingestion import i360_metadata_attachment as attachment_runtime
from map.ingestion import i360_metadata_attachment_codec as attachment_codec
from map.ingestion.i360_metadata_attachment import build_i360_metadata_attachment
from map.ingestion.i360_metadata_attachment_codec import (
    I360_METADATA_ATTACHMENT_SCHEMA,
    decode_i360_metadata_attachment,
    verify_i360_metadata_readback,
)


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


def test_i360_metadata_attachment_owners_do_not_forward_codec_policy() -> None:
    """Keep filesystem orchestration separate from the pure codec surface."""
    assert attachment_runtime.__all__ == ["build_i360_metadata_attachment", "main"]
    assert set(attachment_codec.__all__) == {
        "I360_METADATA_ATTACHMENT_ENCODING",
        "I360_METADATA_ATTACHMENT_SCHEMA",
        "I360NativeStabilization",
        "I360SourceIdentity",
        "decode_i360_metadata_attachment",
        "encode_i360_metadata_attachment",
        "validate_i360_source_metadata",
        "verify_i360_metadata_readback",
    }
    for name in attachment_codec.__all__:
        assert name not in attachment_runtime.__dict__


def test_i360_metadata_attachment_rejects_metadata_before_source_io(tmp_path: Path) -> None:
    """Preserve fail-fast metadata validation before filesystem access."""
    missing_source = tmp_path / "missing.insv"

    with pytest.raises(ValueError, match="non-empty JSON list"):
        build_i360_metadata_attachment({}, [missing_source])
