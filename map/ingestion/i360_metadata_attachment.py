"""Build and verify I360 metadata attachments from filesystem inputs."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import hashlib
import json
from pathlib import Path
from typing import Any

from map.ingestion.i360_metadata_attachment_contracts import (
    I360NativeStabilization as _I360NativeStabilization,
    I360SourceIdentity as _I360SourceIdentity,
    validate_i360_source_metadata as _validate_i360_source_metadata,
)
from map.ingestion.i360_metadata_attachment_decoder import (
    verify_i360_metadata_readback as _verify_i360_metadata_readback,
)
from map.ingestion.i360_metadata_attachment_encoder import (
    encode_i360_metadata_attachment as _encode_i360_metadata_attachment,
)
from scripts.json_helpers import load_json_object


def build_i360_metadata_attachment(
    metadata: Any,
    source_paths: Sequence[Path],
    stabilization_paths: Sequence[Path] = (),
) -> dict[str, Any]:
    """Build a deterministic attachment from ExifTool metadata and source files.

    Args:
        metadata: Non-empty ExifTool JSON document list.
        source_paths: Source files represented by the metadata.
        stabilization_paths: Optional native MediaSDK stabilization payloads.

    Returns:
        Encoded attachment ready for JSON and XMP storage.

    Raises:
        ValueError: If metadata or source paths are empty.
    """
    _validate_i360_source_metadata(metadata)
    if not source_paths:
        raise ValueError("I360 metadata attachment requires at least one source file")
    sources = [
        _I360SourceIdentity(
            file=path.name,
            sha256=_sha256_file(path),
            size_bytes=path.stat().st_size,
        )
        for path in source_paths
    ]
    stabilization = [
        _I360NativeStabilization(file=path.name, payload=path.read_bytes())
        for path in stabilization_paths
    ]
    return _encode_i360_metadata_attachment(metadata, sources, stabilization)


def _sha256_file(path: Path) -> str:
    """Return the SHA-256 digest of one source file without loading it all at once."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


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

    attachment = load_json_object(args.attachment)
    readback = load_json_object(args.readback)
    _verify_i360_metadata_readback(attachment, readback)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "build_i360_metadata_attachment",
    "main",
]
