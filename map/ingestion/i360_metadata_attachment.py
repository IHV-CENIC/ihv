"""Package complete Insta360 source metadata into a verifiable MP4 XMP attachment."""

from __future__ import annotations

import argparse
import base64
from collections.abc import Mapping, Sequence
import gzip
import hashlib
import json
from pathlib import Path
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


def build_i360_metadata_attachment(
    metadata: Any,
    source_paths: Sequence[Path],
    stabilization_paths: Sequence[Path] = (),
) -> dict[str, Any]:
    """Return a compact, deterministic attachment containing all ExifTool source metadata."""

    if not isinstance(metadata, list) or not metadata:
        raise ValueError("I360 source metadata must be a non-empty JSON list")
    if not source_paths:
        raise ValueError("I360 metadata attachment requires at least one source file")

    payload = json.dumps(
        metadata,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    compressed = gzip.compress(payload, compresslevel=9, mtime=0)
    sources = [
        {
            "file": path.name,
            "sha256": _sha256_file(path),
            "size_bytes": path.stat().st_size,
        }
        for path in source_paths
    ]
    stabilization = [_binary_attachment(path) for path in stabilization_paths]
    metadata_types = _metadata_types(metadata)
    if stabilization:
        metadata_types = sorted({*metadata_types, "stabilization"})
    return {
        "schema": I360_METADATA_ATTACHMENT_SCHEMA,
        "encoding": I360_METADATA_ATTACHMENT_ENCODING,
        "metadata_types": metadata_types,
        "native_stabilization": stabilization,
        "payload": base64.b64encode(compressed).decode("ascii"),
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "source_count": len(sources),
        "sources": sources,
        "uncompressed_bytes": len(payload),
        "compressed_bytes": len(compressed),
    }


def decode_i360_metadata_attachment(attachment: Mapping[str, Any]) -> list[Any]:
    """Decode and validate an I360 metadata attachment payload."""

    if attachment.get("schema") != I360_METADATA_ATTACHMENT_SCHEMA:
        raise ValueError("invalid I360 metadata attachment schema")
    if attachment.get("encoding") != I360_METADATA_ATTACHMENT_ENCODING:
        raise ValueError("invalid I360 metadata attachment encoding")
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
    stabilization = attachment.get("native_stabilization")
    if not isinstance(stabilization, list):
        raise ValueError("I360 metadata attachment stabilization summary is invalid")
    for item in stabilization:
        _decode_binary_attachment(item)
    metadata_types = _metadata_types(metadata)
    if stabilization:
        metadata_types = sorted({*metadata_types, "stabilization"})
    if attachment.get("metadata_types") != metadata_types:
        raise ValueError("I360 metadata attachment type summary mismatch")
    sources = attachment.get("sources")
    if not isinstance(sources, list) or attachment.get("source_count") != len(sources):
        raise ValueError("I360 metadata attachment source summary mismatch")
    return metadata


def verify_i360_metadata_readback(
    attachment: Mapping[str, Any],
    readback: Mapping[str, Any],
) -> None:
    """Require an MP4 XMP readback payload to match and decode as the attachment."""

    decode_i360_metadata_attachment(attachment)
    if dict(readback) != dict(attachment):
        raise ValueError("MP4 I360 metadata attachment readback mismatch")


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


def _sha256_file(path: Path) -> str:
    """Return the SHA-256 digest of one source file without loading it all at once."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _binary_attachment(path: Path) -> dict[str, Any]:
    """Return one deterministic compressed native SDK stabilization payload."""

    payload = path.read_bytes()
    compressed = gzip.compress(payload, compresslevel=9, mtime=0)
    return {
        "file": path.name,
        "encoding": I360_METADATA_ATTACHMENT_ENCODING,
        "payload": base64.b64encode(compressed).decode("ascii"),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size_bytes": len(payload),
        "compressed_bytes": len(compressed),
    }


def _decode_binary_attachment(item: Any) -> bytes:
    """Decode and validate one native SDK stabilization payload."""

    if (
        not isinstance(item, Mapping)
        or item.get("encoding") != I360_METADATA_ATTACHMENT_ENCODING
    ):
        raise ValueError("invalid I360 native stabilization attachment")
    try:
        payload = gzip.decompress(
            base64.b64decode(str(item["payload"]), validate=True)
        )
    except (KeyError, ValueError, gzip.BadGzipFile) as error:
        raise ValueError("invalid I360 native stabilization payload") from error
    if hashlib.sha256(payload).hexdigest() != item.get("sha256"):
        raise ValueError("I360 native stabilization payload digest mismatch")
    if len(payload) != item.get("size_bytes"):
        raise ValueError("I360 native stabilization payload size mismatch")
    return payload


def _parser() -> argparse.ArgumentParser:
    """Return the metadata attachment command parser."""

    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)

    build = subparsers.add_parser("build")
    build.add_argument("--metadata", type=Path, required=True)
    build.add_argument("--output", type=Path, required=True)
    build.add_argument("--source", action="append", type=Path, required=True)
    build.add_argument("--stabilization", action="append", type=Path, default=[])

    verify = subparsers.add_parser("verify")
    verify.add_argument("--attachment", type=Path, required=True)
    verify.add_argument("--readback", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Build or verify a complete I360 source-metadata attachment."""

    args = _parser().parse_args(argv)
    if args.action == "build":
        metadata = json.loads(args.metadata.read_text(encoding="utf-8"))
        attachment = build_i360_metadata_attachment(
            metadata,
            args.source,
            args.stabilization,
        )
        args.output.write_text(
            json.dumps(attachment, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return 0

    attachment = json.loads(args.attachment.read_text(encoding="utf-8"))
    readback = json.loads(args.readback.read_text(encoding="utf-8"))
    verify_i360_metadata_readback(attachment, readback)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "I360_METADATA_ATTACHMENT_ENCODING",
    "I360_METADATA_ATTACHMENT_SCHEMA",
    "build_i360_metadata_attachment",
    "decode_i360_metadata_attachment",
    "main",
    "verify_i360_metadata_readback",
]
