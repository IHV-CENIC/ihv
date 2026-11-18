"""Define the shared I360 metadata-attachment schema contract.

Encoding and decoding owners share these typed inputs, schema markers, source
metadata validation, and deterministic telemetry-type summary. Filesystem I/O
and command parsing remain in :mod:`ingestion.media.i360_metadata_attachment`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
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


def summarize_i360_metadata_types(value: Any) -> list[str]:
    """Return telemetry categories represented in nested ExifTool metadata."""
    found: set[str] = set()

    def visit(item: Any) -> None:
        """Walk one payload, recording every metadata type its keys name.

        The search covers nested objects and lists, because the marker can appear at
        any depth of a vendor payload.
        """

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


__all__ = [
    "I360_METADATA_ATTACHMENT_ENCODING",
    "I360_METADATA_ATTACHMENT_SCHEMA",
    "I360NativeStabilization",
    "I360SourceIdentity",
    "summarize_i360_metadata_types",
    "validate_i360_source_metadata",
]
