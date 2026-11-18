"""Encode deterministic I360 source-metadata attachments."""

from __future__ import annotations

import base64
from collections.abc import Sequence
import gzip
import hashlib
import json
from typing import Any

from ingestion.media.i360_metadata_attachment_contracts import (
    I360_METADATA_ATTACHMENT_ENCODING,
    I360_METADATA_ATTACHMENT_SCHEMA,
    I360NativeStabilization,
    I360SourceIdentity,
    summarize_i360_metadata_types,
    validate_i360_source_metadata,
)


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
    metadata_types = summarize_i360_metadata_types(metadata_documents)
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


__all__ = ["encode_i360_metadata_attachment"]
