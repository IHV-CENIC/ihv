"""Encode and validate deterministic I360 source-metadata attachments.

The MediaSDK processor, filesystem builder, and manifest validation path share
this pure schema owner. File discovery, hashing, JSON I/O, and command parsing
remain in :mod:`map.ingestion.i360_metadata_attachment`.
"""

from __future__ import annotations

import base64
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import gzip
import hashlib
import json
from typing import Any

I360_METADATA_ATTACHMENT_SCHEMA = "org.ihv.i360.source-metadata.v1"
I360_METADATA_ATTACHMENT_ENCODING = "gzip+base64"

_METADATA_TYPE_MARKERS = {
    "accelerometer": "accelerometer",
    "angularvelocity": "gyroscope",
    "exposure": "exposure",
    "gps": "gps",
    "gyro": "gyroscope",
    "magnetometer": "magnetometer",
    "timecode": "timecode",
}


@dataclass(frozen=True)
class I360SourceIdentity:
    """Describe one source file represented by an attachment.

    Attributes:
        file: Source basename recorded in the attachment.
        sha256: Hexadecimal SHA-256 digest of the source bytes.
        size_bytes: Exact source size in bytes.
    """

    file: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class I360NativeStabilization:
    """Carry one named native MediaSDK stabilization payload.

    Attributes:
        file: Stabilization payload basename.
        payload: Complete native payload bytes.
    """

    file: str
    payload: bytes


def encode_i360_metadata_attachment(
    metadata: Any,
    sources: Sequence[I360SourceIdentity],
    stabilization: Sequence[I360NativeStabilization] = (),
) -> dict[str, Any]:
    """Encode complete source metadata and binary stabilization payloads.

    Args:
        metadata: Non-empty ExifTool JSON document list.
        sources: Identities for every source file represented by ``metadata``.
        stabilization: Optional native MediaSDK stabilization payloads.

    Returns:
        Deterministic attachment payload ready for JSON and XMP storage.

    Raises:
        ValueError: If metadata or source identities are empty.
    """
    metadata_documents = validate_i360_source_metadata(metadata)
    if not sources:
        raise ValueError("I360 metadata attachment requires at least one source file")

    payload = json.dumps(
        metadata_documents,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    compressed = gzip.compress(payload, compresslevel=9, mtime=0)
    stabilization_payloads = [_encode_native_stabilization(item) for item in stabilization]
    metadata_types = _metadata_types(metadata_documents)
    if stabilization_payloads:
        metadata_types = sorted({*metadata_types, "stabilization"})
    return {
        "schema": I360_METADATA_ATTACHMENT_SCHEMA,
        "encoding": I360_METADATA_ATTACHMENT_ENCODING,
        "metadata_types": metadata_types,
        "native_stabilization": stabilization_payloads,
        "payload": base64.b64encode(compressed).decode("ascii"),
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "source_count": len(sources),
        "sources": [
            {
                "file": source.file,
                "sha256": source.sha256,
                "size_bytes": source.size_bytes,
            }
            for source in sources
        ],
        "uncompressed_bytes": len(payload),
        "compressed_bytes": len(compressed),
    }


def validate_i360_source_metadata(metadata: Any) -> list[Any]:
    """Return non-empty ExifTool metadata documents or reject their shape.

    Args:
        metadata: Parsed ExifTool JSON value.

    Returns:
        The original non-empty metadata document list.

    Raises:
        ValueError: If ``metadata`` is not a non-empty list.
    """
    if not isinstance(metadata, list) or not metadata:
        raise ValueError("I360 source metadata must be a non-empty JSON list")
    return metadata


def decode_i360_metadata_attachment(attachment: Mapping[str, Any]) -> list[Any]:
    """Decode and validate an I360 metadata attachment payload.

    Args:
        attachment: Attachment mapping read from JSON or the MP4 XMP field.

    Returns:
        Complete decoded ExifTool metadata documents.

    Raises:
        ValueError: If schema, encoding, payload, digest, summaries, or native
            stabilization data do not match the attachment contract.
    """
    _validate_attachment_header(attachment)
    metadata = _decode_metadata_payload(attachment)
    stabilization = _validated_stabilization(attachment)
    metadata_types = _metadata_types(metadata)
    if stabilization:
        metadata_types = sorted({*metadata_types, "stabilization"})
    if attachment.get("metadata_types") != metadata_types:
        raise ValueError("I360 metadata attachment type summary mismatch")
    _validate_source_summary(attachment)
    return metadata


def verify_i360_metadata_readback(
    attachment: Mapping[str, Any],
    readback: Mapping[str, Any],
) -> None:
    """Require an MP4 XMP readback payload to match a valid attachment.

    Args:
        attachment: Original attachment written to the MP4.
        readback: Attachment read back from the MP4 XMP description.

    Raises:
        ValueError: If the original is invalid or the readback differs.
    """
    decode_i360_metadata_attachment(attachment)
    if dict(readback) != dict(attachment):
        raise ValueError("MP4 I360 metadata attachment readback mismatch")


def _validate_attachment_header(attachment: Mapping[str, Any]) -> None:
    """Validate the attachment schema and encoding markers."""
    if attachment.get("schema") != I360_METADATA_ATTACHMENT_SCHEMA:
        raise ValueError("invalid I360 metadata attachment schema")
    if attachment.get("encoding") != I360_METADATA_ATTACHMENT_ENCODING:
        raise ValueError("invalid I360 metadata attachment encoding")


def _decode_metadata_payload(attachment: Mapping[str, Any]) -> list[Any]:
    """Decode the compressed metadata and validate its digest and shape."""
    try:
        compressed = base64.b64decode(str(attachment["payload"]), validate=True)
        payload = gzip.decompress(compressed)
    except (KeyError, ValueError, gzip.BadGzipFile) as error:
        raise ValueError("invalid I360 metadata attachment payload") from error
    if hashlib.sha256(payload).hexdigest() != attachment.get("payload_sha256"):
        raise ValueError("I360 metadata attachment payload digest mismatch")
    metadata = json.loads(payload)
    if not isinstance(metadata, list) or not metadata:
        raise ValueError("decoded I360 metadata attachment must be a non-empty list")
    return metadata


def _validated_stabilization(attachment: Mapping[str, Any]) -> list[Any]:
    """Validate and return the native stabilization summary list."""
    stabilization = attachment.get("native_stabilization")
    if not isinstance(stabilization, list):
        raise ValueError("I360 metadata attachment stabilization summary is invalid")
    for item in stabilization:
        _decode_native_stabilization(item)
    return stabilization


def _validate_source_summary(attachment: Mapping[str, Any]) -> None:
    """Require source count and source-summary list length to agree."""
    sources = attachment.get("sources")
    if not isinstance(sources, list) or attachment.get("source_count") != len(sources):
        raise ValueError("I360 metadata attachment source summary mismatch")


def _metadata_types(value: Any) -> list[str]:
    """Return named telemetry categories represented in nested ExifTool metadata."""
    found: set[str] = set()

    def visit(item: Any) -> None:
        if isinstance(item, Mapping):
            for key, nested in item.items():
                lowered = str(key).lower()
                for marker, metadata_type in _METADATA_TYPE_MARKERS.items():
                    if marker in lowered:
                        found.add(metadata_type)
                visit(nested)
        elif isinstance(item, Sequence) and not isinstance(item, (str, bytes)):
            for nested in item:
                visit(nested)

    visit(value)
    return sorted(found)


def _encode_native_stabilization(item: I360NativeStabilization) -> dict[str, Any]:
    """Encode one deterministic compressed native stabilization payload."""
    compressed = gzip.compress(item.payload, compresslevel=9, mtime=0)
    return {
        "file": item.file,
        "encoding": I360_METADATA_ATTACHMENT_ENCODING,
        "payload": base64.b64encode(compressed).decode("ascii"),
        "sha256": hashlib.sha256(item.payload).hexdigest(),
        "size_bytes": len(item.payload),
        "compressed_bytes": len(compressed),
    }


def _decode_native_stabilization(item: Any) -> bytes:
    """Decode and validate one native MediaSDK stabilization payload."""
    if (
        not isinstance(item, Mapping)
        or item.get("encoding") != I360_METADATA_ATTACHMENT_ENCODING
    ):
        raise ValueError("invalid I360 native stabilization attachment")
    try:
        payload = gzip.decompress(base64.b64decode(str(item["payload"]), validate=True))
    except (KeyError, ValueError, gzip.BadGzipFile) as error:
        raise ValueError("invalid I360 native stabilization payload") from error
    if hashlib.sha256(payload).hexdigest() != item.get("sha256"):
        raise ValueError("I360 native stabilization payload digest mismatch")
    if len(payload) != item.get("size_bytes"):
        raise ValueError("I360 native stabilization payload size mismatch")
    return payload


__all__ = [
    "I360_METADATA_ATTACHMENT_ENCODING",
    "I360_METADATA_ATTACHMENT_SCHEMA",
    "I360NativeStabilization",
    "I360SourceIdentity",
    "decode_i360_metadata_attachment",
    "encode_i360_metadata_attachment",
    "validate_i360_source_metadata",
    "verify_i360_metadata_readback",
]
