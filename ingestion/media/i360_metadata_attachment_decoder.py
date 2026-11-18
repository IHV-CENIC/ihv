"""Decode and validate I360 source-metadata attachments."""

from __future__ import annotations

import base64
from collections.abc import Mapping
import gzip
import hashlib
import json
from typing import Any

from ingestion.media.i360_metadata_attachment_contracts import (
    I360_METADATA_ATTACHMENT_ENCODING,
    I360_METADATA_ATTACHMENT_SCHEMA,
    summarize_i360_metadata_types,
)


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
    metadata_types = summarize_i360_metadata_types(metadata)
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
    "decode_i360_metadata_attachment",
    "verify_i360_metadata_readback",
]
